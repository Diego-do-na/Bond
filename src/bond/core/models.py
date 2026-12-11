"""Frozen data contracts shared by every Bond module (SPEC section 4).

Do not change these models without a new task. Amounts are Decimal with two
decimals; a positive amount is a charge (money going out).
"""
import hashlib
from datetime import date, datetime
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from enum import Enum
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel
from pydantic import Field as PydanticField

_CENT = Decimal("0.01")


def _to_cents(value: Decimal) -> Decimal:
    try:
        cents = value.quantize(_CENT, rounding=ROUND_HALF_UP)
    except InvalidOperation as exc:
        raise ValueError("amount is out of range") from exc
    # avoid "-0.00", which would also change the transaction id
    return cents.copy_abs() if cents.is_zero() else cents


Money = Annotated[Decimal, AfterValidator(_to_cents)]


class Transaction(BaseModel):
    id: str
    date: date
    amount: Money
    currency: str = "MXN"
    description: str
    merchant: str | None
    category: str | None
    source: str
    raw_hash: str

    @staticmethod
    def make_id(date: date, amount: Decimal, description_norm: str, source: str) -> str:
        """Deterministic id: sha1("date|amount|description|source")[:16]."""
        key = f"{date.isoformat()}|{_to_cents(Decimal(amount))}|{description_norm}|{source}"
        return hashlib.sha1(key.encode("utf-8")).hexdigest()[:16]

    @staticmethod
    def hash_raw(line: str) -> str:
        """sha256 of the original statement line; the line itself is never stored."""
        return hashlib.sha256(line.encode("utf-8")).hexdigest()


class LeakKind(str, Enum):
    ghost_subscription = "ghost_subscription"
    price_increase = "price_increase"
    duplicate_charge = "duplicate_charge"
    avoidable_fee = "avoidable_fee"
    # v2 (docs/spec-v2.md section 4)
    free_trial_converted = "free_trial_converted"
    fx_fee = "fx_fee"
    overlapping_service = "overlapping_service"


class LeakStatus(str, Enum):
    """Lifecycle of a leak in v2: detected → proposed → sent → resolved | ignored.

    `resolved_verified` means a later statement confirmed the charge is gone.
    """

    detected = "detected"
    proposed = "proposed"
    sent = "sent"
    resolved = "resolved"
    resolved_verified = "resolved_verified"
    ignored = "ignored"


class Leak(BaseModel):
    id: str
    kind: LeakKind
    merchant: str
    monthly_amount: Money
    annual_amount: Money
    confidence: float = PydanticField(ge=0, le=1)
    evidence: list[str]
    summary: str
    details: dict


class ActionKind(str, Enum):
    cancel_email = "cancel_email"
    claim_email = "claim_email"
    replace_with_miniapp = "replace_with_miniapp"
    ignore = "ignore"


class Action(BaseModel):
    id: str
    leak_id: str
    kind: ActionKind
    status: Literal["proposed", "confirmed", "sent", "failed", "skipped"]
    rationale: str
    payload: dict
    executed_at: datetime | None
    result: dict | None


class FieldType(str, Enum):
    text = "text"
    number = "number"
    money = "money"
    date = "date"
    bool = "bool"
    select = "select"
    ref = "ref"
    computed = "computed"


class Field(BaseModel):
    name: str
    label: str
    type: FieldType
    required: bool = False
    options: list[str] | None = None
    ref_table: str | None = None
    formula: str | None = None


class Table(BaseModel):
    name: str
    label: str
    fields: list[Field]


class ViewKind(str, Enum):
    list = "list"
    form = "form"
    detail = "detail"


class View(BaseModel):
    name: str
    kind: ViewKind
    table: str
    columns: list[str] | None
    title: str


class MiniAppSpec(BaseModel):
    id: str
    name: str
    description: str
    version: int
    tables: list[Table]
    views: list[View]
    seed: dict[str, list[dict]] = PydanticField(default_factory=dict)


class AddField(BaseModel):
    table: str
    field: Field


class RemoveField(BaseModel):
    table: str
    field_name: str


class Rename(BaseModel):
    table: str
    old: str
    new: str


class SpecDiff(BaseModel):
    add_fields: list[AddField] = PydanticField(default_factory=list)
    remove_fields: list[RemoveField] = PydanticField(default_factory=list)
    add_tables: list[Table] = PydanticField(default_factory=list)
    rename: list[Rename] = PydanticField(default_factory=list)
    change_views: list[View] = PydanticField(default_factory=list)


class AgentEvent(BaseModel):
    run_id: str
    ts: datetime
    agent: Literal["coordinator", "auditor", "negotiator", "builder", "privacy"]
    type: Literal["started", "tool_call", "tool_result", "decision", "finished", "error"]
    message: str
    data: dict = PydanticField(default_factory=dict)


class Report(BaseModel):
    run_id: str
    period_start: date
    period_end: date
    leaks: list[Leak]
    total_monthly: Money
    total_annual: Money
    transactions_count: int
