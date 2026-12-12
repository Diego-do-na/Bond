"""Proactive "Bond notó" proposals (docs/contratos-v2.md §3.7, docs/propuestas.md).

Five generators look at the workspace and create ``ProposalRow`` rows:

* ``upcoming_charge``: an open leak charges within ``UPCOMING_DAYS`` days.
* ``anomaly``: robust-z anomalies inside the latest month of the workspace.
* ``new_leak``: leaks of the latest run that no earlier run had.
* ``budget``: an agent used ``BUDGET_RATIO`` or more of its monthly token budget.
* ``create_agent``: the same intent + slot was asked ``ASK_THRESHOLD``+ times in
  ``ASK_WINDOW_DAYS`` days; proposes a custom agent with a prefilled spec.

Deduplication is by ``key``. Dismissing without suppression snoozes the key for
``SNOOZE_DAYS``; dismissing with ``suppress=True`` writes a
``ProposalSuppressionRow`` and the key never comes back.

Everything is local and deterministic (dry works offline). Merchant names pass
through ``safe_label`` and no transaction description is stored or logged.
"""
from __future__ import annotations

import logging
import math
import unicodedata
from collections import defaultdict
from datetime import UTC, date, datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal
from uuid import uuid4

from sqlalchemy import select

from bond.api.v2.schemas import CustomAgentSpec, Proposal
from bond.core import storage
from bond.product import workspace as ws

logger = logging.getLogger(__name__)

UPCOMING_DAYS = 7
BUDGET_RATIO = 0.8
ASK_THRESHOLD = 3
ASK_WINDOW_DAYS = 14
SNOOZE_DAYS = 7
MAX_NEW_LEAKS = 3
MAX_ANOMALIES = 3
OPEN_LEAK_STATES = frozenset({"detected", "proposed", "sent"})
# conversation intents that can become a spending agent
_SPEND_INTENTS = frozenset({"spend_total", "category_breakdown", "top_merchants", "compare", "compare_entities"})
_CENTS = Decimal("0.01")

KINDS = ("upcoming_charge", "anomaly", "new_leak", "create_agent", "budget")


# --- helpers ----------------------------------------------------------------------


def _fold(text: str) -> str:
    text = unicodedata.normalize("NFKD", text.casefold())
    return "".join(c for c in text if not unicodedata.combining(c)).strip()


def _fmt(value: Decimal) -> str:
    return f"${value.quantize(_CENTS, ROUND_HALF_UP):,.2f}"


def _money(value: Decimal) -> str:
    return f"{value.quantize(_CENTS, ROUND_HALF_UP):.2f}"


def _label(text: str | None) -> str:
    from bond.agents.consultant_query import safe_label

    return safe_label(text)


def _now() -> datetime:
    return datetime.now(UTC)


def _naive(value: datetime) -> datetime:
    return value.astimezone(UTC).replace(tzinfo=None) if value.tzinfo else value


_MONTHS_ES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre",
              "octubre", "noviembre", "diciembre"]


def _date_es(day: date) -> str:
    return f"{day.day} de {_MONTHS_ES[day.month - 1]}"


def _candidate(kind: str, key: str, title: str, body: str, cta: str, payload: dict) -> dict:
    return {"kind": kind, "key": key, "title": title[:200], "body": body, "cta": cta, "payload": payload}


# --- generators -------------------------------------------------------------------


def upcoming_charge(txs, leaks, today: date) -> list[dict]:
    """Open leaks that charge within ``UPCOMING_DAYS`` days (including today)."""
    from bond.insights import upcoming

    open_ids = {leak.id for leak, status in leaks if status in OPEN_LEAK_STATES}
    out = []
    for charge in upcoming.charges(txs, days=UPCOMING_DAYS, today=today, leaks=[l for l, _ in leaks]):
        if not charge.is_leak or charge.leak_id not in open_ids or charge.date < today:
            continue
        delta = (charge.date - today).days
        when = "Hoy" if delta == 0 else "Mañana" if delta == 1 else f"El {_date_es(charge.date)}"
        name = _label(charge.merchant)
        out.append(_candidate(
            "upcoming_charge",
            f"upcoming_charge:{charge.leak_id}:{charge.date.isoformat()}",
            f"{when} se cobra {name}: {_fmt(charge.amount)}",
            "Es una fuga abierta. Si actúas antes del cargo, puedes evitarlo.",
            "Ver la fuga",
            {"leak_id": charge.leak_id, "date": charge.date.isoformat(), "amount": _money(charge.amount),
             "route": f"#/fugas/{charge.leak_id}"},
        ))
    return out


def anomaly(txs, today: date) -> list[dict]:
    """Charges flagged as anomalous inside the month of ``today``."""
    from bond.insights import anomalies as anom

    found = [a for a in anom.anomalies(txs, by="merchant")
             if (a.date.year, a.date.month) == (today.year, today.month)]
    found.sort(key=lambda a: (-a.z if math.isfinite(a.z) else -1e9, a.tx_id))
    out = []
    for a in found[:MAX_ANOMALIES]:
        name = _label(a.merchant)
        ratio = f"{a.ratio:.1f}".rstrip("0").rstrip(".")
        out.append(_candidate(
            "anomaly",
            f"anomaly:{a.tx_id}",
            f"Un cargo de {name} salió {ratio} veces más alto de lo normal",
            f"Cobraron {_fmt(a.amount)} el {_date_es(a.date)}; lo habitual son unos {_fmt(a.expected)}. "
            "Revisa si hubo un error.",
            "Ver detalle",
            {"tx_id": a.tx_id, "merchant": name, "date": a.date.isoformat(), "amount": _money(a.amount),
             "expected": _money(a.expected), "route": "#/dinero"},
        ))
    return out


def new_leak() -> list[dict]:
    """Leaks of the latest done run that no earlier done run had (open ones only)."""
    runs = ws._done_runs()
    if not runs:
        return []
    seen: set[tuple[str, str]] = set()
    for run in runs[:-1]:
        seen.update((l.kind.value, l.merchant) for l in storage.load_leaks(run.id))
    latest = [l for l in storage.load_leaks(runs[-1].id) if (l.kind.value, l.merchant) not in seen]
    states = ws._states(l.id for l in latest)
    latest = [l for l in latest if states.get(l.id, "detected") in OPEN_LEAK_STATES]
    latest.sort(key=lambda l: (-l.annual_amount, l.id))
    out = []
    for leak in latest[:MAX_NEW_LEAKS]:
        name = _label(leak.merchant)
        out.append(_candidate(
            "new_leak",
            f"new_leak:{leak.kind.value}:{_fold(leak.merchant)}",
            f"Encontré una fuga nueva: {name} ({_fmt(leak.monthly_amount)} al mes)",
            f"Al año serían {_fmt(leak.annual_amount)}.",
            "Revisar fuga",
            {"leak_id": leak.id, "kind": leak.kind.value, "monthly_amount": _money(leak.monthly_amount),
             "annual_amount": _money(leak.annual_amount), "route": f"#/fugas/{leak.id}"},
        ))
    return out


def budget(now: datetime | None = None) -> list[dict]:
    """Agents that used at least ``BUDGET_RATIO`` of this month's token budget."""
    from bond.product import agents_registry, custom_agents

    now = now or _now()
    ids = list(agents_registry.BUILTIN_AGENTS) + custom_agents.list_ids()
    out = []
    for agent_id in ids:
        try:
            _paused, limit, used = agents_registry.get_config(agent_id)
        except Exception:
            continue
        if limit <= 0 or used / limit < BUDGET_RATIO:
            continue
        pct = used / limit
        if custom_agents.exists(agent_id):
            spec = custom_agents.get_spec(agent_id)
            name = spec.name if spec else agent_id
        else:
            name = agents_registry.BUILTIN_AGENTS[agent_id][0]
        out.append(_candidate(
            "budget",
            f"budget:{agent_id}:{now:%Y-%m}",
            f"{name} usó el {round(pct * 100)} % de su presupuesto del mes",
            f"Le quedan {max(limit - used, 0):,} tokens. Al agotarse responderá en modo dry hasta el mes siguiente.",
            "Ajustar presupuesto",
            {"agent_id": agent_id, "used_pct": round(pct, 2), "route": f"#/agentes/{agent_id}"},
        ))
    return out


def _percentile(values: list[Decimal], q: float) -> Decimal:
    values = sorted(values)
    if len(values) == 1:
        return values[0]
    pos = (len(values) - 1) * q
    lo = math.floor(pos)
    hi = min(lo + 1, len(values) - 1)
    return values[lo] + (values[hi] - values[lo]) * Decimal(str(pos - lo))


def suggested_threshold(txs, *, merchant: str | None = None, category: str | None = None) -> Decimal | None:
    """p75 of the monthly spend of a merchant/category, rounded to the nearest $100 (min $100)."""
    from bond.product import custom_agents

    cats = custom_agents._categories(txs) if category else {}
    monthly: dict[str, Decimal] = defaultdict(Decimal)
    for t in txs:
        if t.amount <= 0:
            continue
        if merchant and not custom_agents._matches(merchant, t.merchant, t.description):
            continue
        if category and cats.get(t.id) != category:
            continue
        monthly[f"{t.date:%Y-%m}"] += t.amount
    if not monthly:
        return None
    p75 = _percentile(list(monthly.values()), 0.75)
    rounded = (p75 / 100).quantize(Decimal("1"), ROUND_HALF_UP) * 100
    return max(rounded, Decimal(100)).quantize(_CENTS)


def _recent_asks(now: datetime) -> dict[tuple[str, str, str], int]:
    """``(intent, kind, slot) -> turns`` for the last ``ASK_WINDOW_DAYS`` days."""
    from bond.product.tables import ConversationTurnRow

    since = _naive(now) - timedelta(days=ASK_WINDOW_DAYS)
    counts: dict[tuple[str, str, str], int] = defaultdict(int)
    with storage._transaction() as session:
        rows = session.execute(
            select(ConversationTurnRow.context, ConversationTurnRow.created_at)
            .where(ConversationTurnRow.created_at >= since)
        ).all()
    for ctx, _created in rows:
        ctx = ctx or {}
        intent = ctx.get("intent")
        slots = ctx.get("slots") or {}
        if intent not in _SPEND_INTENTS:
            continue
        if slots.get("merchant"):
            counts[(intent, "merchant", slots["merchant"])] += 1
        elif slots.get("category"):
            counts[(intent, "category", slots["category"])] += 1
    return counts


def create_agent(txs, now: datetime | None = None) -> list[dict]:
    """Proposes an own agent for an intent + slot asked ``ASK_THRESHOLD``+ times in 14 days."""
    from bond.product import custom_agents

    now = now or _now()
    existing = set()
    for agent_id in custom_agents.list_ids():
        spec = custom_agents.get_spec(agent_id)
        if spec and spec.condition.target:
            existing.add(_fold(spec.condition.target))
    # several intents can ask about the same slot: the proposal is per slot
    by_slot: dict[tuple[str, str], int] = defaultdict(int)
    for (_intent, kind, slot), n in _recent_asks(now).items():
        by_slot[(kind, slot)] += n
    out = []
    for (kind, slot), n in sorted(by_slot.items(), key=lambda kv: (-kv[1], kv[0])):
        if n < ASK_THRESHOLD or _fold(slot) in existing:
            continue
        name = _label(slot) if kind == "merchant" else slot
        if name == "[TACHADO]":
            continue
        threshold = suggested_threshold(txs, merchant=slot if kind == "merchant" else None,
                                        category=slot if kind == "category" else None)
        if threshold is None:
            continue
        metric = "merchant_spend" if kind == "merchant" else "category_spend"
        spec = CustomAgentSpec.model_validate({
            "name": f"Vigía de {name}"[:60],
            "goal": f"Avisarme si {name} pasa de {_fmt(threshold)} al mes"[:280],
            "trigger": "on_upload",
            "condition": {"metric": metric, "target": name, "op": "gt", "threshold": _money(threshold),
                          "window": "month"},
            "effect": "notify",
            "permissions": ["read"],
        })
        try:
            custom_agents.validate_spec(spec)
        except custom_agents.SpecError:
            continue
        out.append(_candidate(
            "create_agent",
            f"create_agent:{kind}:{_fold(slot)}",
            f"Veo que preguntas seguido por {name}. ¿Creo un agente que te avise si pasa de {_fmt(threshold)}?",
            f"Lo preguntaste {n} veces en los últimos {ASK_WINDOW_DAYS} días. El umbral es lo que "
            "normalmente gastas en un mes alto. El agente se crea en pausa hasta que lo confirmes.",
            "Crear agente",
            {"spec": spec.model_dump(mode="json"), "target": name, "threshold": _money(threshold),
             "asked": n},
        ))
    return out


# --- store ------------------------------------------------------------------------


def _blocked_keys(now: datetime) -> set[str]:
    """Keys that must not be created again: suppressed, open, accepted or recently dismissed."""
    from bond.product.tables import ProposalRow, ProposalSuppressionRow

    snooze_from = _naive(now) - timedelta(days=SNOOZE_DAYS)
    with storage._transaction() as session:
        blocked = set(session.scalars(select(ProposalSuppressionRow.key)))
        for key, status, created in session.execute(
            select(ProposalRow.key, ProposalRow.status, ProposalRow.created_at)
        ):
            if status != "dismissed" or _naive(created) >= snooze_from:
                blocked.add(key)
    return blocked


def _store(candidates: list[dict], now: datetime) -> list[Proposal]:
    from bond.product.tables import ProposalRow

    blocked = _blocked_keys(now)
    created = []
    for c in candidates:
        if c["key"] in blocked:
            continue
        blocked.add(c["key"])
        proposal = Proposal(id=f"pr-{uuid4().hex[:10]}", kind=c["kind"], title=c["title"], body=c["body"],
                            cta=c["cta"], payload=c["payload"], created_at=now)
        with storage._transaction() as session:
            session.add(ProposalRow(id=proposal.id, kind=proposal.kind, key=c["key"], status="open",
                                    json=proposal.model_dump_json()))
        created.append(proposal)
    return created


def generate(now: datetime | None = None) -> list[Proposal]:
    """Run every generator and store the new proposals. A failing generator is skipped."""
    from bond.product import custom_agents  # noqa: F401  (import errors surface here, not per generator)

    now = now or _now()
    txs = ws.transactions()
    candidates: list[dict] = []
    steps = [("budget", lambda: budget(now)), ("create_agent", lambda: create_agent(txs, now))]
    if txs:
        today = txs[-1].date
        leaks = ws.leaks()
        steps = [
            ("upcoming_charge", lambda: upcoming_charge(txs, leaks, today)),
            ("anomaly", lambda: anomaly(txs, today)),
            ("new_leak", new_leak),
        ] + steps
    for name, fn in steps:
        try:
            candidates.extend(fn())
        except Exception as exc:  # one broken generator must not hide the others
            logger.warning("Proposal generator %s failed (%s)", name, type(exc).__name__)
    return _store(candidates, now)


def regenerate(now: datetime | None = None) -> list[Proposal]:
    """Entry point for the API, the run hook and the scheduler; never raises."""
    try:
        created = generate(now)
    except Exception as exc:
        logger.warning("Proposal generation failed (%s)", type(exc).__name__)
        return []
    sync_weekly()
    return created


def on_run_finished(run_id: str = "", leaks_found: int = 0) -> list[Proposal]:
    """Hook for ``agents.runs`` (same signature as ``custom_agents.on_run_finished``)."""
    return regenerate()


def _weekly() -> None:
    regenerate()


def sync_weekly() -> bool:
    """Keep the weekly regeneration registered only while the workspace has data."""
    from bond.product import scheduler

    try:
        needed = bool(ws.transactions())
    except Exception:
        needed = False
    if needed:
        scheduler.register_callback(scheduler.WEEKLY, _weekly)
    else:
        scheduler.unregister_callback(scheduler.WEEKLY, _weekly)
    return needed


# --- reading and acting -----------------------------------------------------------


class ProposalNotFound(KeyError):
    pass


class ProposalClosed(RuntimeError):
    """The proposal is no longer open."""


def list_open() -> list[Proposal]:
    from bond.product.tables import ProposalRow

    with storage._transaction() as session:
        rows = list(session.execute(
            select(ProposalRow.json, ProposalRow.created_at).where(ProposalRow.status == "open")
        ))
    rows.sort(key=lambda r: _naive(r[1]), reverse=True)
    return [Proposal.model_validate_json(raw) for raw, _ in rows]


def _open_row(session, proposal_id: str):
    from bond.product.tables import ProposalRow

    row = session.get(ProposalRow, proposal_id)
    if row is None:
        raise ProposalNotFound(proposal_id)
    if row.status != "open":
        raise ProposalClosed(proposal_id)
    return row


def accept(proposal_id: str) -> dict:
    """Mark accepted and return ``result`` (``route`` always; ``agent_id`` for create_agent)."""
    from bond.product import agents_registry, custom_agents

    with storage._transaction() as session:
        row = _open_row(session, proposal_id)
        proposal = Proposal.model_validate_json(row.json)
    payload = proposal.payload
    result: dict = {"route": payload.get("route", "#/")}
    if proposal.kind in ("upcoming_charge", "new_leak"):
        result.update(action="open_leak", leak_id=payload.get("leak_id"))
    elif proposal.kind == "create_agent":
        agent_id = custom_agents.create(CustomAgentSpec.model_validate(payload["spec"]))
        agents_registry.pause(agent_id)  # paused until the user confirms in the UI
        result.update(action="agent_created", agent_id=agent_id, paused=True, route=f"#/agentes/{agent_id}")
    elif proposal.kind == "budget":
        result.update(action="open_agent", agent_id=payload.get("agent_id"))
    else:
        result.update(action="open_anomaly", tx_id=payload.get("tx_id"))
    with storage._transaction() as session:
        _open_row(session, proposal_id).status = "accepted"
    return result


def dismiss(proposal_id: str, *, suppress: bool = False) -> None:
    """Dismiss; with ``suppress`` the key is never proposed again, otherwise it snoozes ``SNOOZE_DAYS``."""
    from bond.product.tables import ProposalSuppressionRow

    with storage._transaction() as session:
        row = _open_row(session, proposal_id)
        row.status = "dismissed"
        if suppress and session.get(ProposalSuppressionRow, row.key) is None:
            session.add(ProposalSuppressionRow(key=row.key, kind=row.kind, until=None))
