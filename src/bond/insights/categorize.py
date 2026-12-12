"""Transaction categorizer: merchant catalog rules + a hand-made Naive Bayes.

Fixed taxonomy (spec-v2 section 4): ``bond.api.v2.schemas.CATEGORIES``.

Algorithm (first step that decides wins)
    1. **override**: a correction by the user, stored in ``category_override``.
       A row with ``merchant_key`` applies to every transaction of that merchant
       (or description signature); a row without it applies to that single
       transaction. The per-transaction override wins over the merchant one.
    2. **rule**: negative amounts (money in) are ``Ingresos`` unless the line looks
       like a transfer (``Transferencias``). Positive amounts go through the
       merchant catalog (``bond.ingest.merchants.classify``) mapped to the
       taxonomy, then a few transfer keywords.
    3. **model**: multinomial Naive Bayes over the description tokens and the
       character bigrams of each token. Trained with the transactions labeled
       by a rule plus the overrides (weighted ``OVERRIDE_WEIGHT``) and Laplace
       smoothing (``alpha = 1``): ``log P(c) + sum_f n_f * log((N_cf + 1) /
       (N_c + V))``. Confidence is the normalized posterior of the best class.
    4. **Otros** when the confidence is below ``MIN_CONFIDENCE`` (0.45) or
       no feature of the description was ever seen in training.

Registering an override retrains the model in memory (``set_override``).

Why not scikit-learn: the corpus is a few hundred short strings, so the
model is ~40 lines of arithmetic that train in microseconds; scikit-learn (and
numpy/scipy under it) would add heavy dependencies and a build for no accuracy
gain, and a hand-made model lets ``explain`` show exactly which tokens counted.

Privacy: only the (already redacted) description of the transaction is used;
nothing is logged and nothing leaves the machine.
"""
from __future__ import annotations

import math
import re
import time
import unicodedata
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from decimal import Decimal

from sqlalchemy import select

from bond.api.v2.schemas import CATEGORIES
from bond.core import storage
from bond.core.models import Transaction
from bond.ingest.merchants import classify
from bond.product import workspace as ws
from bond.product.tables import CategoryOverrideRow

MIN_CONFIDENCE = 0.45
OVERRIDE_WEIGHT = 3
RULE_CONFIDENCE = 0.95
OTHER = "Otros"

# catalog category (bond.ingest.merchants) -> taxonomy
CATALOG_MAP: dict[str, str] = {
    "streaming": "Suscripciones",
    "software": "Suscripciones",
    "gym": "Salud",
    "telecom": "Servicios",
    "utilities": "Servicios",
    "delivery": "Comida",
    "transport": "Transporte",
    "fuel": "Transporte",
    "marketplace": "Compras",
    "groceries": "Súper",
    "food": "Comida",
    "health": "Salud",
    "bank_fee": "Comisiones",
    "payroll": "Ingresos",
    "income": "Ingresos",
}
# merchants whose taxonomy differs from their catalog category
MERCHANT_MAP: dict[str, str] = {
    "Duolingo": "Educación",
    "Uber One": "Suscripciones",
    "Rappi Pro": "Suscripciones",
    "Amazon Prime": "Suscripciones",
}
_TRANSFER = re.compile(r"\b(SPEI|TRASPASO|TRANSF(ERENCIA)?|DEPOSITO\s+EN\s+EFECTIVO|RETIRO\s+(EN\s+)?CAJERO)\b")
_INCOME_IN = re.compile(r"\b(NOMINA|PAGO\s+DE\s+NOMINA|HONORARIOS|FREELANCE|INTERESES\s+GANADOS|DEVOLUCION|REEMBOLSO)\b")


# --- text features ---------------------------------------------------------------


def _fold(text: str) -> str:
    text = unicodedata.normalize("NFKD", text or "")
    return "".join(c for c in text if not unicodedata.combining(c)).lower()


def tokens(description: str) -> list[str]:
    """Letter-only words (len >= 2) of the description, accent-folded."""
    return [w for w in re.findall(r"[a-z]+", _fold(description)) if len(w) >= 2]


def features(description: str) -> list[str]:
    """Word features ``w:x`` plus character bigrams ``b:xy`` of each word."""
    out: list[str] = []
    for word in tokens(description):
        out.append(f"w:{word}")
        padded = f"^{word}$"
        out.extend(f"b:{padded[i:i + 2]}" for i in range(len(padded) - 1))
    return out


def merchant_key(tx: Transaction) -> str:
    """Stable key of the merchant; falls back to the first words of the description."""
    if tx.merchant:
        return "m:" + " ".join(tokens(tx.merchant)) if tokens(tx.merchant) else "m:" + _fold(tx.merchant)
    words = tokens(tx.description)[:3]
    return "d:" + " ".join(words) if words else "d:"


# --- Naive Bayes -----------------------------------------------------------------


class NaiveBayes:
    """Multinomial Naive Bayes with Laplace smoothing (no external libraries)."""

    def __init__(self, alpha: float = 1.0) -> None:
        self.alpha = alpha
        self.class_weight: Counter[str] = Counter()
        self.feature_counts: dict[str, Counter[str]] = defaultdict(Counter)
        self.class_total: Counter[str] = Counter()
        self.vocab: set[str] = set()

    def fit(self, examples: list[tuple[list[str], str, int]]) -> NaiveBayes:
        for feats, label, weight in examples:
            self.class_weight[label] += weight
            for f in feats:
                self.feature_counts[label][f] += weight
                self.class_total[label] += weight
                self.vocab.add(f)
        return self

    def predict(self, feats: list[str]) -> tuple[str | None, float, list[tuple[str, float]]]:
        """(best class, posterior of the best, [(class, posterior)]) ; (None, 0, []) if untrained
        or no feature is in the vocabulary."""
        known = [f for f in feats if f in self.vocab]
        if not known or not self.class_weight:
            return None, 0.0, []
        total = sum(self.class_weight.values())
        v = len(self.vocab)
        logs: dict[str, float] = {}
        for label, weight in self.class_weight.items():
            score = math.log(weight / total)
            denom = self.class_total[label] + self.alpha * v
            counts = self.feature_counts[label]
            for f in known:
                score += math.log((counts[f] + self.alpha) / denom)
            logs[label] = score
        top = max(logs.values())
        exp = {c: math.exp(s - top) for c, s in logs.items()}
        z = sum(exp.values())
        ranked = sorted(((c, p / z) for c, p in exp.items()), key=lambda x: (-x[1], x[0]))
        return ranked[0][0], ranked[0][1], ranked


# --- classifier ------------------------------------------------------------------


@dataclass
class Override:
    tx_id: str
    category: str
    merchant_key: str | None = None  # set => applies to the whole merchant


@dataclass
class Categorizer:
    """Pure classifier (no database): feed it training transactions and overrides."""

    overrides: list[Override] = field(default_factory=list)
    training: list[Transaction] = field(default_factory=list)

    def __post_init__(self) -> None:
        self._by_tx = {o.tx_id: o.category for o in self.overrides if o.merchant_key is None}
        self._by_merchant = {o.merchant_key: o.category for o in self.overrides if o.merchant_key}
        self._model = NaiveBayes().fit(self._examples())

    # -- training
    def _examples(self) -> list[tuple[list[str], str, int]]:
        examples: list[tuple[list[str], str, int]] = []
        for t in self.training:
            decided = self._override_for(t)
            if decided:
                examples.append((features(t.description), decided, OVERRIDE_WEIGHT))
                continue
            ruled = self._rule(t)
            if ruled:
                examples.append((features(t.description), ruled[0], 1))
        return examples

    # -- steps
    def _override_for(self, tx: Transaction) -> str | None:
        return self._by_tx.get(tx.id) or self._by_merchant.get(merchant_key(tx))

    @staticmethod
    def _rule(tx: Transaction) -> tuple[str, str] | None:
        """(category, human reason) from the catalog and money direction, or None."""
        text = " ".join(tokens(tx.description)).upper()
        canonical, catalog = classify(tx.description)
        if tx.amount < Decimal("0"):
            if catalog in ("payroll", "income") or _INCOME_IN.search(text):
                return "Ingresos", "es un abono reconocido como ingreso"
            if _TRANSFER.search(text):
                return "Transferencias", "es un abono que parece una transferencia"
            return "Ingresos", "es un abono (monto negativo)"
        if canonical and canonical in MERCHANT_MAP:
            return MERCHANT_MAP[canonical], f"el catálogo reconoce a {canonical}"
        if catalog in CATALOG_MAP:
            who = canonical or "el comercio"
            return CATALOG_MAP[catalog], f"el catálogo reconoce a {who}"
        if _TRANSFER.search(text):
            return "Transferencias", "la descripción menciona una transferencia"
        return None

    def categorize(self, tx: Transaction) -> dict:
        t0 = time.perf_counter()
        trace: list[dict] = []

        def ms() -> int:
            return int((time.perf_counter() - t0) * 1000)

        def result(category: str, source: str, confidence: float, short: str, detail: str, method: str) -> dict:
            return {
                "category": category,
                "source": source,
                "confidence": round(confidence, 4),
                "explain": {"short": short, "detail": detail, "method": method, "trace": trace},
            }

        decided = self._override_for(tx)
        trace.append({"step": 1, "tool": "categorize.override", "input": {"merchant_key": merchant_key(tx)},
                      "output_summary": decided or "sin corrección", "ms": ms()})
        if decided:
            scope = "este movimiento" if tx.id in self._by_tx else "este comercio"
            return result(
                decided, "override", 1.0, f"Lo corregiste tú: {decided}.",
                f"Guardaste {decided} para {scope} y esa corrección va antes que cualquier regla.",
                "Corrección del usuario",
            )
        ruled = self._rule(tx)
        trace.append({"step": 2, "tool": "categorize.rule", "input": {"amount_sign": "-" if tx.amount < 0 else "+"},
                      "output_summary": ruled[0] if ruled else "sin regla", "ms": ms()})
        if ruled:
            return result(
                ruled[0], "rule", RULE_CONFIDENCE, f"Lo clasifiqué como {ruled[0]}.",
                f"Regla del catálogo: {ruled[1]}.", "Regla del catálogo de comercios",
            )
        best, conf, ranked = self._model.predict(features(tx.description))
        trace.append({"step": 3, "tool": "categorize.naive_bayes",
                      "input": {"features": len(features(tx.description))},
                      "output_summary": f"{best} {conf:.2f}" if best else "sin rasgos conocidos", "ms": ms()})
        if best and conf >= MIN_CONFIDENCE:
            return result(
                best, "model", conf, f"Parece {best} (confianza {conf:.0%}).",
                f"Se parece a movimientos ya clasificados como {best}.",
                "Naive Bayes entrenado con el catálogo y tus correcciones",
            )
        return result(
            OTHER, "model", conf, "No estoy seguro, lo dejé en Otros.",
            f"La confianza ({conf:.0%}) quedó por debajo del mínimo de {MIN_CONFIDENCE:.0%}.",
            "Naive Bayes con confianza baja; se usa Otros",
        )


# --- module state (loaded from the workspace and category_override) ---------------

_cache: tuple[object, Categorizer] | None = None


def _load_overrides() -> list[Override]:
    with storage._transaction() as session:
        rows = session.scalars(select(CategoryOverrideRow).order_by(CategoryOverrideRow.created_at)).all()
        return [Override(r.tx_id, r.category, r.merchant_key) for r in rows]


def _signature(overrides: list[Override]) -> tuple:
    runs = tuple(r.id for r in ws._done_runs())
    return (id(storage._engine), runs, tuple((o.tx_id, o.category, o.merchant_key) for o in overrides))


def get_categorizer() -> Categorizer:
    """The in-memory classifier, retrained when overrides or runs change."""
    global _cache
    overrides = _load_overrides()
    sig = _signature(overrides)
    if _cache is None or _cache[0] != sig:
        _cache = (sig, Categorizer(overrides=overrides, training=ws.transactions()))
    return _cache[1]


def reset() -> None:
    """Drop the in-memory model (next call retrains)."""
    global _cache
    _cache = None


def categorize(tx: Transaction) -> dict:
    """``{category, source: rule|model|override, confidence, explain}`` for one transaction."""
    return get_categorizer().categorize(tx)


def categorize_many(txs: list[Transaction]) -> list[dict]:
    model = get_categorizer()
    return [model.categorize(t) for t in txs]


def set_override(tx: Transaction, category: str, apply_to_merchant: bool = True) -> dict:
    """Store a correction and retrain in memory.

    Returns ``{previous_category, similar_updated}``: the category before the
    change and how many *other* transactions of the same merchant changed.
    """
    if category not in CATEGORIES:
        raise ValueError(f"unknown category {category!r}")
    before = get_categorizer()
    everything = ws.transactions()
    previous = before.categorize(tx)["category"]
    key = merchant_key(tx)
    with storage._transaction() as session:
        row = session.get(CategoryOverrideRow, tx.id)
        if row is None:
            session.add(CategoryOverrideRow(tx_id=tx.id, category=category, previous_category=previous,
                                            merchant_key=key if apply_to_merchant else None))
        else:
            row.category = category
            row.merchant_key = key if apply_to_merchant else None
    reset()
    after = get_categorizer()
    similar = 0
    if apply_to_merchant:
        for other in everything:
            if other.id != tx.id and merchant_key(other) == key:
                if before.categorize(other)["category"] != after.categorize(other)["category"]:
                    similar += 1
    return {"previous_category": previous, "similar_updated": similar}
