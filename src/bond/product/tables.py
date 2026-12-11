"""Every v2 ORM table, declared on `bond.core.storage.Base` (docs/contratos-v2.md §8).

The contract is frozen: adding or changing a column needs a new task.

| Table                    | Row                     | Primary key           | What it stores                                   |
|--------------------------|-------------------------|-----------------------|--------------------------------------------------|
| `leak_state`             | LeakStateRow            | leak_id               | status of a leak in the workspace + history      |
| `category_override`      | CategoryOverrideRow     | tx_id                 | category corrected by the user (trains NB)       |
| `conversation`           | ConversationRow         | id                    | a Consultor conversation                         |
| `conversation_turn`      | ConversationTurnRow     | id                    | question + `Answer` JSON + structured context    |
| `widget`                 | WidgetRow               | id                    | pinned `WidgetQuery`                             |
| `proposal`               | ProposalRow             | id                    | "Bond notó" proposal                             |
| `proposal_suppression`   | ProposalSuppressionRow  | key                   | dismissed proposal keys (do not show again)      |
| `agent_config`           | AgentConfigRow          | agent_id              | pause / budget / used tokens per agent           |
| `custom_agent`           | CustomAgentRow          | id                    | user-defined agent (`CustomAgentSpec` JSON)      |
| `outbound_log`           | OutboundLogRow          | id (autoincrement)    | everything sent outside the machine              |
| `savings_verification`   | SavingsVerificationRow  | leak_id               | proof that a resolved leak's charge disappeared  |

Privacy: loose columns hold only ids, states, dates, numbers and enums. Any
free text (questions, answers, previews) lives in `json`/text columns that are
not indexed, and must already be redacted (`bond.privacy.pipeline`).
`outbound_log.preview` holds at most 200 redacted characters.
"""
from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal

from sqlalchemy import JSON, Numeric, Text
from sqlalchemy.orm import Mapped, mapped_column

from bond.core.storage import Base


def _now() -> datetime:
    return datetime.now(timezone.utc)


class LeakStateRow(Base):
    __tablename__ = "leak_state"

    leak_id: Mapped[str] = mapped_column(primary_key=True)
    # LeakStatus value: detected | proposed | sent | resolved | resolved_verified | ignored
    status: Mapped[str] = mapped_column(default="detected", index=True)
    status_changed_at: Mapped[datetime] = mapped_column(default=_now)
    run_id: Mapped[str | None]
    # [{"status": "...", "at": "ISO datetime", "by": "user|agent:<id>"}]
    history: Mapped[list] = mapped_column(JSON, default=list)
    note: Mapped[str | None] = mapped_column(Text)


class CategoryOverrideRow(Base):
    __tablename__ = "category_override"

    tx_id: Mapped[str] = mapped_column(primary_key=True)
    category: Mapped[str]
    previous_category: Mapped[str | None]
    # normalized merchant key used to train the classifier (no free text)
    merchant_key: Mapped[str | None] = mapped_column(index=True)
    created_at: Mapped[datetime] = mapped_column(default=_now)


class ConversationRow(Base):
    __tablename__ = "conversation"

    id: Mapped[str] = mapped_column(primary_key=True)
    title: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(default=_now)
    updated_at: Mapped[datetime] = mapped_column(default=_now)


class ConversationTurnRow(Base):
    __tablename__ = "conversation_turn"

    id: Mapped[str] = mapped_column(primary_key=True)
    conversation_id: Mapped[str] = mapped_column(index=True)
    position: Mapped[int]
    question: Mapped[str] = mapped_column(Text)
    # `Answer` serialized with model_dump_json()
    answer_json: Mapped[str] = mapped_column(Text)
    # structured context for chained questions: {"intent", "slots"}
    context: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(default=_now)


class WidgetRow(Base):
    __tablename__ = "widget"

    id: Mapped[str] = mapped_column(primary_key=True)
    title: Mapped[str] = mapped_column(Text)
    # `WidgetQuery` as a dict
    query: Mapped[dict] = mapped_column(JSON)
    position: Mapped[int] = mapped_column(default=0)
    created_at: Mapped[datetime] = mapped_column(default=_now)


class ProposalRow(Base):
    __tablename__ = "proposal"

    id: Mapped[str] = mapped_column(primary_key=True)
    # upcoming_charge | anomaly | new_leak | create_agent | budget
    kind: Mapped[str] = mapped_column(index=True)
    # stable key to dedupe and suppress, e.g. "upcoming_charge:LK-001:2026-12-02"
    key: Mapped[str] = mapped_column(index=True)
    # open | accepted | dismissed
    status: Mapped[str] = mapped_column(default="open", index=True)
    # `Proposal` serialized with model_dump_json()
    json: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(default=_now)


class ProposalSuppressionRow(Base):
    __tablename__ = "proposal_suppression"

    key: Mapped[str] = mapped_column(primary_key=True)
    kind: Mapped[str]
    until: Mapped[datetime | None]
    created_at: Mapped[datetime] = mapped_column(default=_now)


class AgentConfigRow(Base):
    __tablename__ = "agent_config"

    # built-in agent ids: coordinator, auditor, negotiator, builder, consultant;
    # custom agents use their custom_agent.id
    agent_id: Mapped[str] = mapped_column(primary_key=True)
    paused: Mapped[bool] = mapped_column(default=False)
    budget_tokens: Mapped[int] = mapped_column(default=200000)
    used_tokens: Mapped[int] = mapped_column(default=0)
    # "YYYY-MM" the used_tokens counter belongs to; resets on a new month
    budget_month: Mapped[str | None]
    updated_at: Mapped[datetime] = mapped_column(default=_now)


class CustomAgentRow(Base):
    __tablename__ = "custom_agent"

    id: Mapped[str] = mapped_column(primary_key=True)
    # `CustomAgentSpec` serialized with model_dump_json()
    spec_json: Mapped[str] = mapped_column(Text)
    # the YAML shown in the code panel
    spec_yaml: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[str] = mapped_column(default="idle")
    active: Mapped[bool] = mapped_column(default=True)
    created_at: Mapped[datetime] = mapped_column(default=_now)
    last_fired_at: Mapped[datetime | None]


class OutboundLogRow(Base):
    __tablename__ = "outbound_log"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    ts: Mapped[datetime] = mapped_column(default=_now, index=True)
    agent: Mapped[str]
    # claude | mcp_client
    destination: Mapped[str]
    chars: Mapped[int]
    redacted: Mapped[bool] = mapped_column(default=True)
    # first 200 characters of the redacted payload
    preview: Mapped[str] = mapped_column(Text, default="")


class SavingsVerificationRow(Base):
    __tablename__ = "savings_verification"

    leak_id: Mapped[str] = mapped_column(primary_key=True)
    verified_at: Mapped[datetime] = mapped_column(default=_now)
    # first statement period where the charge no longer shows up, "YYYY-MM"
    verified_period: Mapped[str]
    run_id: Mapped[str | None]
    annual_amount: Mapped[Decimal] = mapped_column(Numeric(14, 2))
    # transaction ids that proved the absence/last occurrence
    evidence: Mapped[list] = mapped_column(JSON, default=list)


V2_TABLES = (
    "leak_state",
    "category_override",
    "conversation",
    "conversation_turn",
    "widget",
    "proposal",
    "proposal_suppression",
    "agent_config",
    "custom_agent",
    "outbound_log",
    "savings_verification",
)
