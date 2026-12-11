"""Pydantic schemas of the frozen v2 API contract (docs/contratos-v2.md).

Every request and response body of `/v2/*` is declared here, and
`web/src/api/v2/types.ts` mirrors it field by field. The contract is frozen:
changes only through a new task.

Conventions (same as v1):
- `Money` travels as a string with exactly 2 decimals (`"1099.00"`); positive =
  charge (money out), negative = credit/income. In Python it is a `Decimal`.
- Dates are ISO `YYYY-MM-DD`; datetimes ISO 8601 with timezone.
- Lists are wrapped in an object (`{"items": [...]}`) so they can grow.
- Errors use the v1 format `{"error": {"code", "message"}}` (bond.api.errors).
"""
from __future__ import annotations

import re
from datetime import date, datetime
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from typing import Annotated, Any, Literal, Union

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field, PlainSerializer, model_validator

from bond.core.models import Leak, LeakKind, LeakStatus

# --- primitives ----------------------------------------------------------------

_CENT = Decimal("0.01")
_MONEY_RE = re.compile(r"^-?\d+\.\d{2}$")


def _money_in(value: Any) -> Decimal:
    if isinstance(value, bool) or isinstance(value, float):
        raise ValueError("money must be a 2-decimal string, an int or a Decimal")
    if isinstance(value, str):
        if not _MONEY_RE.match(value):
            raise ValueError("money strings need exactly 2 decimals, e.g. '1099.00'")
        value = Decimal(value)
    if isinstance(value, int):
        value = Decimal(value)
    if not isinstance(value, Decimal):
        raise ValueError("money must be a 2-decimal string, an int or a Decimal")
    try:
        cents = value.quantize(_CENT, rounding=ROUND_HALF_UP)
    except InvalidOperation as exc:
        raise ValueError("amount is out of range") from exc
    return cents.copy_abs() if cents.is_zero() else cents


Money = Annotated[
    Decimal,
    BeforeValidator(_money_in),
    PlainSerializer(lambda d: f"{d:.2f}", return_type=str),
]
"""Decimal amount that travels as a 2-decimal string."""

Confidence = Annotated[float, Field(ge=0, le=1)]

Category = Literal[
    "Comida",
    "Súper",
    "Transporte",
    "Servicios",
    "Suscripciones",
    "Entretenimiento",
    "Salud",
    "Compras",
    "Educación",
    "Comisiones",
    "Transferencias",
    "Ingresos",
    "Otros",
]
"""Fixed taxonomy (spec-v2 §4)."""

CATEGORIES: tuple[str, ...] = Category.__args__  # type: ignore[attr-defined]

AgentId = str
"""Built-in ids: coordinator, auditor, negotiator, builder, consultor. Custom: `ag-…`."""

BUILTIN_AGENTS: tuple[str, ...] = ("coordinator", "auditor", "negotiator", "builder", "consultor")


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid", populate_by_name=True)


class ErrorDetail(_Model):
    code: str
    message: str


class ErrorBody(_Model):
    """v1 error format, reused by v2."""

    error: ErrorDetail


# --- period and explanation ---------------------------------------------------------

PeriodKind = Literal["month", "quarter", "year"]

_PERIOD_REF = {
    "month": re.compile(r"^\d{4}-(0[1-9]|1[0-2])$"),
    "quarter": re.compile(r"^\d{4}-Q[1-4]$"),
    "year": re.compile(r"^\d{4}$"),
}


class Period(_Model):
    """`{kind: "month", ref: "2026-11"}`, `{kind: "quarter", ref: "2026-Q4"}`, `{kind: "year", ref: "2026"}`."""

    kind: PeriodKind
    ref: str

    @model_validator(mode="after")
    def _check_ref(self) -> "Period":
        if not _PERIOD_REF[self.kind].match(self.ref):
            raise ValueError(f"ref {self.ref!r} does not match period kind {self.kind!r}")
        return self


class TraceStep(_Model):
    step: int = Field(ge=1)
    tool: str
    input: dict[str, Any] = Field(default_factory=dict)
    output_summary: str
    ms: int = Field(ge=0)


class Explain(_Model):
    """Three levels: one plain line, the detail, and the technical trace."""

    short: str
    detail: str
    method: str
    trace: list[TraceStep] = Field(default_factory=list)


# --- overview ---------------------------------------------------------------------


class NextAvoidable(_Model):
    merchant: str
    amount: Money
    date: date
    leak_id: str


class Overview(_Model):
    period: Period
    detected_annual: Money
    detected_monthly: Money
    confirmed_annual: Money
    achieved_annual: Money
    leaks_open: int = Field(ge=0)
    actions_pending: int = Field(ge=0)
    next_avoidable: NextAvoidable | None


# --- leaks -----------------------------------------------------------------------


class TimelinePoint(_Model):
    date: date
    amount: Money
    tx_id: str


class LeakV2(Leak):
    """Leak v1 plus workspace state and explanation."""

    model_config = ConfigDict(extra="forbid")

    status: LeakStatus
    status_changed_at: datetime
    calibrated_confidence: Confidence
    explain: Explain
    timeline: list[TimelinePoint]
    ease: int = Field(ge=1, le=3, description="1 = easiest to fix, 3 = hardest")


class LeakList(_Model):
    items: list[LeakV2]
    counts: dict[LeakStatus, int] = Field(default_factory=dict)


class LeakPatch(_Model):
    status: LeakStatus
    note: str | None = None


# --- answer blocks --------------------------------------------------------------

MetricUnit = Literal["MXN", "count", "pct"]


class TextBlock(_Model):
    type: Literal["text"] = "text"
    text: str
    tx_refs: list[str] = Field(default_factory=list)


class MetricBlock(_Model):
    type: Literal["metric"] = "metric"
    label: str
    value: str
    unit: MetricUnit
    delta: str | None = None
    delta_label: str | None = None
    tx_refs: list[str] = Field(default_factory=list)


class ChartSeries(_Model):
    name: str
    data: list[float]


class ChartBlock(_Model):
    type: Literal["chart"] = "chart"
    title: str
    kind: Literal["bar", "line", "donut"]
    series: list[ChartSeries]
    x: list[str]
    unit: MetricUnit

    @model_validator(mode="after")
    def _same_length(self) -> "ChartBlock":
        for serie in self.series:
            if len(serie.data) != len(self.x):
                raise ValueError("every series needs one value per x label")
        return self


class TableColumn(_Model):
    key: str
    label: str
    format: Literal["text", "money", "date", "count", "pct"] = "text"


class TableBlock(_Model):
    type: Literal["table"] = "table"
    title: str | None = None
    columns: list[TableColumn]
    rows: list[dict[str, str | int | float | None]]
    tx_refs: list[str] = Field(default_factory=list)


class LeakBlock(_Model):
    type: Literal["leak"] = "leak"
    leak_id: str
    kind: LeakKind
    merchant: str
    annual_amount: Money
    status: LeakStatus
    summary: str


class SuggestionBlock(_Model):
    type: Literal["suggestion"] = "suggestion"
    text: str
    action: Literal["ask", "open", "create_agent", "pin"]
    # ask: the follow-up question; open: a hash route (#/fugas/LK-001); others: ignored
    value: str | None = None


AnswerBlock = Annotated[
    Union[TextBlock, MetricBlock, ChartBlock, TableBlock, LeakBlock, SuggestionBlock],
    Field(discriminator="type"),
]


# --- widgets ------------------------------------------------------------------------

WidgetIntent = Literal[
    "spend_total",
    "spend_by_category",
    "spend_trend",
    "top_merchants",
    "income_total",
    "balance",
    "leaks_summary",
    "upcoming_charges",
]
WidgetMetric = Literal["spend", "income", "balance", "leaks_annual", "tx_count"]


class WidgetSlots(_Model):
    metric: WidgetMetric
    category: Category | None = None
    merchant: str | None = None
    period: Period


class WidgetQuery(_Model):
    intent: WidgetIntent
    slots: WidgetSlots


class Widget(_Model):
    id: str
    title: str
    query: WidgetQuery
    created_at: datetime


class WidgetCreate(_Model):
    title: str = Field(min_length=1, max_length=80)
    query: WidgetQuery


class WidgetList(_Model):
    items: list[Widget]


class WidgetData(_Model):
    widget_id: str
    computed_at: datetime
    blocks: list[AnswerBlock]
    explain: Explain


# --- consultor (ask + conversations) ------------------------------------------------


class AskRequest(_Model):
    question: str = Field(min_length=1, max_length=500)
    conversation_id: str | None = None
    period: Period | None = None


class Answer(_Model):
    conversation_id: str
    turn_id: str
    blocks: list[AnswerBlock]
    explain: Explain
    pinnable: WidgetQuery | None
    tx_refs: list[str] = Field(default_factory=list)


class AskStep(_Model):
    """Payload of the SSE `step` event."""

    agent: Literal["consultor"] = "consultor"
    tool: str
    summary: str


class ConversationTurn(_Model):
    turn_id: str
    question: str
    answer: Answer
    created_at: datetime


class Conversation(_Model):
    id: str
    title: str
    created_at: datetime
    updated_at: datetime
    turns: list[ConversationTurn]


class ConversationSummary(_Model):
    id: str
    title: str
    updated_at: datetime
    turns_count: int = Field(ge=0)
    last_question: str


class ConversationList(_Model):
    items: list[ConversationSummary]


# --- proposals ----------------------------------------------------------------------

ProposalKind = Literal["upcoming_charge", "anomaly", "new_leak", "create_agent", "budget"]


class Proposal(_Model):
    id: str
    kind: ProposalKind
    title: str
    body: str
    cta: str
    payload: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime


class ProposalList(_Model):
    items: list[Proposal]


class ProposalResult(_Model):
    proposal_id: str
    status: Literal["accepted", "dismissed"]
    # accept: what happened (e.g. {"route": "#/fugas/LK-001"} or {"agent_id": "ag-…"})
    result: dict[str, Any] = Field(default_factory=dict)


# --- agents ------------------------------------------------------------------------

AgentPermission = Literal["read", "propose"]
TriggerKind = Literal["on_upload", "weekly", "on_leak"]
ConditionMetric = Literal[
    "category_spend", "merchant_spend", "new_leak_kind", "anomaly", "subscription_price"
]


class AgentCondition(_Model):
    metric: ConditionMetric
    # category name, merchant or leak kind, depending on metric
    target: str | None = None
    op: Literal["gt", "gte", "lt"]
    threshold: Money | None = None
    window: Literal["month", "quarter"]


class CustomAgentSpec(_Model):
    name: str = Field(min_length=1, max_length=60)
    goal: str = Field(min_length=1, max_length=280)
    trigger: TriggerKind
    condition: AgentCondition
    effect: Literal["notify", "propose"]
    permissions: list[AgentPermission] = Field(min_length=1)


class AgentMetrics(_Model):
    decisions: int = Field(ge=0)
    leaks_found: int = Field(ge=0)
    money_detected: Money


class AgentDecision(_Model):
    ts: datetime
    summary: str
    ref: str | None = None


class AgentInfo(_Model):
    id: AgentId
    name: str
    role: str
    builtin: bool
    status: Literal["idle", "working", "paused"]
    tools: list[str]
    permissions: list[str]
    budget_tokens: int = Field(ge=0)
    used_tokens: int = Field(ge=0)
    metrics: AgentMetrics
    last_decisions: list[AgentDecision] = Field(max_length=3)
    # only for custom agents
    spec: CustomAgentSpec | None = None


class AgentList(_Model):
    items: list[AgentInfo]


class AgentPatch(_Model):
    paused: bool | None = None
    budget_tokens: int | None = Field(default=None, ge=0)


class AgentDraftRequest(_Model):
    text: str = Field(min_length=1, max_length=500)


class AgentDraft(_Model):
    spec: CustomAgentSpec
    yaml: str
    explain: Explain
    warnings: list[str] = Field(default_factory=list)


class BacktestHit(_Model):
    period: str = Field(pattern=r"^\d{4}-(0[1-9]|1[0-2])$")
    value: Money
    would_fire: bool


class BacktestResult(_Model):
    hits: list[BacktestHit]
    fired_count: int = Field(ge=0)


class BacktestRequest(_Model):
    """Optional body: test an unsaved spec against the history instead of the stored one."""

    spec: CustomAgentSpec | None = None


class ActivityEntry(_Model):
    ts: datetime
    agent: AgentId
    type: Literal["started", "tool_call", "tool_result", "decision", "finished", "error", "budget"]
    message: str
    run_id: str | None = None


class ActivityList(_Model):
    items: list[ActivityEntry]


# --- apps ----------------------------------------------------------------------------

AppFamily = Literal["cotizador", "inventario", "agenda", "gastos_compartidos", "suscripciones", "presupuesto"]


class AppCard(_Model):
    id: str
    name: str
    description: str
    family: AppFamily
    version: int = Field(ge=1)
    url: str | None
    source_leak_id: str | None
    saas_replaced: str | None
    saas_annual: Money | None
    created_at: datetime
    updated_at: datetime


class AppList(_Model):
    items: list[AppCard]


class AppTemplate(_Model):
    family: AppFamily
    name: str
    description: str
    fields_preview: list[str]
    saas_examples: list[str]
    uses_categories: bool = False


class AppTemplateList(_Model):
    items: list[AppTemplate]


class FromTemplateRequest(_Model):
    family: AppFamily
    name: str | None = Field(default=None, max_length=60)


class AppVersion(_Model):
    version: int = Field(ge=1)
    created_at: datetime
    summary: str
    author: Literal["builder", "user"]


class AppVersionList(_Model):
    items: list[AppVersion]


class SpecDiffText(_Model):
    """`from` is a Python keyword: the field is `from_` with alias `from`.

    FastAPI serializes by alias, so the JSON key is always `"from"`; when dumping by
    hand use `model_dump(by_alias=True)`.
    """

    from_: int = Field(alias="from", ge=1)
    to: int = Field(ge=1)
    unified: str


class Compare(_Model):
    saas: str
    saas_annual: Money
    app_annual: Money
    covers: list[str]
    missing: list[str]


# --- money -------------------------------------------------------------------------


class CategoryAmount(_Model):
    category: Category
    amount: Money
    share: float = Field(ge=0, le=1)
    tx_count: int = Field(ge=0)
    delta_pct: float | None = None


class MerchantAmount(_Model):
    merchant: str
    amount: Money
    tx_count: int = Field(ge=0)
    variants: list[str] = Field(default_factory=list)


class MoneySummary(_Model):
    period: Period
    income: Money
    expenses: Money
    balance: Money
    savings_rate: float
    by_category: list[CategoryAmount]
    top_merchants: list[MerchantAmount]
    explain: Explain


class TrendPoint(_Model):
    period: str
    income: Money
    expenses: Money
    balance: Money


class MoneyTrend(_Model):
    period: Period
    points: list[TrendPoint]
    explain: Explain


class UpcomingCharge(_Model):
    date: date
    merchant: str
    amount: Money
    category: Category
    leak_id: str | None = None
    confidence: Confidence


class BalancePoint(_Model):
    date: date
    balance: Money


class MoneyUpcoming(_Model):
    items: list[UpcomingCharge]
    projected_balance: list[BalancePoint]
    explain: Explain


class ForecastPoint(_Model):
    period: str
    actual: Money | None
    forecast: Money | None
    low: Money | None
    high: Money | None


class MoneyForecast(_Model):
    metric: Literal["expenses", "income", "balance"]
    category: Category | None = None
    points: list[ForecastPoint]
    explain: Explain


class Anomaly(_Model):
    id: str
    date: date
    merchant: str
    category: Category
    amount: Money
    expected: Money
    z: float
    tx_id: str
    explain: Explain


class AnomalyList(_Model):
    items: list[Anomaly]


class Habit(_Model):
    category: Category
    changed_at: str = Field(pattern=r"^\d{4}-(0[1-9]|1[0-2])$")
    before_monthly: Money
    after_monthly: Money
    direction: Literal["up", "down"]
    explain: Explain


class HabitList(_Model):
    items: list[Habit]


class Source(_Model):
    run_id: str
    filename: str
    bank: str | None
    period_start: date
    period_end: date
    transactions: int = Field(ge=0)
    loaded_at: datetime
    origin: Literal["upload", "watch_dir", "demo"]
    status: Literal["queued", "running", "done", "failed"]


class SourceList(_Model):
    items: list[Source]
    watch_dir: str
    watching: bool


# --- categories ------------------------------------------------------------------


class CategoryInfo(_Model):
    name: Category
    tx_count: int = Field(ge=0)
    amount: Money


class CategoryList(_Model):
    items: list[CategoryInfo]


class CategoryPatch(_Model):
    category: Category


class CategoryPatchResult(_Model):
    tx_id: str
    category: Category
    previous_category: Category | None
    learned: bool
    similar_updated: int = Field(ge=0)


# --- privacy and MCP ----------------------------------------------------------------


class OutboundEntry(_Model):
    ts: datetime
    agent: AgentId
    destination: Literal["claude", "mcp_client"]
    chars: int = Field(ge=0)
    redacted: Literal[True] = True
    preview: str = Field(max_length=200)


class OutboundList(_Model):
    items: list[OutboundEntry]


class RedactionCounts(_Model):
    names: int = 0
    clabes: int = 0
    cards: int = 0
    emails: int = 0
    phones: int = 0
    rfcs: int = 0


class PrivacySample(_Model):
    before: str
    after: str


class PrivacySummary(_Model):
    mode: Literal["dry", "live"]
    airplane: bool
    local_model: str | None
    local_model_available: bool
    redacted: RedactionCounts
    redacted_total: int = Field(ge=0)
    outbound_count: int = Field(ge=0)
    outbound_chars: int = Field(ge=0)
    last_outbound_at: datetime | None
    stored_runs: int = Field(ge=0)
    stored_transactions: int = Field(ge=0)
    # before/after examples, already safe to show (masked placeholders on both sides)
    sample: list[PrivacySample] = Field(default_factory=list, max_length=3)


class AirplaneRequest(_Model):
    enabled: bool


class AirplaneState(_Model):
    airplane: bool
    mode: Literal["dry", "live"]


class DataDeleted(_Model):
    deleted: dict[str, int]


class McpStatus(_Model):
    available: bool
    running: bool
    read_only: Literal[True] = True
    transport: Literal["stdio"] = "stdio"
    command: str
    tools: list[str]
    clients_seen: int = Field(ge=0)
    last_call_at: datetime | None
    config_snippet: str


# --- demo ---------------------------------------------------------------------------


class DemoResetResult(_Model):
    status: Literal["ok"] = "ok"
    seeded: dict[str, int]
