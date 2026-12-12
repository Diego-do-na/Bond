"""Consultor: answers questions about your money with local tools (docs/consultor.md).

``ask(question, conversation_id=None, *, period=None, on_step=None) -> Answer``

1. The question goes through ``bond.privacy.pipeline`` (plus a local name mask)
   before anything else: that redacted text is what gets parsed, stored and,
   in live mode, sent to Claude.
2. **dry** (default, no key, airplane mode, budget exhausted, or any live
   failure): a Spanish rule parser (regex + category dictionary + merchant
   catalog + months/relative periods) fills the slots of a ``Plan``; follow-up
   questions ("¿y el trimestre pasado?", "¿y en Uber?") reuse the slots of the
   previous turn (``conversation_turn.context``).
3. **live**: Claude runs ``llm.run_tool_loop`` with the same tools of
   ``consultant_query.QueryEngine``. Only the redacted question and aggregated
   or redacted tool outputs reach it (``already_redacted=True`` only there).
   Claude writes the text; the metric/chart/table blocks are rebuilt locally
   from its last tool call, so figures never come from the model.
4. The answer is blocks (text + metric + chart/table when it applies, leak
   blocks when an open leak shows up, suggestions), ``explain`` (3 levels),
   ``tx_refs`` and ``pinnable`` (``WidgetQuery``) for structured queries.
5. Conversations and turns are persisted (``conversation`` /
   ``conversation_turn``).

The agent is ``consultor`` in ``bond.product.agents_registry``: a paused
Consultor raises ``ConsultorPaused``; over budget it answers in dry mode.
Ollama is never used to answer (only, optionally, by the privacy pipeline).
Nothing here logs questions or transaction descriptions.
"""
from __future__ import annotations

import json
import logging
import re
import time
import unicodedata
import uuid
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import func, select

from bond.agents import consultant_query as cq
from bond.api.v2.schemas import (
    CATEGORIES,
    Answer,
    AskStep,
    ChartBlock,
    ChartSeries,
    Explain,
    LeakBlock,
    MetricBlock,
    Period,
    SuggestionBlock,
    TableBlock,
    TableColumn,
    TextBlock,
    TraceStep,
    WidgetQuery,
    WidgetSlots,
)
from bond.core import llm, storage
from bond.core.config import get_settings
from bond.core.models import AgentEvent, Transaction
from bond.ingest.merchants import MERCHANTS
from bond.privacy import outbound, regex_redact, verify
from bond.privacy.pipeline import redact_transactions
from bond.product import agents_registry
from bond.product import workspace as ws

__all__ = [
    "AGENT_ID",
    "ConsultorPaused",
    "ConversationNotFound",
    "Plan",
    "ask",
    "conversation_exists",
    "get_conversation",
    "list_conversations",
    "parse",
    "redact_question",
]

logger = logging.getLogger(__name__)

AGENT_ID = "consultor"
MAX_LIVE_STEPS = 6
TITLE_CHARS = 60
MAX_LEAK_BLOCKS = 3

SYSTEM_PROMPT = (
    "Eres el Consultor de Bond. Respondes preguntas sobre el dinero del usuario en español de México, "
    "en 1 a 3 frases claras. Usa SIEMPRE las herramientas para obtener cifras y no inventes ninguna; "
    "montos con $ y 2 decimales. Los periodos son {{kind: month|quarter|year, ref}}. "
    "Fecha de referencia (último movimiento): {today}. Periodo por defecto: {period}. "
    "Contexto estructurado del turno anterior (para preguntas de seguimiento): {context}."
)


class ConsultorPaused(RuntimeError):
    """The Consultor is paused in the agent registry."""


class ConversationNotFound(KeyError):
    """``conversation_id`` does not exist."""


# --- text normalization ------------------------------------------------------------


def _fold(text: str) -> str:
    decomposed = unicodedata.normalize("NFD", text)
    return "".join(c for c in decomposed if not unicodedata.combining(c)).lower()


def _norm(text: str) -> str:
    """Lowercase, accents out, punctuation as spaces (keeps ``&`` and ``+``)."""
    return " ".join(re.sub(r"[^\w&+]+", " ", _fold(text)).split())


# --- dictionaries ----------------------------------------------------------------

MONTHS = {
    "enero": 1, "febrero": 2, "marzo": 3, "abril": 4, "mayo": 5, "junio": 6, "julio": 7,
    "agosto": 8, "septiembre": 9, "setiembre": 9, "octubre": 10, "noviembre": 11, "diciembre": 12,
}
MONTH_NAMES = ("enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto",
               "septiembre", "octubre", "noviembre", "diciembre")
_QUARTER_ORD = {"primer": 1, "primero": 1, "1er": 1, "segundo": 2, "2do": 2, "tercer": 3, "tercero": 3,
                "3er": 3, "cuarto": 4, "4to": 4}
_KIND_WORDS = {"mes": "month", "trimestre": "quarter", "ano": "year"}

CATEGORY_WORDS: dict[str, list[str]] = {
    "Súper": ["super", "supermercado", "supermercados", "despensa", "mandado", "abarrotes"],
    "Comida": ["comida", "comidas", "restaurante", "restaurantes", "cafe", "cafes", "antojos", "comer fuera"],
    "Transporte": ["transporte", "gasolina", "combustible", "taxi", "taxis", "movilidad"],
    "Servicios": ["servicios", "luz", "agua", "telefono", "internet", "celular"],
    "Suscripciones": ["suscripciones", "suscripcion", "streaming"],
    "Entretenimiento": ["entretenimiento", "cine", "diversion"],
    "Salud": ["salud", "farmacia", "farmacias", "medicinas", "medico", "doctor"],
    "Compras": ["compras", "ropa"],
    "Educación": ["educacion", "escuela", "colegiatura", "cursos"],
    "Comisiones": ["comisiones", "comision", "cargos del banco", "cargos bancarios"],
    "Transferencias": ["transferencias", "transferencia"],
    "Otros": ["otros gastos", "en otros"],
}

_GENERIC_MERCHANTS = {"Comisión bancaria", "Gasolinera", "Farmacia", "Nómina", "SPEI recibido"}
_EXTRA_ALIASES = {
    "disney": "Disney+", "disney plus": "Disney+", "hbo": "HBO Max", "prime video": "Amazon Prime",
    "prime": "Amazon Prime", "youtube": "YouTube Premium", "office": "Microsoft 365", "dominos": "Domino's",
    "walmart": "Walmart", "aurrera": "Bodega Aurrera", "smartfit": "Smart Fit", "mercadolibre": "Mercado Libre",
    "didi": "DiDi", "totalplay": "Totalplay", "cfe": "CFE",
}


def _merchant_aliases() -> list[tuple[str, str]]:
    aliases: dict[str, str] = {}
    for _pattern, name, _category in MERCHANTS:
        if name in _GENERIC_MERCHANTS:
            continue
        aliases.setdefault(_norm(name), name)
    for alias, name in _EXTRA_ALIASES.items():
        aliases[alias] = name
    return sorted(aliases.items(), key=lambda kv: (-len(kv[0]), kv[0]))


MERCHANT_ALIASES = _merchant_aliases()

INTENT_PATTERNS: list[tuple[str, str]] = [
    ("compare", r"\bcompar|\bvs\b|\bversus\b|\bcontra\b|\bfrente a\b"),
    ("source", r"de donde (?:sale|salen|viene|vienen)|como lo calculaste|como calculaste|que movimientos son"),
    ("upcoming_charges", r"cargos vienen|que (?:cargos|cobros|pagos) (?:vienen|siguen|tengo)|"
                         r"proximos? (?:cargos|cobros|pagos)|por cobrar|me van a cobrar|se (?:me )?va a cobrar"),
    ("subscriptions", r"\bmis suscripciones\b|que suscripciones|cuales suscripciones|suscripciones tengo|"
                      r"suscripciones activas"),
    ("leaks_summary", r"\bfugas?\b|donde se me va|en que se me va el dinero|puedo ahorrar"),
    ("forecast", r"pronostic|voy a gastar|proyecci|proximo mes|mes que viene|cuanto gastare"),
    ("anomalies", r"\braro|anomal|inusual|fuera de lo normal|extran"),
    ("spend_by_category", r"en que (?:gaste|gasto|se me fue|se va)|por categoria|categorias"),
    ("top_merchants", r"\bcomercios\b|donde (?:gaste|gasto) mas|a quien le (?:pago|pague) mas|\btop\b"),
    ("spend_trend", r"tendencia|mes a mes|cada mes|por mes\b|como ha ido|como va|evolucion"),
    ("income_total", r"ingres|\bgane\b|me pagaron|me entro|entraron|\bcobre\b|cuanto recibi"),
    ("balance", r"\bbalance\b|ahorre\b|me sobro|me queda|cuanto ahorro"),
    ("transactions", r"\bmovimientos\b|muestrame|lista de|ensename|\bcargos de\b|\bdetalle\b"),
    ("spend_total", r"cuanto (?:gaste|gasto|llevo|pague|pago|he gastado|se fue)|\bgast|\bpague\b|\bpago\b"),
]
_COUNT_RE = re.compile(r"cuant[oa]s (?:veces|cargos|compras|pagos)")
# Questions without a structured query: no WidgetQuery for them.
_PIN_INTENTS = {
    "spend_total": "spend_total", "spend_by_category": "spend_by_category", "spend_trend": "spend_trend",
    "top_merchants": "top_merchants", "income_total": "income_total", "balance": "balance",
    "leaks_summary": "leaks_summary", "upcoming_charges": "upcoming_charges", "subscriptions": "spend_total",
}

INTENT_LABELS = {
    "spend_total": "gasto", "spend_by_category": "gasto por categoría", "spend_trend": "tendencia de gasto",
    "top_merchants": "comercios con más gasto", "income_total": "ingresos", "balance": "balance",
    "leaks_summary": "fugas", "upcoming_charges": "próximos cargos", "subscriptions": "suscripciones",
    "compare": "comparación", "compare_entities": "comparación", "forecast": "pronóstico de gasto",
    "anomalies": "cargos fuera de lo normal", "transactions": "movimientos", "source": "de dónde sale la cifra",
    "unknown": "pregunta sin reconocer",
}

SUGGESTED = (
    "¿Cuánto gasté en comida este mes?",
    "¿Qué cargos vienen?",
    "¿Mis suscripciones?",
    "Compara este mes contra el mes pasado",
)

# Words that never count as a person's name in a question (folded).
_KNOWN_WORDS = set(MONTHS) | {w for words in CATEGORY_WORDS.values() for p in words for w in p.split()} | {
    _norm(c) for c in CATEGORIES
} | {w for alias, _ in MERCHANT_ALIASES for w in alias.split()} | set(
    "cuanto cuanta cuantos cuantas que como cual cuales donde cuando quien gaste gasto gastos gasta llevo pague "
    "pago pagos compara comparar contra versus este esta estos mes meses trimestre ano anos pasado pasada anterior "
    "actual mis tus sus para por con sin los las del una uno unos hay tengo tuve sale salen vienen viene cargos "
    "cargo cobros suscripciones fugas fuga ingresos ingreso balance ahorro ahorre muestrame dime dame ensename "
    "lista movimientos comercios tendencia pronostico proximo proximos dias semana quincena raro algo cosas "
    "todo todos total gasto en y el la de lo mi tu su se me te le nos dinero cuenta banco tarjeta abiertas "
    "pendientes primer segundo tercer cuarto calculaste".split()
)


# --- plan ----------------------------------------------------------------------


@dataclass
class Plan:
    """Structured interpretation of a question (the slots of the turn)."""

    intent: str
    metric: str = "spend"
    category: str | None = None
    merchant: str | None = None
    period: Period | None = None
    period_b: Period | None = None
    by: str = "total"
    n: int = 5
    days: int = 30
    status: str | None = None
    entities: list[list[str]] = field(default_factory=list)  # compare_entities: [[kind, name], ...]
    inherited: bool = False

    def context(self) -> dict:
        slots = {
            "metric": self.metric,
            "category": self.category,
            "merchant": self.merchant,
            "period": {"kind": self.period.kind, "ref": self.period.ref} if self.period else None,
            "period_b": {"kind": self.period_b.kind, "ref": self.period_b.ref} if self.period_b else None,
            "by": self.by,
            "n": self.n,
            "days": self.days,
            "status": self.status,
            "entities": self.entities,
        }
        return {"intent": self.intent, "slots": slots}

    @classmethod
    def from_context(cls, ctx: dict | None) -> Plan | None:
        if not ctx or not ctx.get("intent"):
            return None
        s = ctx.get("slots") or {}
        try:
            return cls(
                intent=ctx["intent"],
                metric=s.get("metric") or "spend",
                category=s.get("category"),
                merchant=s.get("merchant"),
                period=cq.as_period(s.get("period")),
                period_b=cq.as_period(s.get("period_b")),
                by=s.get("by") or "total",
                n=int(s.get("n") or 5),
                days=int(s.get("days") or 30),
                status=s.get("status"),
                entities=list(s.get("entities") or []),
            )
        except (ValueError, TypeError):
            return None


# --- parser ----------------------------------------------------------------------


def _containing(kind: str, day: date) -> Period:
    return ws.parse_period(kind, latest=day)


def _month_period(month: int, year: int | None, today: date) -> Period:
    if year is None:
        year = today.year if month <= today.month else today.year - 1
    return Period(kind="month", ref=f"{year:04d}-{month:02d}")


def find_period(text: str, today: date) -> tuple[Period | None, bool]:
    """``(period, back)`` from normalized ``text``; ``back`` = bare "pasado/anterior"."""
    m = re.search(r"\b(" + "|".join(_QUARTER_ORD) + r")\s+trimestre(?:\s+(?:de|del)\s+(?:ano\s+)?(\d{4}))?", text)
    if m:
        year = int(m.group(2)) if m.group(2) else today.year
        return Period(kind="quarter", ref=f"{year}-Q{_QUARTER_ORD[m.group(1)]}"), False
    m = re.search(r"\bq([1-4])(?:\s+(?:de\s+|del\s+)?(\d{4}))?\b", text) or None
    if m:
        year = int(m.group(2)) if m.group(2) else today.year
        return Period(kind="quarter", ref=f"{year}-Q{m.group(1)}"), False
    m = re.search(r"\b(\d{4})\s+q([1-4])\b", text)
    if m:
        return Period(kind="quarter", ref=f"{m.group(1)}-Q{m.group(2)}"), False
    m = re.search(r"\b(?:este|esta|en lo que va del|en lo que va de este)\s+(mes|trimestre|ano)\b", text) or \
        re.search(r"\b(mes|trimestre|ano)\s+actual\b", text)
    if m:
        return _containing(_KIND_WORDS[m.group(1)], today), False
    m = re.search(r"\b(mes|trimestre|ano)\s+(?:pasado|anterior)\b", text)
    if m:
        return ws.previous_period(_containing(_KIND_WORDS[m.group(1)], today)), False
    m = re.search(r"\b(" + "|".join(MONTHS) + r")\b(?:\s+(?:de|del)\s+(\d{4}))?", text)
    if m:
        return _month_period(MONTHS[m.group(1)], int(m.group(2)) if m.group(2) else None, today), False
    m = re.search(r"\b(?:en|del|de|el|ano|durante)\s+(20(?:1[5-9]|2\d|3[0-5]))\b", text)
    if m:
        return Period(kind="year", ref=m.group(1)), False
    if re.search(r"\b(?:pasado|pasada|anterior|antes)\b", text):
        return None, True
    return None, False


def find_category(text: str) -> tuple[str | None, int]:
    best: tuple[int, str] | None = None
    for name, words in CATEGORY_WORDS.items():
        for word in words:
            m = re.search(rf"(?<!\w){re.escape(word)}(?!\w)", text)
            if m and (best is None or m.start() < best[0]):
                best = (m.start(), name)
    return (best[1], best[0]) if best else (None, -1)


def find_merchant(text: str) -> tuple[str | None, int]:
    taken: list[tuple[int, int]] = []
    found: list[tuple[int, str]] = []
    for alias, name in MERCHANT_ALIASES:
        for m in re.finditer(rf"(?<!\w){re.escape(alias)}(?!\w)", text):
            if any(m.start() < e and s < m.end() for s, e in taken):
                continue
            taken.append((m.start(), m.end()))
            found.append((m.start(), name))
    if not found:
        return None, -1
    pos, name = min(found)
    return name, pos


def detect_intent(text: str) -> str | None:
    for intent, pattern in INTENT_PATTERNS:
        if re.search(pattern, text):
            return intent
    return None


def _days(text: str) -> int:
    m = re.search(r"\b(\d{1,3})\s+dias\b", text)
    if m:
        return max(1, min(int(m.group(1)), 120))
    if re.search(r"\bsemana\b", text):
        return 7
    if re.search(r"\bquincena\b", text):
        return 15
    return 30


def _parse_side(text: str, today: date, anchor: Period | None) -> tuple[Period | None, str | None, str | None]:
    period, back = find_period(text, today)
    if period is None and back and anchor is not None:
        period = ws.previous_period(anchor)
    category, _ = find_category(text)
    merchant, _ = find_merchant(text)
    return period, category, merchant


def parse(question: str, today: date, previous: dict | None = None, default_period: Period | None = None) -> Plan:
    """Fill the slots of ``question`` (already redacted). See docs/consultor.md."""
    text = _norm(question)
    prev = Plan.from_context(previous)
    default = default_period or _containing("month", today)
    intent = detect_intent(text)
    count = bool(_COUNT_RE.search(text))
    if count:
        intent = "spend_total"
    category, cpos = find_category(text)
    merchant, mpos = find_merchant(text)
    period, back = find_period(text, today)

    if intent == "compare":
        return _parse_compare(text, today, prev, default, category, merchant)
    if intent == "source":
        return Plan(intent="source", period=prev.period if prev else default)
    if intent == "subscriptions":
        category, merchant = "Suscripciones", None

    inherited = False
    has_slot = bool(category or merchant or period or back or count or re.match(r"y\b", text))
    if intent is None:
        if prev is not None and has_slot and prev.intent not in ("unknown", "source"):
            plan = replace(prev, inherited=True)
            inherited = True
        elif category or merchant or period:
            plan = Plan(intent="spend_total")
            if prev is not None:
                plan.period = prev.period
        else:
            return Plan(intent="unknown", period=prev.period if prev else default)
    else:
        plan = Plan(intent=intent)
        if prev is not None and prev.intent == intent:
            plan.category, plan.merchant, plan.metric = prev.category, prev.merchant, prev.metric
        if prev is not None:
            plan.period = prev.period

    if category and merchant:
        # both named: keep the one mentioned first as the filter
        if cpos <= mpos:
            merchant = None
        else:
            category = None
    if category:
        plan.category, plan.merchant = category, None
        if plan.intent == "subscriptions" and category != "Suscripciones":
            plan.intent = "spend_total"
    elif merchant:
        plan.merchant, plan.category = merchant, None
        if plan.intent == "subscriptions":
            plan.intent = "spend_total"

    if period is not None:
        plan.period = period
    elif back and plan.period is not None and inherited:
        plan.period = ws.previous_period(plan.period)
    elif back:
        plan.period = ws.previous_period(plan.period or default)
    if plan.period is None:
        plan.period = default

    if count:
        plan.metric = "tx_count"
    elif plan.intent == "spend_total" and not inherited:
        plan.metric = "spend"
    if plan.intent == "upcoming_charges":
        plan.days = _days(text) if not inherited or re.search(r"\bdias\b|semana|quincena", text) else plan.days
    if plan.intent == "top_merchants":
        m = re.search(r"\b(\d{1,2})\s+comercios\b|\btop\s+(\d{1,2})\b", text)
        if m:
            plan.n = int(m.group(1) or m.group(2))
    if plan.intent == "leaks_summary":
        if re.search(r"abiert|pendient", text):
            plan.status = "open"
        elif re.search(r"resuelt", text):
            plan.status = "resolved"
        elif not inherited:
            plan.status = None
    plan.inherited = inherited
    return plan


def _parse_compare(text: str, today: date, prev: Plan | None, default: Period,
                   category: str | None, merchant: str | None) -> Plan:
    body = re.sub(r"^.*?\bcompar\w*\s*", "", text) if re.search(r"\bcompar", text) else text
    parts = re.split(r"\b(?:contra|vs|versus|frente a|con respecto a)\b", body, maxsplit=1)
    left = parts[0]
    right = parts[1] if len(parts) > 1 else ""
    pa, ca, ma = _parse_side(left, today, None)
    pb, cb, mb = _parse_side(right, today, pa or (prev.period if prev else default))
    entity_a = ("category", ca) if ca else (("merchant", ma) if ma else None)
    entity_b = ("category", cb) if cb else (("merchant", mb) if mb else None)
    if entity_a and entity_b and entity_a != entity_b and not (pa and pb and pa != pb):
        period = pa or pb or (prev.period if prev else default)
        return Plan(intent="compare_entities", period=period, entities=[list(entity_a), list(entity_b)])
    if pa is None and pb is None:
        pa = prev.period if prev and prev.period else default
        pb = ws.previous_period(pa)
    elif pa is None:
        pa = prev.period if prev and prev.period and prev.period != pb else default
        if pa == pb:
            pa = default if pb != default else ws.previous_period(pb)
    elif pb is None:
        pb = ws.previous_period(pa)
    by = "category" if re.search(r"por categoria", text) else ("merchant" if re.search(r"por comercio", text) else "total")
    plan = Plan(intent="compare", period=pa, period_b=pb, by=by)
    plan.category = ca or cb or (prev.category if prev and not (ma or mb) else None)
    plan.merchant = None if plan.category else (ma or mb or (prev.merchant if prev else None))
    return plan


# --- privacy of the question -----------------------------------------------------------


def _mask_names(text: str) -> str:
    """Replace runs of 2+ capitalized unknown words (a possible person's name) with [NOMBRE]."""
    words = list(re.finditer(r"[^\W\d_]+", text))
    out, run, last = [], [], 0

    def flush() -> None:
        nonlocal run
        if len(run) >= 2:
            out.append((run[0].start(), run[-1].end()))
        run = []

    for i, m in enumerate(words):
        word = m.group(0)
        folded = _fold(word)
        gap = text[words[i - 1].end():m.start()] if i else ""
        if run and re.search(r"[^\s]", gap):
            flush()
        if len(word) <= 2 or folded in ("del", "las", "los"):
            continue
        if word[0].isupper() and folded not in _KNOWN_WORDS:
            run.append(m)
        else:
            flush()
    flush()
    pieces = []
    for start, end in out:
        pieces.append(text[last:start])
        pieces.append("[NOMBRE]")
        last = end
    pieces.append(text[last:])
    return "".join(pieces)


def redact_question(question: str, *, use_llm: bool = False) -> str:
    """The question after ``bond.privacy.pipeline`` and the local name mask.

    This is the only form of the question that is parsed, stored or sent out.
    """
    tx = Transaction(
        id=f"q-{uuid.uuid4().hex[:12]}", date=date.today(), amount=Decimal("0.00"), description=question,
        merchant=None, category=None, source="consultor", raw_hash="-",
    )
    result = redact_transactions([tx], use_llm=use_llm)
    if result.transactions and result.transactions[0].description != _WHOLE_TOKEN:
        text = result.transactions[0].description
    else:
        # header_strip dropped it ("periodo"…) or verify blanked it whole (e.g. a phone
        # followed by a comma escapes the TEL regex): mask only what verify objects to.
        text = _fine_redact(question)
    return _mask_names(text)


_WHOLE_TOKEN = "[DESCRIPCION_TACHADA]"


def _fine_redact(text: str) -> str:
    """Regex redaction, then long digit runs and '@' words masked; verified again."""
    out = regex_redact.redact(text)[0]
    out = re.sub(r"\S*@\S*", "[EMAIL]", out)
    out = re.sub(r"\d[\d .-]{8,}\d", lambda m: "[NUMERO]" if len(re.sub(r"\D", "", m.group(0))) >= 10 else m.group(0), out)
    return verify.enforce(out)


# --- formatting --------------------------------------------------------------------


def _fmt(value) -> str:
    amount = Decimal(str(value))
    sign = "-" if amount < 0 else ""
    return f"{sign}${abs(amount):,.2f}"


def period_label(period: Period) -> str:
    if period.kind == "month":
        return f"{MONTH_NAMES[int(period.ref[5:7]) - 1]} de {period.ref[:4]}"
    if period.kind == "quarter":
        q = int(period.ref[-1])
        ordinal = {1: "1.er", 2: "2.º", 3: "3.er", 4: "4.º"}[q]
        return f"el {ordinal} trimestre de {period.ref[:4]}"
    return f"{period.ref}"


def period_short(period: Period) -> str:
    if period.kind == "month":
        return f"{MONTH_NAMES[int(period.ref[5:7]) - 1][:3]} {period.ref[:4]}"
    if period.kind == "quarter":
        return f"{period.ref[:4]}-T{period.ref[-1]}"
    return period.ref


def _subject(plan: Plan) -> str:
    return plan.merchant or plan.category or "total"


def _subject_text(plan: Plan) -> str:
    if plan.merchant:
        return f"en {plan.merchant}"
    if plan.category:
        return f"en {plan.category}"
    return "en total"


def describe(plan: Plan) -> str:
    """One-line Spanish summary of the plan for the ``consultor.parse`` step."""
    parts = [INTENT_LABELS.get(plan.intent, plan.intent)]
    if plan.metric == "tx_count":
        parts[0] = "número de cargos"
    if plan.category:
        parts.append(plan.category)
    if plan.merchant:
        parts.append(plan.merchant)
    if plan.entities:
        parts.append(" contra ".join(name for _, name in plan.entities))
    if plan.intent == "upcoming_charges":
        parts.append(f"próximos {plan.days} días")
    elif plan.intent == "compare" and plan.period and plan.period_b:
        parts.append(f"{period_label(plan.period)} contra {period_label(plan.period_b)}")
    elif plan.period and plan.intent not in ("leaks_summary", "forecast", "unknown"):
        parts.append(period_label(plan.period))
    if plan.inherited:
        parts.append("(sigo la pregunta anterior)")
    return "Entendí: " + " · ".join(parts)


# --- rendering -------------------------------------------------------------------


@dataclass
class Rendered:
    blocks: list = field(default_factory=list)
    short: str = ""
    detail: str = ""
    tx_refs: list[str] = field(default_factory=list)
    merchants: set[str] = field(default_factory=set)
    leak_ids: set[str] = field(default_factory=set)
    pin: bool = True


def _num(value: Any) -> float:
    return float(Decimal(str(value)))


def _suggest(text: str, value: str | None = None) -> SuggestionBlock:
    return SuggestionBlock(text=text, action="ask", value=value or text)


def _follow_ups(plan: Plan) -> list[SuggestionBlock]:
    if plan.period is not None and plan.period.kind == "quarter":
        back = "¿Y el trimestre pasado?"
    elif plan.period is not None and plan.period.kind == "year":
        back = "¿Y el año pasado?"
    else:
        back = "¿Y el mes pasado?"
    return [_suggest(back), _suggest("¿De dónde sale?")]


def _render_spend_total(plan: Plan, engine: cq.QueryEngine) -> Rendered:
    r = engine.spend(plan.metric, plan.category, plan.merchant, plan.period)
    per = cq.as_period(r["period"])
    prev = cq.as_period(r["previous"]["period"])
    subject = _subject(plan)
    title = subject[:1].upper() + subject[1:]
    refs = r["tx_refs"]
    if plan.metric == "tx_count":
        total = int(r["total"])
        text = (f"En {period_label(per)} tuviste {total} cargos {_subject_text(plan)}."
                if total else f"No encontré cargos {_subject_text(plan)} en {period_label(per)}.")
        value, unit, delta = str(total), "count", str(total - int(r["previous"]["total"]))
        series = [float(p["amount"]) for p in r["by_month"]]
    else:
        total = Decimal(r["total"])
        text = (f"En {period_label(per)} gastaste {_fmt(total)} {_subject_text(plan)} ({r['count']} movimientos)."
                if total else f"No encontré gastos {_subject_text(plan)} en {period_label(per)}.")
        value, unit = r["total"], "MXN"
        delta = f"{total - Decimal(r['previous']['total']):.2f}"
        series = [_num(p["amount"]) for p in r["by_month"]]
    blocks: list = [
        TextBlock(text=text, tx_refs=refs),
        MetricBlock(label=f"{title} · {period_short(per)}", value=value, unit=unit, delta=delta,
                    delta_label=f"contra {period_short(prev)}", tx_refs=refs),
    ]
    if len(r["by_month"]) >= 2:
        blocks.append(ChartBlock(title=f"{title} por mes", kind="bar", unit=unit,
                                 x=[p["month"] for p in r["by_month"]],
                                 series=[ChartSeries(name=title, data=series)]))
    blocks.extend(_follow_ups(plan))
    merchants = {engine.merchant[i] for i in refs} if (plan.category or plan.merchant) else set()
    detail = (f"Sumé los {r['count']} cargos {_subject_text(plan)} del {ws.period_bounds(per)[0].isoformat()} al "
              f"{ws.period_bounds(per)[1].isoformat()} y los comparé contra {period_label(prev)} "
              f"({_fmt(r['previous']['total']) if unit == 'MXN' else r['previous']['total']}).")
    return Rendered(blocks, text, detail, refs, merchants)


def _render_by_category(plan: Plan, engine: cq.QueryEngine) -> Rendered:
    per = plan.period
    r = engine.compare(per, ws.previous_period(per), by="category")
    rows = sorted((row for row in r["rows"] if Decimal(row["a"]) > 0), key=lambda x: -Decimal(x["a"]))
    total = Decimal(r["a"])
    a_refs = [t.id for t in engine.select(per, sign="charge")]
    if not rows:
        text = f"No encontré gastos en {period_label(per)}."
        return Rendered([TextBlock(text=text)], text, text, [], set())
    top = rows[0]
    share = Decimal(top["a"]) / total * 100 if total else Decimal("0")
    text = (f"En {period_label(per)} gastaste {_fmt(total)}; lo que más pesa es {top['key']} "
            f"con {_fmt(top['a'])} ({share:.0f} %).")
    blocks: list = [
        TextBlock(text=text, tx_refs=a_refs),
        ChartBlock(title=f"Gasto por categoría · {period_short(per)}", kind="donut", unit="MXN",
                   x=[row["key"] for row in rows], series=[ChartSeries(name="Gasto", data=[_num(row["a"]) for row in rows])]),
        TableBlock(
            title="Gasto por categoría",
            columns=[TableColumn(key="categoria", label="Categoría"),
                     TableColumn(key="monto", label="Monto", format="money"),
                     TableColumn(key="anterior", label=f"{period_short(cq.as_period(r['period_b']))}", format="money")],
            rows=[{"categoria": row["key"], "monto": row["a"], "anterior": row["b"]} for row in rows],
            tx_refs=a_refs,
        ),
        *_follow_ups(plan),
    ]
    detail = (f"Agrupé los cargos de {period_label(per)} por categoría (clasificador con tus correcciones) y los "
              f"puse junto a {period_label(cq.as_period(r['period_b']))}.")
    return Rendered(blocks, text, detail, a_refs, set())


def _render_trend(plan: Plan, engine: cq.QueryEngine) -> Rendered:
    end = ws.period_bounds(plan.period)[1]
    month = Period(kind="month", ref=f"{end:%Y-%m}")
    r = engine.spend(plan.metric if plan.metric in ("spend", "income", "balance") else "spend",
                     plan.category, plan.merchant, month)
    points = r["by_month"]
    values = [Decimal(str(p["amount"])) for p in points]
    subject = _subject(plan)
    title = subject[:1].upper() + subject[1:]
    refs = [t.id for p in points for t in engine.select(Period(kind="month", ref=p["month"]), plan.category,
                                                          plan.merchant, "charge")]
    if values:
        avg = sum(values, Decimal("0")) / len(values)
        hi = max(range(len(values)), key=lambda i: values[i])
        text = (f"De {period_label(Period(kind='month', ref=points[0]['month']))} a "
                f"{period_label(Period(kind='month', ref=points[-1]['month']))} tu gasto {_subject_text(plan)} "
                f"promedió {_fmt(avg)} al mes; el mes más alto fue "
                f"{period_label(Period(kind='month', ref=points[hi]['month']))} con {_fmt(values[hi])}.")
    else:
        text = "No hay meses con datos para mostrar la tendencia."
    blocks: list = [TextBlock(text=text, tx_refs=refs)]
    if points:
        blocks.append(ChartBlock(title=f"{title} por mes", kind="line", unit="MXN", x=[p["month"] for p in points],
                                 series=[ChartSeries(name=title, data=[float(v) for v in values])]))
    blocks.append(_suggest("¿Cuánto voy a gastar el próximo mes?"))
    detail = "Sumé el gasto de cada mes (hasta 6 meses) que termina en el periodo elegido."
    return Rendered(blocks, text, detail, refs, set())


def _render_top_merchants(plan: Plan, engine: cq.QueryEngine) -> Rendered:
    r = engine.top_merchants(plan.period, plan.n, plan.category)
    per = cq.as_period(r["period"])
    items = r["items"]
    refs = r["tx_refs"]
    if not items:
        text = f"No encontré gastos en {period_label(per)}."
        return Rendered([TextBlock(text=text)], text, text, [], set())
    first = items[0]
    text = (f"Donde más gastaste en {period_label(per)} fue {first['merchant']} con {_fmt(first['amount'])} "
            f"({first['count']} movimientos).")
    blocks: list = [
        TextBlock(text=text, tx_refs=refs),
        ChartBlock(title=f"Top comercios · {period_short(per)}", kind="bar", unit="MXN",
                   x=[i["merchant"] for i in items], series=[ChartSeries(name="Gasto", data=[_num(i["amount"]) for i in items])]),
        TableBlock(
            title="Top comercios",
            columns=[TableColumn(key="comercio", label="Comercio"), TableColumn(key="monto", label="Total", format="money"),
                     TableColumn(key="movimientos", label="Movimientos", format="count")],
            rows=[{"comercio": i["merchant"], "monto": i["amount"], "movimientos": i["count"]} for i in items],
            tx_refs=refs,
        ),
        *_follow_ups(plan),
    ]
    detail = (f"Agrupé los cargos de {period_label(per)} por comercio normalizado (variantes juntas) y ordené por "
              f"monto; hay {r['merchants_count']} comercios en total.")
    merchants = {engine.merchant[i] for i in refs}
    return Rendered(blocks, text, detail, refs, merchants)


def _render_subscriptions(plan: Plan, engine: cq.QueryEngine) -> Rendered:
    r = engine.top_merchants(plan.period, 20, "Suscripciones")
    per = cq.as_period(r["period"])
    items, refs = r["items"], r["tx_refs"]
    if not items:
        text = f"No encontré cargos de suscripciones en {period_label(per)}."
        return Rendered([TextBlock(text=text)], text, text, [], set())
    text = (f"En {period_label(per)} pagaste {len(items)} suscripciones por {_fmt(r['total'])}. "
            f"La más cara es {items[0]['merchant']} ({_fmt(items[0]['amount'])}).")
    blocks: list = [
        TextBlock(text=text, tx_refs=refs),
        MetricBlock(label=f"Suscripciones · {period_short(per)}", value=r["total"], unit="MXN", tx_refs=refs),
        TableBlock(
            title="Tus suscripciones",
            columns=[TableColumn(key="servicio", label="Servicio"), TableColumn(key="monto", label="Pagado", format="money"),
                     TableColumn(key="cargos", label="Cargos", format="count")],
            rows=[{"servicio": i["merchant"], "monto": i["amount"], "cargos": i["count"]} for i in items],
            tx_refs=refs,
        ),
        *_follow_ups(plan),
    ]
    detail = (f"Tomé los cargos clasificados como Suscripciones en {period_label(per)} y los agrupé por servicio.")
    return Rendered(blocks, text, detail, refs, {engine.merchant[i] for i in refs})


def _render_income(plan: Plan, engine: cq.QueryEngine) -> Rendered:
    r = engine.income(plan.period)
    per = cq.as_period(r["period"])
    prev = engine.spend("income", None, None, ws.previous_period(per))
    total = Decimal(r["total"])
    refs = r["tx_refs"]
    text = (f"En {period_label(per)} te entraron {_fmt(total)} en {r['count']} abonos."
            if total else f"No encontré ingresos en {period_label(per)}.")
    blocks: list = [
        TextBlock(text=text, tx_refs=refs),
        MetricBlock(label=f"Ingresos · {period_short(per)}", value=r["total"], unit="MXN",
                    delta=f"{total - Decimal(prev['total']):.2f}",
                    delta_label=f"contra {period_short(ws.previous_period(per))}", tx_refs=refs),
    ]
    if r["sources"]:
        blocks.append(TableBlock(
            title="De dónde entró",
            columns=[TableColumn(key="fuente", label="Fuente"), TableColumn(key="monto", label="Monto", format="money"),
                     TableColumn(key="abonos", label="Abonos", format="count")],
            rows=[{"fuente": s["source"], "monto": s["amount"], "abonos": s["count"]} for s in r["sources"]],
            tx_refs=refs,
        ))
    blocks.extend(_follow_ups(plan))
    detail = f"Sumé los abonos de {period_label(per)} (montos negativos en el estado de cuenta) y los agrupé por fuente."
    return Rendered(blocks, text, detail, refs, set())


def _render_balance(plan: Plan, engine: cq.QueryEngine) -> Rendered:
    r = engine.spend("balance", None, None, plan.period)
    per = cq.as_period(r["period"])
    spend = engine.spend("spend", None, None, per)
    income = engine.spend("income", None, None, per)
    balance = Decimal(r["total"])
    refs = r["tx_refs"]
    verb = "te quedaron" if balance >= 0 else "te faltaron"
    text = (f"En {period_label(per)} entraron {_fmt(income['total'])} y salieron {_fmt(spend['total'])}: "
            f"{verb} {_fmt(abs(balance))}.")
    blocks: list = [
        TextBlock(text=text, tx_refs=refs),
        MetricBlock(label=f"Balance · {period_short(per)}", value=r["total"], unit="MXN",
                    delta=f"{balance - Decimal(r['previous']['total']):.2f}",
                    delta_label=f"contra {period_short(cq.as_period(r['previous']['period']))}", tx_refs=refs),
    ]
    if len(r["by_month"]) >= 2:
        blocks.append(ChartBlock(title="Balance por mes", kind="bar", unit="MXN", x=[p["month"] for p in r["by_month"]],
                                 series=[ChartSeries(name="Balance", data=[_num(p["amount"]) for p in r["by_month"]])]))
    blocks.extend(_follow_ups(plan))
    detail = "Balance = ingresos (abonos) menos gastos (cargos) del periodo."
    return Rendered(blocks, text, detail, refs, set())


def _render_leaks(plan: Plan, engine: cq.QueryEngine) -> Rendered:
    r = engine.leaks_summary(plan.status)
    items = r["items"]
    refs = r["tx_refs"]
    if not items:
        text = "No tengo fugas registradas con ese estado." if plan.status else "No detecté fugas en tus movimientos."
        return Rendered([TextBlock(text=text)], text, text, [], set())
    text = (f"Tienes {r['open_count']} fugas abiertas que suman {_fmt(r['open_annual_total'])} al año"
            + (f" (de {r['count']} en total)." if r["count"] != r["open_count"] else "."))
    blocks: list = [
        TextBlock(text=text, tx_refs=refs),
        MetricBlock(label="Fugas abiertas · al año", value=r["open_annual_total"], unit="MXN", tx_refs=refs),
        TableBlock(
            title="Fugas",
            columns=[TableColumn(key="comercio", label="Comercio"), TableColumn(key="tipo", label="Tipo"),
                     TableColumn(key="anual", label="Al año", format="money"), TableColumn(key="estado", label="Estado")],
            rows=[{"comercio": i["merchant"], "tipo": i["kind"], "anual": i["annual_amount"], "estado": i["status"]}
                  for i in items],
            tx_refs=refs,
        ),
    ]
    detail = "Leí las fugas del workspace (última corrida de cada comercio) con su estado actual."
    leak_ids = {i["leak_id"] for i in items if i["status"] in cq.OPEN_STATUSES}
    return Rendered(blocks, text, detail, refs, set(), leak_ids)


def _render_upcoming(plan: Plan, engine: cq.QueryEngine) -> Rendered:
    r = engine.upcoming(plan.days)
    charges = [i for i in r["items"] if Decimal(i["amount"]) > 0]
    refs = r["tx_refs"]
    text = (f"En los próximos {r['days']} días esperas {len(charges)} cargos por {_fmt(r['charges_total'])}."
            if charges else f"No espero cargos recurrentes en los próximos {r['days']} días.")
    if r["lowest_margin"]:
        text += (f" El día más apretado sería el {r['lowest_margin']['date']} "
                 f"({_fmt(r['lowest_margin']['balance'])} respecto a hoy).")
    blocks: list = [TextBlock(text=text, tx_refs=refs)]
    if charges:
        blocks.append(TableBlock(
            title="Próximos cargos",
            columns=[TableColumn(key="fecha", label="Fecha", format="date"), TableColumn(key="comercio", label="Comercio"),
                     TableColumn(key="monto", label="Monto", format="money")],
            rows=[{"fecha": i["date"], "comercio": i["merchant"], "monto": i["amount"]} for i in charges],
            tx_refs=refs,
        ))
    blocks.append(_suggest("¿Tengo fugas abiertas?"))
    detail = (f"Proyecté los cobros recurrentes desde {r['from']} ({r['days']} días); el margen parte de $0.00 porque "
              "los estados no traen saldo.")
    leak_ids = {i["leak_id"] for i in charges if i["leak_id"]}
    return Rendered(blocks, text, detail, refs, set(), leak_ids)


def _render_compare(plan: Plan, engine: cq.QueryEngine) -> Rendered:
    r = engine.compare(plan.period, plan.period_b, plan.by, plan.category, plan.merchant)
    pa, pb = cq.as_period(r["period_a"]), cq.as_period(r["period_b"])
    a, b, delta = Decimal(r["a"]), Decimal(r["b"]), Decimal(r["delta"])
    refs = r["tx_refs"]
    more = "más" if delta > 0 else "menos"
    pct = f" ({abs(r['delta_pct']):.1f} %)" if r["delta_pct"] is not None else ""
    text = (f"En {period_label(pa)} gastaste {_fmt(a)} {_subject_text(plan)} y en {period_label(pb)} {_fmt(b)}: "
            + (f"{_fmt(abs(delta))} {more}{pct}." if delta else "lo mismo."))
    subject = _subject(plan)
    title = subject[:1].upper() + subject[1:]
    blocks: list = [
        TextBlock(text=text, tx_refs=refs),
        MetricBlock(label=f"{title} · {period_short(pa)}", value=r["a"], unit="MXN", delta=r["delta"],
                    delta_label=f"contra {period_short(pb)}", tx_refs=refs),
        ChartBlock(title=f"{title}: {period_short(pa)} contra {period_short(pb)}", kind="bar", unit="MXN",
                   x=[period_short(pa), period_short(pb)], series=[ChartSeries(name=title, data=[float(a), float(b)])]),
    ]
    if r["rows"]:
        blocks.append(TableBlock(
            title="Diferencia por " + ("categoría" if plan.by == "category" else "comercio"),
            columns=[TableColumn(key="nombre", label="Nombre"), TableColumn(key="a", label=period_short(pa), format="money"),
                     TableColumn(key="b", label=period_short(pb), format="money"),
                     TableColumn(key="delta", label="Diferencia", format="money")],
            rows=[{"nombre": row["key"], "a": row["a"], "b": row["b"], "delta": row["delta"]} for row in r["rows"]],
            tx_refs=refs,
        ))
    blocks.append(_suggest("¿De dónde sale?"))
    detail = f"Sumé los cargos {_subject_text(plan)} de cada periodo y resté {period_label(pb)} a {period_label(pa)}."
    merchants = {engine.merchant[i] for i in refs} if plan.merchant else set()
    return Rendered(blocks, text, detail, refs, merchants, pin=False)


def _render_compare_entities(plan: Plan, engine: cq.QueryEngine) -> Rendered:
    results = []
    for kind, name in plan.entities:
        if kind == "category":
            results.append((name, engine.spend("spend", name, None, plan.period)))
        else:
            results.append((name, engine.spend("spend", None, name, plan.period)))
    (na, ra), (nb, rb) = results
    a, b = Decimal(ra["total"]), Decimal(rb["total"])
    refs = ra["tx_refs"] + rb["tx_refs"]
    diff = a - b
    text = (f"En {period_label(plan.period)} gastaste {_fmt(a)} en {na} y {_fmt(b)} en {nb}: "
            + (f"{_fmt(abs(diff))} más en {na if diff > 0 else nb}." if diff else "lo mismo."))
    blocks: list = [
        TextBlock(text=text, tx_refs=refs),
        ChartBlock(title=f"{na} contra {nb} · {period_short(plan.period)}", kind="bar", unit="MXN", x=[na, nb],
                   series=[ChartSeries(name="Gasto", data=[float(a), float(b)])]),
        _suggest("¿De dónde sale?"),
    ]
    detail = f"Sumé por separado los cargos de {na} y de {nb} en {period_label(plan.period)}."
    merchants = {name for kind, name in plan.entities if kind == "merchant"}
    return Rendered(blocks, text, detail, refs, merchants, pin=False)


def _render_forecast(plan: Plan, engine: cq.QueryEngine) -> Rendered:
    r = engine.forecast("expenses", plan.category)
    points = r["points"]
    refs = r["tx_refs"]
    scope = f" en {plan.category}" if plan.category else ""
    nxt = r["next"]
    if nxt is None:
        text = f"Aún no hay meses suficientes (mínimo 3) para pronosticar tu gasto{scope}."
        return Rendered([TextBlock(text=text, tx_refs=refs)], text, text, refs, set(), pin=False)
    month = Period(kind="month", ref=nxt["period"])
    text = (f"Para {period_label(month)} espero que gastes cerca de {_fmt(nxt['forecast'])}{scope}; con 80 % de "
            f"probabilidad entre {_fmt(nxt['low'])} y {_fmt(nxt['high'])}.")
    x = [p["period"] + (" (pron.)" if p["actual"] is None else "") for p in points]
    data = [_num(p["actual"] if p["actual"] is not None else p["forecast"]) for p in points]
    blocks: list = [
        TextBlock(text=text, tx_refs=refs),
        MetricBlock(label=f"Pronóstico · {period_short(month)}", value=nxt["forecast"], unit="MXN", tx_refs=refs),
        ChartBlock(title=f"Gasto{scope} real y pronosticado", kind="line", unit="MXN", x=x,
                   series=[ChartSeries(name="Gasto", data=data)]),
    ]
    return Rendered(blocks, text, r["method"], refs, set(), pin=False)


def _render_anomalies(plan: Plan, engine: cq.QueryEngine) -> Rendered:
    r = engine.anomalies(plan.period)
    per = cq.as_period(r["period"])
    items, refs = r["items"], r["tx_refs"]
    if not items:
        text = f"No encontré cargos fuera de lo normal en {period_label(per)}."
        return Rendered([TextBlock(text=text)], text, text, [], set(), pin=False)
    first = items[0]
    text = (f"Encontré {len(items)} cargo{'s' if len(items) != 1 else ''} fuera de lo normal en {period_label(per)}; "
            f"por ejemplo {first['merchant']} por {_fmt(first['amount'])} cuando lo habitual es {_fmt(first['expected'])}.")
    blocks: list = [
        TextBlock(text=text, tx_refs=refs),
        TableBlock(
            title="Cargos fuera de lo normal",
            columns=[TableColumn(key="fecha", label="Fecha", format="date"), TableColumn(key="comercio", label="Comercio"),
                     TableColumn(key="monto", label="Monto", format="money"),
                     TableColumn(key="esperado", label="Habitual", format="money")],
            rows=[{"fecha": i["date"], "comercio": i["merchant"], "monto": i["amount"], "esperado": i["expected"]}
                  for i in items],
            tx_refs=refs,
        ),
    ]
    detail = "Comparé cada cargo contra la mediana de su comercio y categoría (z robusto con MAD, umbral 3.5)."
    return Rendered(blocks, text, detail, refs, set(), pin=False)


def _tx_table(rows: list[dict], title: str) -> TableBlock:
    return TableBlock(
        title=title,
        columns=[TableColumn(key="fecha", label="Fecha", format="date"), TableColumn(key="comercio", label="Comercio"),
                 TableColumn(key="descripcion", label="Descripción (tachada)"),
                 TableColumn(key="monto", label="Monto", format="money")],
        rows=[{"fecha": r["date"], "comercio": r["merchant"], "descripcion": r["description"], "monto": r["amount"]}
              for r in rows],
        tx_refs=[r["id"] for r in rows],
    )


def _render_transactions(plan: Plan, engine: cq.QueryEngine) -> Rendered:
    filters = {"period": plan.period, "category": plan.category, "merchant": plan.merchant}
    r = engine.transactions(filters, 10)
    refs = r["tx_refs"]
    text = (f"Estos son los {len(r['items'])} movimientos más recientes de {r['total_count']} "
            f"{_subject_text(plan) if plan.category or plan.merchant else ''} en {period_label(plan.period)}."
            .replace("  ", " ")) if r["items"] else f"No encontré movimientos en {period_label(plan.period)}."
    blocks: list = [TextBlock(text=text, tx_refs=refs)]
    if r["items"]:
        blocks.append(_tx_table(r["items"], "Movimientos"))
    detail = "Filtré tus movimientos y mostré hasta 10, con la descripción ya tachada."
    return Rendered(blocks, text, detail, refs, {engine.merchant[i] for i in refs} if plan.merchant else set(),
                    pin=False)


_RENDERERS: dict[str, Callable[[Plan, cq.QueryEngine], Rendered]] = {
    "spend_total": _render_spend_total,
    "spend_by_category": _render_by_category,
    "spend_trend": _render_trend,
    "top_merchants": _render_top_merchants,
    "subscriptions": _render_subscriptions,
    "income_total": _render_income,
    "balance": _render_balance,
    "leaks_summary": _render_leaks,
    "upcoming_charges": _render_upcoming,
    "compare": _render_compare,
    "compare_entities": _render_compare_entities,
    "forecast": _render_forecast,
    "anomalies": _render_anomalies,
    "transactions": _render_transactions,
}


def _render_source(plan: Plan, previous: Plan | None, engine: cq.QueryEngine) -> Rendered:
    if previous is None or previous.intent not in _RENDERERS:
        text = "Primero hazme una pregunta con cifras y te muestro de qué movimientos sale."
        return Rendered([TextBlock(text=text)], text, text, [], set(), pin=False)
    base = _RENDERERS[previous.intent](previous, engine)
    r = engine.transactions({"ids": base.tx_refs}, cq.MAX_TRANSACTIONS)
    text = (f"La cifra anterior sale de {len(base.tx_refs)} movimientos; te muestro los "
            f"{len(r['items'])} más recientes, con la descripción tachada.")
    blocks: list = [TextBlock(text=text, tx_refs=base.tx_refs), _tx_table(r["items"], "De dónde sale")]
    detail = f"Repetí la consulta anterior ({INTENT_LABELS.get(previous.intent, previous.intent)}) y listé sus movimientos."
    return Rendered(blocks, text, detail, base.tx_refs, set(), pin=False)


def _render_unknown() -> Rendered:
    text = ("No entendí la pregunta. Puedo decirte cuánto gastaste en una categoría o comercio, comparar periodos, "
            "mostrarte tus suscripciones, próximos cargos, fugas o ingresos.")
    blocks: list = [TextBlock(text=text), *[_suggest(q) for q in SUGGESTED]]
    return Rendered(blocks, text, "Ninguna regla reconoció la intención de la pregunta.", [], set(), pin=False)


def _render_no_data() -> Rendered:
    text = ("Todavía no tengo movimientos. Sube un estado de cuenta o prueba con los datos de ejemplo y vuelve a "
            "preguntarme.")
    blocks: list = [TextBlock(text=text), SuggestionBlock(text="Subir un estado de cuenta", action="open",
                                                          value="#/dinero/fuentes")]
    return Rendered(blocks, text, "No hay corridas terminadas en el workspace.", [], set(), pin=False)


def render(plan: Plan, engine: cq.QueryEngine, previous: Plan | None = None) -> Rendered:
    """Blocks, explanation and refs for ``plan`` (adds leak blocks for open leaks it reveals)."""
    if not engine.has_data:
        return _render_no_data()
    if plan.intent == "source":
        out = _render_source(plan, previous, engine)
    elif plan.intent in _RENDERERS:
        out = _RENDERERS[plan.intent](plan, engine)
    else:
        out = _render_unknown()
    leak_blocks = _leak_blocks(engine, out)
    if leak_blocks:
        # leak cards go right after the data blocks, before the suggestions
        tail = [b for b in out.blocks if isinstance(b, SuggestionBlock)]
        head = [b for b in out.blocks if not isinstance(b, SuggestionBlock)]
        out.blocks = head + leak_blocks + tail
    return out


def _leak_blocks(engine: cq.QueryEngine, out: Rendered) -> list[LeakBlock]:
    names = {_fold(m) for m in out.merchants}
    blocks = []
    for leak, status in sorted(engine.leaks(), key=lambda ls: (-ls[0].annual_amount, ls[0].id)):
        if status not in cq.OPEN_STATUSES:
            continue
        if leak.id in out.leak_ids or _fold(leak.merchant) in names:
            blocks.append(LeakBlock(leak_id=leak.id, kind=leak.kind, merchant=cq.safe_label(leak.merchant),
                                    annual_amount=leak.annual_amount, status=status, summary=cq.safe_summary(leak)))
        if len(blocks) >= MAX_LEAK_BLOCKS:
            break
    return blocks


def pinnable(plan: Plan, out: Rendered, engine: cq.QueryEngine) -> WidgetQuery | None:
    """``WidgetQuery`` for structured answers; ``None`` otherwise."""
    intent = _PIN_INTENTS.get(plan.intent)
    if intent is None or not out.pin or not engine.has_data:
        return None
    metric = {
        "income_total": "income", "balance": "balance", "leaks_summary": "leaks_annual",
    }.get(plan.intent, "tx_count" if plan.metric == "tx_count" else "spend")
    period = plan.period or engine.default_period()
    category = plan.category if plan.category in CATEGORIES else None
    return WidgetQuery(intent=intent, slots=WidgetSlots(metric=metric, category=category, merchant=plan.merchant,
                                                        period=period))


# --- live mode ------------------------------------------------------------------------


def plan_from_tool(name: str, args: dict, default: Period) -> Plan | None:
    """The ``Plan`` equivalent to one tool call of Claude (to rebuild the blocks locally)."""
    try:
        args = dict(args or {})
        if name == "spend":
            metric = args.get("metric") or "spend"
            intent = {"income": "income_total", "balance": "balance"}.get(metric, "spend_total")
            return Plan(intent=intent, metric=metric if metric in ("spend", "tx_count") else "spend",
                        category=args.get("category"), merchant=args.get("merchant"),
                        period=cq.as_period(args.get("period")) or default)
        if name == "compare":
            pa = cq.as_period(args.get("period_a")) or default
            return Plan(intent="compare", period=pa, period_b=cq.as_period(args.get("period_b")) or ws.previous_period(pa),
                        by=args.get("by") or "total", category=args.get("category"), merchant=args.get("merchant"))
        if name == "top_merchants":
            return Plan(intent="top_merchants", period=cq.as_period(args.get("period")) or default,
                        n=int(args.get("n") or 5), category=args.get("category"))
        if name == "income":
            return Plan(intent="income_total", period=cq.as_period(args.get("period")) or default)
        if name == "leaks_summary":
            return Plan(intent="leaks_summary", status=args.get("status"), period=default)
        if name == "upcoming":
            return Plan(intent="upcoming_charges", days=int(args.get("days") or 30), period=default)
        if name == "forecast":
            return Plan(intent="forecast", category=args.get("category"), period=default)
        if name == "anomalies":
            return Plan(intent="anomalies", period=cq.as_period(args.get("period")) or default)
        if name == "transactions":
            f = args.get("filters") or {}
            return Plan(intent="transactions", period=cq.as_period(f.get("period")) or default,
                        category=f.get("category"), merchant=f.get("merchant"))
    except (ValueError, TypeError):
        return None
    return None


def _run_live(question: str, previous: Plan | None, engine: cq.QueryEngine, turn_id: str) -> tuple[str, list[tuple]]:
    default = engine.default_period()
    system = SYSTEM_PROMPT.format(
        today=engine.today.isoformat() if engine.today else "sin datos",
        period=cq.period_key(default),
        context=json.dumps(previous.context() if previous else None, ensure_ascii=False),
    )
    calls: list[tuple] = []

    def on_step(step: dict) -> None:
        if step.get("type") == "tool_call":
            calls.append((step.get("name"), step.get("input") or {}))

    result = llm.run_tool_loop(
        question,
        engine.tool_functions(),
        MAX_LIVE_STEPS,
        on_step=on_step,
        tool_specs=cq.TOOL_SPECS,
        system=system,
        already_redacted=True,  # redacted question + aggregated/redacted tool outputs only
        run_id=turn_id,
        agent=AGENT_ID,
        max_tokens=1024,
    )
    text = (result.text or "").strip()
    if not text or text == llm.DRY_TEXT:
        raise llm.LLMError("respuesta vacía")
    return text, calls


# --- registry events -------------------------------------------------------------------


def _emit(type: str, message: str, run_id: str, data: dict | None = None) -> None:
    """Activity entry for ``consultor`` (AgentEvent.agent does not list it: no validation)."""
    try:
        event = AgentEvent.model_construct(
            run_id=run_id, ts=datetime.now(UTC), agent=AGENT_ID, type=type, message=message, data=data or {},
        )
        agents_registry.record_event(event)
    except Exception:  # the activity log never breaks an answer
        logger.warning("consultor: no se pudo registrar el evento %s", type)


# --- persistence ------------------------------------------------------------------------


def _now() -> datetime:
    return datetime.now(UTC)


def conversation_exists(conversation_id: str) -> bool:
    from bond.product.tables import ConversationRow

    with storage._transaction() as session:
        return session.get(ConversationRow, conversation_id) is not None


def _last_turn(conversation_id: str) -> tuple[int, dict | None]:
    from bond.product.tables import ConversationTurnRow

    with storage._transaction() as session:
        row = session.scalars(
            select(ConversationTurnRow)
            .where(ConversationTurnRow.conversation_id == conversation_id)
            .order_by(ConversationTurnRow.position.desc())
        ).first()
        if row is None:
            return 0, None
        return row.position, dict(row.context or {})


def _save_turn(conversation_id: str, position: int, turn_id: str, question: str, answer: Answer,
               context: dict | None, title: str) -> None:
    from bond.product.tables import ConversationRow, ConversationTurnRow

    now = _now()
    with storage._transaction() as session:
        conv = session.get(ConversationRow, conversation_id)
        if conv is None:
            conv = ConversationRow(id=conversation_id, title=title, created_at=now, updated_at=now)
            session.add(conv)
        conv.updated_at = now
        session.add(ConversationTurnRow(
            id=turn_id, conversation_id=conversation_id, position=position, question=question,
            answer_json=answer.model_dump_json(), context=context or {}, created_at=now,
        ))


def _aware(value: datetime) -> datetime:
    return value if value.tzinfo is not None else value.replace(tzinfo=UTC)


def list_conversations() -> list[dict]:
    """``ConversationSummary`` dicts, most recently updated first."""
    from bond.product.tables import ConversationRow, ConversationTurnRow

    with storage._transaction() as session:
        convs = list(session.scalars(select(ConversationRow)))
        counts = dict(session.execute(
            select(ConversationTurnRow.conversation_id, func.count()).group_by(ConversationTurnRow.conversation_id)
        ).all())
        last: dict[str, str] = {}
        for row in session.scalars(select(ConversationTurnRow).order_by(ConversationTurnRow.position)):
            last[row.conversation_id] = row.question
        items = [
            {"id": c.id, "title": c.title, "updated_at": _aware(c.updated_at), "turns_count": counts.get(c.id, 0),
             "last_question": last.get(c.id, "")}
            for c in convs
        ]
    items.sort(key=lambda i: (i["updated_at"], i["id"]), reverse=True)
    return items


def get_conversation(conversation_id: str) -> dict | None:
    """``Conversation`` dict with every turn, or ``None``."""
    from bond.product.tables import ConversationRow, ConversationTurnRow

    with storage._transaction() as session:
        conv = session.get(ConversationRow, conversation_id)
        if conv is None:
            return None
        turns = [
            {"turn_id": t.id, "question": t.question, "answer": Answer.model_validate_json(t.answer_json),
             "created_at": _aware(t.created_at)}
            for t in session.scalars(
                select(ConversationTurnRow)
                .where(ConversationTurnRow.conversation_id == conversation_id)
                .order_by(ConversationTurnRow.position)
            )
        ]
        return {"id": conv.id, "title": conv.title, "created_at": _aware(conv.created_at),
                "updated_at": _aware(conv.updated_at), "turns": turns}


# --- ask --------------------------------------------------------------------------------


def _dedupe(ids) -> list[str]:
    seen: dict[str, None] = {}
    for i in ids:
        seen.setdefault(i, None)
    return list(seen)


def ask(
    question: str,
    conversation_id: str | None = None,
    *,
    period: Period | None = None,
    on_step: Callable[[AskStep], None] | None = None,
) -> Answer:
    """Answer ``question`` (see the module docstring). Raises ``ConversationNotFound`` / ``ConsultorPaused``."""
    t0 = time.perf_counter()
    if conversation_id is not None and not conversation_exists(conversation_id):
        raise ConversationNotFound(conversation_id)
    if agents_registry.check_gate(AGENT_ID) == "paused":
        _emit("paused", "consultor está en pausa y se omitió", conversation_id or "consultor")
        raise ConsultorPaused(AGENT_ID)

    settings = get_settings()
    mode = settings.llm_mode
    notes: list[str] = []
    if agents_registry.check_gate(AGENT_ID) == "budget_exhausted":
        mode = "dry"
        notes.append("El Consultor agotó su presupuesto de tokens; respondo con reglas locales.")
    if mode == "live" and outbound.is_airplane():
        mode = "dry"
        notes.append("Modo avión: respondo con reglas locales, nada sale a internet.")

    conv_id = conversation_id or f"cv-{uuid.uuid4().hex[:10]}"
    position, previous_ctx = _last_turn(conv_id) if conversation_id else (0, None)
    turn_id = f"{conv_id}-t{position + 1}"
    _emit("started", "consultor empezó", turn_id, {"mode": mode})

    def step(tool: str, summary: str) -> None:
        if on_step is not None:
            on_step(AskStep(tool=tool, summary=summary))

    safe_q = redact_question(question, use_llm=(mode == "live"))
    engine = cq.QueryEngine()
    engine_trace_start = 0
    previous = Plan.from_context(previous_ctx)
    trace: list[dict] = []

    if engine.has_data:
        default = period or engine.default_period()
        plan = parse(safe_q, engine.today, previous_ctx, default)
    else:
        plan = Plan(intent="unknown")
    parse_summary = describe(plan) if engine.has_data else "Sin movimientos todavía"
    trace.append({"tool": "consultor.parse", "input": {"question": safe_q}, "output_summary": f"intent={plan.intent}",
                  "ms": int((time.perf_counter() - t0) * 1000)})
    step("consultor.parse", parse_summary)
    for note in notes:
        step("consultor.mode", note)

    def on_call(entry: dict) -> None:
        step(f"consultor.{entry['tool']}", entry["output_summary"][:1].upper() + entry["output_summary"][1:])

    live_text: str | None = None
    method = ("Interpreté la pregunta con reglas (intención + categoría o comercio + periodo) y calculé con "
              "herramientas locales sobre tus movimientos.")
    engine.on_call = on_call
    if mode == "live" and engine.has_data:
        try:
            live_text, calls = _run_live(safe_q, previous, engine, turn_id)
            live_plan = None
            for name, args in reversed(calls):
                live_plan = plan_from_tool(name, args, engine.default_period())
                if live_plan is not None:
                    break
            plan = live_plan or Plan(intent="unknown", period=engine.default_period())
            method = ("Claude eligió las herramientas locales y redactó el texto; las cifras, tablas y gráficas salen "
                      "de esas herramientas, no del modelo. Solo vio tu pregunta tachada y resultados agregados.")
            engine.on_call = None  # the local re-render below must not repeat the steps
            engine_trace_start = len(engine.calls)
        except Exception as exc:  # any live failure falls back to the dry parser
            logger.warning("consultor: modo live falló (%s); respondo en dry", type(exc).__name__)
            _emit("error", f"consultor live falló ({type(exc).__name__}); uso reglas locales", turn_id)
            step("consultor.fallback", "No pude usar el modelo en la nube; respondo con reglas locales.")
            notes.append("El modelo en la nube no respondió; usé reglas locales.")
            live_text = None
            mode = "dry"

    out = render(plan, engine, previous)
    engine.on_call = None
    if live_text is not None:
        # Claude's calls stay in the trace; the local re-render calls do not
        calls_used = engine.calls[:engine_trace_start]
        out.blocks = [TextBlock(text=live_text, tx_refs=out.tx_refs if plan.intent != "unknown" else [])] + [
            b for b in out.blocks if not isinstance(b, TextBlock)
        ]
        if plan.intent == "unknown":
            out.blocks = [b for b in out.blocks if not isinstance(b, SuggestionBlock)]
        out.short = live_text[:280]
    else:
        calls_used = engine.calls
    for call in calls_used:
        trace.append({**call, "tool": f"consultor.{call['tool']}",
                      "input": {k: v for k, v in call["input"].items() if v is not None}})

    explain = Explain(
        short=out.short,
        detail=" ".join([out.detail, *notes]).strip(),
        method=method,
        trace=[TraceStep(step=i + 1, **entry) for i, entry in enumerate(trace)],
    )
    tx_refs = _dedupe([*out.tx_refs, *[r for b in out.blocks for r in getattr(b, "tx_refs", [])]])
    answer = Answer(
        conversation_id=conv_id,
        turn_id=turn_id,
        blocks=out.blocks,
        explain=explain,
        pinnable=pinnable(plan, out, engine),
        tx_refs=tx_refs,
    )
    # chained context: the plan of this turn; "source" and "unknown" keep the previous one
    context = previous_ctx if plan.intent in ("source", "unknown") else plan.context()
    _save_turn(conv_id, position + 1, turn_id, safe_q, answer, context, safe_q[:TITLE_CHARS])
    _emit("decision", f"Respondió: {INTENT_LABELS.get(plan.intent, plan.intent)}", turn_id,
          {"intent": plan.intent, "tx_refs": len(tx_refs)})
    _emit("finished", "consultor terminó", turn_id)
    return answer
