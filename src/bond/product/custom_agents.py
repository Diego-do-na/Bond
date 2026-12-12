"""Custom agents: natural language -> ``CustomAgentSpec``, YAML, backtest and triggers.

A custom agent is a declarative spec (docs/contratos-v2.md, ``CustomAgentSpec``):
a trigger (``on_upload | weekly | on_leak``), one condition over an allowed
metric and an effect (``notify | propose``). Custom agents never execute
actions: the effect creates a ``Proposal`` row or a notification, nothing else.

Metrics (value of a window; the window is a calendar month, or the calendar
quarter up to that month when ``window == "quarter"``)
    * ``category_spend``: sum of charges of the category (``target`` ``None`` =
      every charge). Categories come from ``bond.insights.categorize``.
    * ``merchant_spend``: sum of charges whose merchant or description contains
      ``target`` (case and accent insensitive).
    * ``subscription_price``: biggest month-over-month increase among recurring
      charges (``bond.leaks.recurrence``) of the merchant ``target`` (or any).
    * ``anomaly``: sum of the anomalous charges (``bond.insights.anomalies``)
      whose merchant or category matches ``target`` (or any).
    * ``new_leak_kind``: sum of ``monthly_amount`` of leaks of kind ``target``
      (or any) that are new: in the backtest, leaks whose first evidence falls
      in the month; live, leaks this agent has not reported yet. With
      ``threshold`` ``None`` it fires when there is at least one.

Validation is strict (``validate_spec``): only the metrics and effects above,
``permissions`` ⊆ ``[read, propose]``, ``propose`` needs the ``propose``
permission, the target must be a known category / leak kind for those metrics,
and spend metrics need a threshold.

Privacy: the live draft only sends text that went through
``bond.privacy.pipeline``. Messages, proposals and notifications carry only the
user's own target (merchant / category), amounts and periods, never
transaction descriptions.
"""
from __future__ import annotations

import json
import logging
import re
import threading
import unicodedata
from collections import deque
from datetime import UTC, date, datetime
from decimal import ROUND_HALF_UP, Decimal
from types import SimpleNamespace
from typing import Any
from uuid import uuid4

from pydantic import ValidationError
from sqlalchemy import select

from bond.api.v2.schemas import CATEGORIES, CustomAgentSpec, Proposal
from bond.core import storage
from bond.core.models import LeakKind, Transaction
from bond.product import agents_registry
from bond.product import workspace as ws

logger = logging.getLogger(__name__)

__all__ = [
    "SpecError",
    "DraftError",
    "validate_spec",
    "draft",
    "draft_dry",
    "to_yaml",
    "backtest",
    "evaluate",
    "on_run_finished",
    "create",
    "get",
    "get_spec",
    "delete",
    "exists",
    "list_ids",
    "agent_info",
    "list_infos",
    "notifications",
    "reset_runtime",
    "sync_weekly",
]

ALLOWED_METRICS = ("category_spend", "merchant_spend", "new_leak_kind", "anomaly", "subscription_price")
ALLOWED_EFFECTS = ("notify", "propose")
ALLOWED_PERMISSIONS = ("read", "propose")
ALLOWED_TRIGGERS = ("on_upload", "weekly", "on_leak")
ID_PREFIX = "ag-"
MAX_NOTIFICATIONS = 500

_CENTS = Decimal("0.01")
_ZERO = Decimal("0.00")

# metric -> Proposal.kind
_PROPOSAL_KIND = {
    "category_spend": "budget",
    "merchant_spend": "budget",
    "subscription_price": "new_leak",
    "new_leak_kind": "new_leak",
    "anomaly": "anomaly",
}

_lock = threading.Lock()
_notifications: deque[dict] = deque(maxlen=MAX_NOTIFICATIONS)
_fired: set[str] = set()


class SpecError(ValueError):
    """The spec asks for something custom agents may not do. Message in Spanish."""


class DraftError(ValueError):
    """The text could not be turned into a spec. Message in Spanish."""


# --- helpers ---------------------------------------------------------------------


def _fold(text: str) -> str:
    """Lowercase without accents (``Súper`` -> ``super``)."""
    decomposed = unicodedata.normalize("NFKD", text or "")
    return "".join(c for c in decomposed if not unicodedata.combining(c)).lower()


def _money(value: Any) -> Decimal:
    return Decimal(str(value)).quantize(_CENTS, rounding=ROUND_HALF_UP)


def _fmt(value: Decimal | None) -> str:
    return "—" if value is None else f"${value:,.2f}"


def _month_key(day: date) -> str:
    return f"{day:%Y-%m}"


def _months_between(first: str, last: str) -> list[str]:
    y, m = int(first[:4]), int(first[5:7])
    ly, lm = int(last[:4]), int(last[5:7])
    out = []
    while (y, m) <= (ly, lm):
        out.append(f"{y:04d}-{m:02d}")
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    return out


def _window_months(month: str, window: str) -> set[str]:
    """Months counted for ``month``: itself, or its quarter up to it."""
    if window != "quarter":
        return {month}
    y, m = int(month[:4]), int(month[5:7])
    first = 3 * ((m - 1) // 3) + 1
    return {f"{y:04d}-{k:02d}" for k in range(first, m + 1)}


def _compare(value: Decimal, op: str, threshold: Decimal) -> bool:
    if op == "gt":
        return value > threshold
    if op == "gte":
        return value >= threshold
    return value < threshold


def _matches(target: str | None, *texts: str | None) -> bool:
    if not target:
        return True
    needle = _fold(target)
    return any(needle in _fold(t) for t in texts if t)


_LEAK_KINDS = {k.value for k in LeakKind}
_CATEGORY_BY_FOLD = {_fold(c): c for c in CATEGORIES}


# --- validation ------------------------------------------------------------------


def validate_spec(spec: CustomAgentSpec | dict) -> CustomAgentSpec:
    """Parse and check a spec; raise ``SpecError`` with a Spanish message."""
    if not isinstance(spec, CustomAgentSpec):
        try:
            spec = CustomAgentSpec.model_validate(spec)
        except ValidationError as exc:
            raise SpecError("La spec no es válida: revisa disparador, condición, efecto y permisos.") from exc
    cond = spec.condition
    if spec.trigger not in ALLOWED_TRIGGERS:
        raise SpecError("Disparador no permitido.")
    if cond.metric not in ALLOWED_METRICS:
        raise SpecError("Métrica no permitida.")
    if spec.effect not in ALLOWED_EFFECTS:
        raise SpecError("Los agentes propios solo pueden avisar (notify) o proponer (propose).")
    if not set(spec.permissions) <= set(ALLOWED_PERMISSIONS):
        raise SpecError("Los agentes propios solo pueden tener permisos read y propose.")
    if spec.effect == "propose" and "propose" not in spec.permissions:
        raise SpecError("Para proponer, el agente necesita el permiso propose.")
    if "read" not in spec.permissions:
        raise SpecError("El agente necesita el permiso read para leer tus movimientos.")
    if cond.metric == "category_spend" and cond.target is not None and cond.target not in CATEGORIES:
        raise SpecError(f"Categoría desconocida. Usa una de: {', '.join(CATEGORIES)}.")
    if cond.metric == "new_leak_kind" and cond.target is not None and cond.target not in _LEAK_KINDS:
        raise SpecError("Tipo de fuga desconocido.")
    if cond.metric == "merchant_spend" and not (cond.target or "").strip():
        raise SpecError("Indica el comercio a vigilar.")
    if cond.metric in ("category_spend", "merchant_spend") and cond.threshold is None:
        raise SpecError("Indica el monto límite.")
    if cond.threshold is not None and cond.threshold < 0:
        raise SpecError("El monto límite no puede ser negativo.")
    if len(set(spec.permissions)) != len(spec.permissions):
        spec = spec.model_copy(update={"permissions": list(dict.fromkeys(spec.permissions))})
    return spec


# --- draft -----------------------------------------------------------------------

_CATEGORY_WORDS = {
    "super": "Súper", "supermercado": "Súper", "despensa": "Súper", "mandado": "Súper",
    "comida": "Comida", "restaurante": "Comida", "restaurantes": "Comida", "comer fuera": "Comida",
    "transporte": "Transporte", "gasolina": "Transporte",
    "servicios": "Servicios", "luz": "Servicios",
    "suscripciones": "Suscripciones",
    "entretenimiento": "Entretenimiento",
    "salud": "Salud", "farmacia": "Salud",
    "compras": "Compras", "ropa": "Compras",
    "educacion": "Educación", "escuela": "Educación",
    "comisiones": "Comisiones",
    "transferencias": "Transferencias",
    "otros": "Otros",
}

_LEAK_WORDS = (
    ("comision", "avoidable_fee"),
    ("duplicad", "duplicate_charge"),
    ("doble", "duplicate_charge"),
    ("fantasma", "ghost_subscription"),
    ("prueba", "free_trial_converted"),
    ("divisa", "fx_fee"),
    ("tipo de cambio", "fx_fee"),
    ("aumento", "price_increase"),
    ("subida de precio", "price_increase"),
    ("empalm", "overlapping_service"),
    ("encimad", "overlapping_service"),
)

_AMOUNT_RE = re.compile(r"\$?\s*(\d{1,3}(?:,\d{3})+|\d+)(?:\.(\d{1,2}))?\s*(mil|k)?\b")
_STOP = (
    r"pasa|pase|supera|rebasa|excede|sea|llega|sube|es|mas|menos|arriba|por|al|cada|este|esta|"
    r"en\s+el|del|de|mayor|>|<"
)
_SPEND_TARGET_RE = re.compile(
    rf"\ben\s+(?:el\s+|la\s+|los\s+|las\s+|mi\s+|mis\s+)?([a-z0-9ñ&.'\- ]+?)(?=\s+(?:{_STOP})\b|\s*[$\d<>]|\s*[,.;!?]|\s*$)"
)
_CON_TARGET_RE = re.compile(r"\b(?:con|de|en)\s+([a-z0-9ñ&.'\-]+(?:\s+(?!si\b|cuando\b|y\b)[a-z0-9ñ&.'\-]+)?)")


def _amount(folded: str) -> Decimal | None:
    for match in _AMOUNT_RE.finditer(folded):
        whole, cents, mult = match.groups()
        value = Decimal(whole.replace(",", "") + (f".{cents}" if cents else ""))
        if mult:
            value *= 1000
        return _money(value)
    return None


def _op(folded: str) -> str:
    if re.search(r"\b(menos de|baja de|por debajo|debajo de|menor a|menor que)\b", folded):
        return "lt"
    if re.search(r"\b(al menos|o mas|minimo|llega a)\b", folded):
        return "gte"
    return "gt"


def _window(folded: str) -> str:
    return "quarter" if re.search(r"trimestr", folded) else "month"


def _window_text(window: str) -> str:
    return "al trimestre" if window == "quarter" else "al mes"


def _category(word: str) -> str | None:
    word = word.strip()
    return _CATEGORY_WORDS.get(word) or _CATEGORY_BY_FOLD.get(word)


def _merchant_title(word: str) -> str:
    return " ".join(part[:1].upper() + part[1:] for part in word.split())


def _con_target(folded: str) -> str | None:
    """Merchant after "con/de" in phrases like "negocia retención con Netflix"."""
    skip = {"retencion", "mis", "mi", "suscripciones", "suscripcion", "precio", "la", "el", "los", "las"}
    for match in _CON_TARGET_RE.finditer(folded):
        words = [w for w in match.group(1).split() if w not in skip]
        if words and not _AMOUNT_RE.fullmatch(words[0]):
            return _merchant_title(" ".join(words))
    return None


def _spec(name, goal, trigger, metric, target, op, threshold, window, effect) -> CustomAgentSpec:
    permissions = ["read", "propose"] if effect == "propose" else ["read"]
    return validate_spec(
        {
            "name": name[:60],
            "goal": goal[:280],
            "trigger": trigger,
            "condition": {
                "metric": metric,
                "target": target,
                "op": op,
                "threshold": None if threshold is None else f"{threshold:.2f}",
                "window": window,
            },
            "effect": effect,
            "permissions": permissions,
        }
    )


def draft_dry(text: str) -> tuple[CustomAgentSpec, list[str]]:
    """Regex templates (see docs/agentes-propios.md). Raises ``DraftError``."""
    folded = _fold(text).strip()
    warnings: list[str] = []
    window = _window(folded)
    wtext = _window_text(window)
    propose = bool(re.search(r"\b(negoci\w*|retencion|propon\w*|propuesta)\b", folded))
    effect = "propose" if propose else "notify"

    # 1. negotiate retention -> propose when a subscription goes up
    if re.search(r"\bnegoci\w*|\bretencion\b", folded):
        target = _con_target(folded)
        who = target or "alguna suscripción"
        return (
            _spec(
                f"Negociador de {target}" if target else "Negociador de retención",
                f"Proponer negociar retención si {who} sube de precio",
                "on_upload", "subscription_price", target, "gt", _ZERO, window, "propose",
            ),
            warnings,
        )

    # 2. new leak
    if re.search(r"\bfugas?\b", folded):
        kind = next((k for word, k in _LEAK_WORDS if word in folded), None)
        label = f"fuga nueva de tipo {kind}" if kind else "fuga nueva"
        return (
            _spec(
                "Alerta de fugas nuevas",
                f"{'Proponer qué hacer' if propose else 'Avisarme'} si aparece una {label}",
                "on_leak", "new_leak_kind", kind, "gte", None, window, effect,
            ),
            warnings,
        )

    # 3. weekly summary
    if re.search(r"\bsemanal\w*|\bcada semana\b|\bresumen\b", folded):
        return (
            _spec(
                "Resumen semanal",
                "Mandarme cada semana un resumen de lo que llevo gastado en el mes",
                "weekly", "category_spend", None, "gte", _ZERO, "month", "notify",
            ),
            warnings,
        )

    # 4. subscriptions going up
    if re.search(r"suscripcion", folded) and re.search(
        r"\b(sube|suben|subio|aumenta|aumentan|aumento|precio|vigila|vigilar|cambia|cambian)\b", folded
    ):
        threshold = _amount(folded) or _ZERO
        return (
            _spec(
                "Vigía de suscripciones",
                "Avisarme si alguna de mis suscripciones sube de precio",
                "on_upload", "subscription_price", None, "gt", threshold, "month", effect,
            ),
            warnings,
        )

    # 5. anomalies
    if re.search(r"anomal|cargo raro|cargos raros|inusual|fuera de lo normal", folded):
        target = None
        match = _SPEND_TARGET_RE.search(folded)
        if match:
            word = match.group(1).strip()
            target = _category(word) or _merchant_title(word)
        threshold = _amount(folded) or _ZERO
        where = f" en {target}" if target else ""
        return (
            _spec(
                "Vigía de cargos raros",
                f"Avisarme si hay un cargo fuera de lo normal{where}",
                "on_upload", "anomaly", target, "gt", threshold, window, effect,
            ),
            warnings,
        )

    # 6. spend over / under an amount
    threshold = _amount(folded)
    match = _SPEND_TARGET_RE.search(folded)
    if threshold is not None and match and re.search(r"\b(gast\w*|pago|pagos|cargos?|avisa\w*|alerta\w*)\b", folded):
        word = match.group(1).strip()
        op = _op(folded)
        verb = {"gt": "pasa de", "gte": "llega a", "lt": "baja de"}[op]
        category = _category(word)
        if category:
            return (
                _spec(
                    f"Vigía de {category}",
                    f"Avisarme si el gasto en {category} {verb} {_fmt(threshold)} {wtext}",
                    "on_upload", "category_spend", category, op, threshold, window, effect,
                ),
                warnings,
            )
        merchant = _merchant_title(word)
        return (
            _spec(
                f"Vigía de {merchant}",
                f"Avisarme si el gasto en {merchant} {verb} {_fmt(threshold)} {wtext}",
                "on_upload", "merchant_spend", merchant, op, threshold, window, effect,
            ),
            warnings,
        )

    raise DraftError(
        "No entendí la regla. Prueba con: 'Avísame si gasto en Uber pasa de $1,500 al mes', "
        "'Resumen semanal', 'Vigila mis suscripciones', 'Alerta si hay una fuga nueva' o "
        "'Negocia retención con Netflix'."
    )


_LIVE_SCHEMA: dict = {
    "type": "object",
    "properties": {
        "name": {"type": "string"},
        "goal": {"type": "string"},
        "trigger": {"type": "string", "enum": list(ALLOWED_TRIGGERS)},
        "condition": {
            "type": "object",
            "properties": {
                "metric": {"type": "string", "enum": list(ALLOWED_METRICS)},
                "target": {"anyOf": [{"type": "string"}, {"type": "null"}]},
                "op": {"type": "string", "enum": ["gt", "gte", "lt"]},
                "threshold": {
                    "anyOf": [{"type": "string"}, {"type": "null"}],
                    "description": "Monto con 2 decimales, p. ej. '1500.00'",
                },
                "window": {"type": "string", "enum": ["month", "quarter"]},
            },
            "required": ["metric", "target", "op", "threshold", "window"],
            "additionalProperties": False,
        },
        "effect": {"type": "string", "enum": list(ALLOWED_EFFECTS)},
        "permissions": {"type": "array", "items": {"type": "string", "enum": list(ALLOWED_PERMISSIONS)}},
    },
    "required": ["name", "goal", "trigger", "condition", "effect", "permissions"],
    "additionalProperties": False,
}

_LIVE_SYSTEM = (
    "Conviertes una regla en español de México en la spec de un agente de Bond. "
    "Métricas: category_spend (target = categoría: " + ", ".join(CATEGORIES) + "), merchant_spend "
    "(target = comercio), subscription_price, anomaly, new_leak_kind (target = " + ", ".join(sorted(_LEAK_KINDS))
    + " o null). Disparadores: on_upload, weekly, on_leak. Efecto: notify o propose; nunca ejecutas acciones. "
    "Permisos: read y, si el efecto es propose, propose. Montos como texto con 2 decimales."
)


def _redact(text: str) -> str:
    """Send the free text through ``bond.privacy.pipeline`` (regex + verify, no LLM)."""
    from bond.privacy.pipeline import redact_transactions

    probe = Transaction(
        id=Transaction.make_id(date(2000, 1, 1), Decimal("0.00"), text, "draft"),
        date=date(2000, 1, 1),
        amount=Decimal("0.00"),
        currency="MXN",
        description=text,
        merchant=None,
        category=None,
        source="draft",
        raw_hash=Transaction.hash_raw(text),
    )
    result = redact_transactions([probe], use_llm=False)
    return result.transactions[0].description if result.transactions else ""


def _live_enabled() -> bool:
    from bond.core.config import get_settings
    from bond.privacy import outbound

    try:
        return get_settings().llm_mode == "live" and not outbound.is_airplane()
    except Exception:
        return False


def draft(text: str) -> dict:
    """``{spec, yaml, explain, warnings}`` (``AgentDraft``) for a natural-language rule.

    Live: Claude with ``json_schema`` over the redacted text; any failure falls
    back to the dry templates. Dry: regex templates. Raises ``DraftError``.
    """
    warnings: list[str] = []
    spec: CustomAgentSpec | None = None
    method = "Plantillas por expresiones regulares (modo dry)."
    if _live_enabled():
        try:
            from bond.core import llm

            redacted = _redact(text)
            if redacted.strip():
                result = llm.complete(
                    f"Regla del usuario (ya tachada): {redacted}",
                    system=_LIVE_SYSTEM,
                    json_schema=_LIVE_SCHEMA,
                    tier="light",
                    already_redacted=True,
                    agent="builder",
                    max_tokens=800,
                )
                if isinstance(result.json, dict) and not result.json.get("stub"):
                    spec = validate_spec({k: v for k, v in result.json.items() if k != "stub"})
                    method = "Claude con salida estructurada sobre el texto tachado, validada contra la spec."
        except Exception as exc:  # fall back to the templates
            logger.warning("Live agent draft failed (%s)", type(exc).__name__)
            warnings.append("No pude usar el modelo; usé las plantillas locales.")
            spec = None
    if spec is None:
        spec, extra = draft_dry(text)
        warnings.extend(extra)
    if spec.condition.metric == "merchant_spend":
        warnings.append(f"Se cuentan los cargos cuyo comercio contiene «{spec.condition.target}».")
    explain = {
        "short": f"{spec.name}: {spec.goal}",
        "detail": _condition_text(spec),
        "method": method,
        "trace": [
            {"step": 1, "tool": "custom_agents.draft", "input": {"chars": len(text)},
             "output_summary": f"metric={spec.condition.metric} trigger={spec.trigger} effect={spec.effect}", "ms": 0}
        ],
    }
    return {"spec": spec, "yaml": to_yaml(spec), "explain": explain, "warnings": warnings}


def _condition_text(spec: CustomAgentSpec) -> str:
    c = spec.condition
    ops = {"gt": "mayor que", "gte": "mayor o igual que", "lt": "menor que"}
    trig = {"on_upload": "al subir un estado de cuenta", "weekly": "cada semana", "on_leak": "cuando aparece una fuga"}
    eff = "crea una propuesta" if spec.effect == "propose" else "te avisa"
    target = f" ({c.target})" if c.target else ""
    limit = "si hay al menos una" if c.threshold is None else f"si es {ops[c.op]} {_fmt(c.threshold)}"
    return f"Revisa {c.metric}{target} {trig[spec.trigger]}; {limit}, {eff}. Nunca ejecuta acciones."


# --- YAML --------------------------------------------------------------------------


def _q(value: str) -> str:
    return json.dumps(value, ensure_ascii=False)


def to_yaml(spec: CustomAgentSpec) -> str:
    """Readable YAML with Spanish comments (valid for ``yaml.safe_load``)."""
    c = spec.condition
    threshold = "null" if c.threshold is None else _q(f"{c.threshold:.2f}")
    target = "null" if c.target is None else _q(c.target)
    perms = ", ".join(spec.permissions)
    return "\n".join(
        [
            "# Agente propio de Bond: solo lee y avisa o propone, nunca ejecuta acciones.",
            f"name: {_q(spec.name)}",
            f"goal: {_q(spec.goal)}",
            "# Cuándo corre: on_upload (al subir un estado), weekly (cada semana) u on_leak (fuga nueva).",
            f"trigger: {spec.trigger}",
            "condition:",
            "  # category_spend | merchant_spend | new_leak_kind | anomaly | subscription_price",
            f"  metric: {c.metric}",
            "  # categoría, comercio o tipo de fuga según la métrica (null = todos)",
            f"  target: {target}",
            "  # gt (mayor que) | gte (mayor o igual) | lt (menor que)",
            f"  op: {c.op}",
            "  # monto en MXN con 2 decimales (null = basta con que exista)",
            f"  threshold: {threshold}",
            "  # month (mes calendario) | quarter (trimestre hasta ese mes)",
            f"  window: {c.window}",
            "# notify: te avisa · propose: deja una propuesta en «Bond notó»",
            f"effect: {spec.effect}",
            "# Solo read y propose están permitidos.",
            f"permissions: [{perms}]",
            "",
        ]
    )


# --- metrics -----------------------------------------------------------------------


def _categories(txs: list[Transaction]) -> dict[str, str]:
    from bond.insights import categorize as cat

    results = cat.categorize_many(txs)
    return {t.id: (r["category"] if r["category"] in CATEGORIES else "Otros") for t, r in zip(txs, results)}


class _Data:
    """Workspace snapshot shared by every agent of one evaluation."""

    def __init__(self) -> None:
        self.txs = ws.transactions()
        self._cats: dict[str, str] | None = None
        self._recurring = None
        self._anomalies = None
        self._leaks = None

    @property
    def cats(self) -> dict[str, str]:
        if self._cats is None:
            self._cats = _categories(self.txs) if self.txs else {}
        return self._cats

    @property
    def recurring(self):
        if self._recurring is None:
            from bond.leaks.recurrence import find_recurring

            self._recurring = find_recurring(self.txs)
        return self._recurring

    @property
    def anomalies(self):
        if self._anomalies is None:
            from bond.insights import anomalies as anom

            self._anomalies = anom.anomalies(self.txs, by="merchant")
        return self._anomalies

    @property
    def leaks(self):
        if self._leaks is None:
            self._leaks = ws.leaks()
        return self._leaks

    def months(self) -> list[str]:
        if not self.txs:
            return []
        return _months_between(_month_key(self.txs[0].date), _month_key(self.txs[-1].date))


def _spend(data: _Data, cond, months: set[str]) -> tuple[Decimal, list[str]]:
    total = Decimal("0")
    refs: list[str] = []
    for tx in data.txs:
        if tx.amount <= 0 or _month_key(tx.date) not in months:
            continue
        if cond.metric == "category_spend":
            if cond.target is not None and data.cats.get(tx.id) != cond.target:
                continue
        elif not _matches(cond.target, tx.merchant, tx.description):
            continue
        total += tx.amount
        refs.append(tx.id)
    return _money(total), refs


def _price_increase(data: _Data, cond, months: set[str]) -> tuple[Decimal, list[str]]:
    best = Decimal("0")
    refs: list[str] = []
    for series in data.recurring:
        if not _matches(cond.target, series.merchant):
            continue
        for i in range(1, len(series.months)):
            if series.months[i] in months:
                rise = series.amounts[i] - series.amounts[i - 1]
                if rise > best:
                    best = rise
                    refs = [t.id for t in series.transactions if _month_key(t.date) == series.months[i]]
    return _money(best), refs


def _anomaly_sum(data: _Data, cond, months: set[str]) -> tuple[Decimal, list[str]]:
    total = Decimal("0")
    refs: list[str] = []
    for a in data.anomalies:
        if _month_key(a.date) not in months:
            continue
        if not _matches(cond.target, a.merchant, a.category, data.cats.get(a.tx_id)):
            continue
        total += a.amount
        refs.append(a.tx_id)
    return _money(total), refs


def _leak_first_month(data: _Data) -> dict[str, str]:
    by_id = {t.id: t for t in data.txs}
    out = {}
    for leak, _status in data.leaks:
        dates = [by_id[e].date for e in leak.evidence if e in by_id]
        if dates:
            out[leak.id] = _month_key(min(dates))
    return out


def _new_leaks(data: _Data, cond, months: set[str] | None, exclude: set[str] = frozenset()) -> tuple[Decimal, list[str]]:
    first = _leak_first_month(data) if months is not None else {}
    total = Decimal("0")
    ids: list[str] = []
    for leak, status in data.leaks:
        if cond.target is not None and leak.kind.value != cond.target:
            continue
        if months is not None and first.get(leak.id) not in months:
            continue
        if months is None and (status in ("ignored", "resolved", "resolved_verified") or leak.id in exclude):
            continue
        total += leak.monthly_amount
        ids.append(leak.id)
    return _money(total), ids


def _value(data: _Data, spec: CustomAgentSpec, month: str) -> tuple[Decimal, list[str]]:
    cond = spec.condition
    months = _window_months(month, cond.window)
    if cond.metric in ("category_spend", "merchant_spend"):
        return _spend(data, cond, months)
    if cond.metric == "subscription_price":
        return _price_increase(data, cond, months)
    if cond.metric == "anomaly":
        return _anomaly_sum(data, cond, months)
    return _new_leaks(data, cond, months)


def _fires(spec: CustomAgentSpec, value: Decimal, refs: list[str]) -> bool:
    cond = spec.condition
    if cond.threshold is None:
        return bool(refs)
    if cond.metric in ("subscription_price", "anomaly", "new_leak_kind") and not refs:
        return False
    return _compare(value, cond.op, cond.threshold)


# --- backtest ----------------------------------------------------------------------


def backtest(spec: CustomAgentSpec | dict) -> dict:
    """Evaluate the condition month by month over the workspace history.

    Returns ``{"hits": [{period, value, would_fire}], "fired_count"}`` (``BacktestResult``).
    """
    spec = validate_spec(spec)
    data = _Data()
    hits = []
    for month in data.months():
        value, refs = _value(data, spec, month)
        hits.append({"period": month, "value": value, "would_fire": _fires(spec, value, refs)})
    return {"hits": hits, "fired_count": sum(1 for h in hits if h["would_fire"])}


# --- storage -----------------------------------------------------------------------


def _row_model():
    from bond.product.tables import CustomAgentRow

    return CustomAgentRow


def create(spec: CustomAgentSpec | dict, *, active: bool = True) -> str:
    """Validate and store a spec; returns its id (``ag-…``)."""
    spec = validate_spec(spec)
    agent_id = f"{ID_PREFIX}{uuid4().hex[:10]}"
    Row = _row_model()
    with storage._transaction() as session:
        session.add(
            Row(id=agent_id, spec_json=spec.model_dump_json(), spec_yaml=to_yaml(spec), status="idle", active=active)
        )
    _sync_quietly()
    return agent_id


def exists(agent_id: str) -> bool:
    if not agent_id.startswith(ID_PREFIX):
        return False
    with storage._transaction() as session:
        return session.get(_row_model(), agent_id) is not None


def get_spec(agent_id: str) -> CustomAgentSpec | None:
    with storage._transaction() as session:
        row = session.get(_row_model(), agent_id)
        return None if row is None else CustomAgentSpec.model_validate_json(row.spec_json)


def get(agent_id: str) -> dict | None:
    """Stored row as a dict (``spec`` parsed) or ``None``."""
    with storage._transaction() as session:
        row = session.get(_row_model(), agent_id)
        if row is None:
            return None
        return {
            "id": row.id,
            "spec": CustomAgentSpec.model_validate_json(row.spec_json),
            "yaml": row.spec_yaml,
            "status": row.status,
            "active": row.active,
            "created_at": row.created_at,
            "last_fired_at": row.last_fired_at,
        }


def list_ids() -> list[str]:
    Row = _row_model()
    with storage._transaction() as session:
        return list(session.scalars(select(Row.id).order_by(Row.created_at, Row.id)))


def delete(agent_id: str) -> bool:
    with storage._transaction() as session:
        row = session.get(_row_model(), agent_id)
        if row is None:
            return False
        session.delete(row)
    _sync_quietly()
    return True


def _touch(agent_id: str) -> None:
    with storage._transaction() as session:
        row = session.get(_row_model(), agent_id)
        if row is not None:
            row.last_fired_at = datetime.now(UTC)


# --- registry view ---------------------------------------------------------------


def agent_info(agent_id: str) -> dict:
    """Shaped like ``AgentInfo``; pause and budget come from ``agents_registry``."""
    row = get(agent_id)
    if row is None:
        raise KeyError(agent_id)
    spec: CustomAgentSpec = row["spec"]
    paused, budget, used = agents_registry.get_config(agent_id)
    decisions = agents_registry.activity(agent=agent_id, limit=500)
    decisions = [e for e in decisions if e["type"] == "decision"]
    return {
        "id": agent_id,
        "name": spec.name,
        "role": spec.goal,
        "builtin": False,
        "status": "paused" if paused or not row["active"] else "idle",
        "tools": [f"metric.{spec.condition.metric}"],
        "permissions": list(spec.permissions),
        "budget_tokens": budget,
        "used_tokens": used,
        "metrics": {"decisions": len(decisions), "leaks_found": 0, "money_detected": _ZERO},
        "last_decisions": [
            {"ts": e["ts"], "summary": e["message"][:280], "ref": None} for e in decisions[:3]
        ],
        "spec": spec,
    }


def list_infos() -> list[dict]:
    _sync_quietly()
    return [agent_info(agent_id) for agent_id in list_ids()]


# --- evaluation ------------------------------------------------------------------


def _emit(agent_id: str, run_id: str, type_: str, message: str, data: dict | None = None) -> None:
    # AgentEvent.agent is frozen to the built-in names, so custom agents only
    # feed the in-process registry log (not the events table or the bus).
    event = SimpleNamespace(
        run_id=run_id, ts=datetime.now(UTC), agent=agent_id, type=type_, message=message, data=data or {}
    )
    agents_registry.record_event(event)


def _proposal_exists(key: str) -> bool:
    from bond.product.tables import ProposalRow

    with storage._transaction() as session:
        return session.scalar(select(ProposalRow.id).where(ProposalRow.key == key).limit(1)) is not None


def _already_fired(key: str) -> bool:
    with _lock:
        if key in _fired:
            return True
    return _proposal_exists(key)


def _create_proposal(agent_id: str, spec: CustomAgentSpec, key: str, title: str, body: str, payload: dict) -> str:
    from bond.product.tables import ProposalRow

    proposal = Proposal(
        id=f"pr-{uuid4().hex[:10]}",
        kind=_PROPOSAL_KIND[spec.condition.metric],
        title=title[:200],
        body=body,
        cta="Ver detalle",
        payload=payload,
        created_at=datetime.now(UTC),
    )
    with storage._transaction() as session:
        session.add(
            ProposalRow(id=proposal.id, kind=proposal.kind, key=key, status="open", json=proposal.model_dump_json())
        )
    return proposal.id


def _message(spec: CustomAgentSpec, period: str, value: Decimal, refs: list[str]) -> str:
    c = spec.condition
    target = c.target or "todo"
    if c.metric in ("category_spend", "merchant_spend"):
        if spec.trigger == "weekly" and c.target is None:
            return f"Resumen semanal: llevas {_fmt(value)} gastados en {period}"
        return f"{target}: {_fmt(value)} en {period} (límite {_fmt(c.threshold)})"
    if c.metric == "subscription_price":
        return f"Una suscripción ({target}) subió {_fmt(value)} en {period}"
    if c.metric == "anomaly":
        return f"{len(refs)} cargo(s) fuera de lo normal ({target}) por {_fmt(value)} en {period}"
    return f"{len(refs)} fuga(s) nueva(s) ({target}) por {_fmt(value)} al mes"


def _week_key() -> str:
    year, week, _ = datetime.now(UTC).isocalendar()
    return f"{year}-W{week:02d}"


def _evaluate_one(agent_id: str, spec: CustomAgentSpec, data: _Data, run_id: str) -> dict:
    result = {"agent_id": agent_id, "fired": False, "skipped": None, "effect": spec.effect, "ref": None}
    gate = agents_registry.check_gate(agent_id)
    if gate == "paused":
        result["skipped"] = "paused"
        return result
    # evaluation is local and deterministic: an exhausted budget changes nothing
    _emit(agent_id, run_id, "started", f"{spec.name} revisa su condición")
    if not data.txs:
        _emit(agent_id, run_id, "finished", f"{spec.name} no encontró movimientos")
        result["skipped"] = "no_data"
        return result
    period = _month_key(data.txs[-1].date)
    cond = spec.condition
    if cond.metric == "new_leak_kind":
        prefix = f"custom:{agent_id}:leak:"
        seen = {k[len(prefix):] for k in _fired_keys(prefix)}
        value, refs = _new_leaks(data, cond, None, exclude=seen)
        key = prefix + ",".join(sorted(refs))
    else:
        value, refs = _value(data, spec, period)
        key = f"custom:{agent_id}:{period}"
    if spec.trigger == "weekly":
        key += f":{_week_key()}"
    fires = _fires(spec, value, refs)
    if fires and _already_fired(key):
        fires = False
        result["skipped"] = "already_fired"
    if fires:
        message = _message(spec, period, value, refs)
        payload = {
            "agent_id": agent_id,
            "period": period,
            "metric": cond.metric,
            "target": cond.target,
            "value": f"{value:.2f}",
            "threshold": None if cond.threshold is None else f"{cond.threshold:.2f}",
        }
        if cond.metric == "new_leak_kind":
            payload["leak_ids"] = refs
        if spec.effect == "propose":
            ref = _create_proposal(agent_id, spec, key, message, f"{spec.goal}. {_condition_text(spec)}", payload)
        else:
            ref = f"nt-{uuid4().hex[:10]}"
            with _lock:
                _notifications.append(
                    {"id": ref, "ts": datetime.now(UTC), "agent_id": agent_id, "title": message,
                     "body": spec.goal, "payload": payload}
                )
        with _lock:
            _fired.add(key)
            if cond.metric == "new_leak_kind":
                _fired.update(f"custom:{agent_id}:leak:{leak_id}" for leak_id in refs)
        _touch(agent_id)
        _emit(agent_id, run_id, "decision", message, {"effect": spec.effect, "ref": ref, "period": period})
        result.update(fired=True, ref=ref)
    _emit(agent_id, run_id, "finished", f"{spec.name} terminó ({'disparó' if fires else 'sin cambios'})")
    return result


def _fired_keys(prefix: str) -> set[str]:
    from bond.product.tables import ProposalRow

    with _lock:
        keys = {k for k in _fired if k.startswith(prefix)}
    with storage._transaction() as session:
        for key in session.scalars(select(ProposalRow.key).where(ProposalRow.key.like(prefix + "%"))):
            keys.update(prefix + part for part in key[len(prefix):].split(",") if part)
    return keys


def evaluate(trigger: str, *, run_id: str | None = None) -> list[dict]:
    """Run every active custom agent of ``trigger``; never raises per agent.

    Returns one ``{agent_id, fired, skipped, effect, ref}`` per agent evaluated.
    """
    if trigger not in ALLOWED_TRIGGERS:
        raise ValueError(f"unknown trigger {trigger!r}")
    agents = []
    Row = _row_model()
    with storage._transaction() as session:
        for row in session.scalars(select(Row).where(Row.active.is_(True)).order_by(Row.created_at, Row.id)):
            try:
                spec = CustomAgentSpec.model_validate_json(row.spec_json)
            except ValidationError:
                continue
            if spec.trigger == trigger:
                agents.append((row.id, spec))
    if not agents:
        return []
    run_id = run_id or f"agent{uuid4().hex}"
    data = _Data()
    results = []
    for agent_id, spec in agents:
        try:
            results.append(_evaluate_one(agent_id, spec, data, run_id))
        except Exception as exc:
            logger.warning("Custom agent evaluation failed (%s)", type(exc).__name__)
            _emit(agent_id, run_id, "error", f"{spec.name} falló ({type(exc).__name__})")
            results.append({"agent_id": agent_id, "fired": False, "skipped": "error", "effect": spec.effect, "ref": None})
    return results


def on_run_finished(run_id: str, leaks_found: int) -> list[dict]:
    """Hook for ``agents.runs``: ``on_upload`` always, ``on_leak`` when leaks were found."""
    _sync_quietly()
    results = evaluate("on_upload", run_id=run_id)
    if leaks_found:
        results += evaluate("on_leak", run_id=run_id)
    return results


def _weekly() -> None:
    evaluate("weekly")


def notifications(agent_id: str | None = None, limit: int = 50) -> list[dict]:
    """In-process notifications (``notify`` effect), newest first."""
    with _lock:
        items = list(_notifications)
    if agent_id:
        items = [n for n in items if n["agent_id"] == agent_id]
    return list(reversed(items))[:limit]


def reset_runtime() -> None:
    """Forget notifications and fired keys (tests, demo reset)."""
    with _lock:
        _notifications.clear()
        _fired.clear()


def sync_weekly() -> bool:
    """Register ``_weekly`` in the scheduler only while an active weekly agent exists.

    Called on create/delete, on every run hook and on ``GET /v2/agents``; also at
    import when the DB is already initialized. Returns whether it is registered.
    """
    from bond.product import scheduler

    Row = _row_model()
    needed = False
    with storage._transaction() as session:
        for raw in session.scalars(select(Row.spec_json).where(Row.active.is_(True))):
            try:
                if CustomAgentSpec.model_validate_json(raw).trigger == "weekly":
                    needed = True
                    break
            except ValidationError:
                continue
    if needed:
        scheduler.register_callback(scheduler.WEEKLY, _weekly)
    else:
        scheduler.unregister_callback(scheduler.WEEKLY, _weekly)
    return needed


def _sync_quietly() -> None:
    try:
        sync_weekly()
    except Exception as exc:  # the DB may not be ready yet
        logger.debug("Weekly sync skipped (%s)", type(exc).__name__)


if storage._engine is not None:
    _sync_quietly()
