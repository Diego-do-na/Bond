"""Agent registry: status, pause, monthly token budget, metrics and activity.

* Config (paused, budget) lives in the ``agent_config`` table; usage comes from
  the in-process ``Ledger`` (total tokens per agent, summed over every run).
* Status is derived from events: ``started`` makes an agent ``working``;
  ``finished`` / ``error`` / ``paused`` / ``budget_exhausted`` make it ``idle``.
  A paused agent always shows ``paused``.
* ``Agent.run`` feeds ``record_event`` and calls ``check_gate``; failures here
  never break a run (they fall back to "not paused, budget available").

Event messages never carry transaction descriptions, so nothing sensitive is
kept in the activity log.
"""
from __future__ import annotations

import threading
from collections import deque
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import select

from bond.core import storage
from bond.core.config import get_settings
from bond.core.ledger import Ledger
from bond.core.models import AgentEvent

BUILTIN_AGENTS: dict[str, tuple[str, str]] = {
    "coordinator": ("Coordinador", "Orquesta el análisis y reparte el trabajo"),
    "auditor": ("Auditor", "Detecta fugas en tus movimientos"),
    "negotiator": ("Negociador", "Decide y redacta bajas y reclamos"),
    "builder": ("Constructor", "Evalúa y publica mini-apps"),
    "consultor": ("Consultor", "Responde preguntas sobre tu dinero"),
}
# aliases: agent names used by AgentEvent / the Ledger -> registry ids
_ALIASES = {"consultant": "consultor", "privacy": "coordinator"}
MAX_LOG = 5000
_END_TYPES = ("finished", "error", "paused", "budget_exhausted")

_lock = threading.Lock()
_log: deque[dict] = deque(maxlen=MAX_LOG)
_working: set[str] = set()
_offsets: dict[str, int] = {}  # ledger tokens already spent before this month


def canonical(agent: str) -> str:
    return _ALIASES.get(agent, agent)


def _month() -> str:
    return datetime.now(UTC).strftime("%Y-%m")


# --- events -----------------------------------------------------------------


def record_event(event: Any) -> None:
    """Keep the event in the activity log and update the working set."""
    agent = canonical(str(event.agent))
    with _lock:
        _log.append(
            {
                "ts": event.ts,
                "agent": agent,
                "type": str(event.type),
                "message": event.message,
                "run_id": event.run_id,
                "data": dict(event.data or {}),
            }
        )
        if event.type == "started":
            _working.add(agent)
        elif event.type in _END_TYPES:
            _working.discard(agent)


def reset_runtime() -> None:
    """Forget in-memory events and offsets (tests, demo reset)."""
    with _lock:
        _log.clear()
        _working.clear()
        _offsets.clear()


# --- config -----------------------------------------------------------------


def _row(session, agent_id: str):
    from bond.product.tables import AgentConfigRow

    row = session.get(AgentConfigRow, agent_id)
    month = _month()
    if row is None:
        row = AgentConfigRow(
            agent_id=agent_id,
            paused=False,
            budget_tokens=get_settings().bond_agent_budget_tokens,
            used_tokens=0,
            budget_month=month,
        )
        session.add(row)
    elif row.budget_month != month:
        # new month: the counter starts again from what the ledger holds now
        _offsets[agent_id] = _ledger_tokens(agent_id)
        row.budget_month = month
        row.used_tokens = 0
    return row


def _ledger_tokens(agent_id: str) -> int:
    ledger = Ledger.get()
    with ledger._lock:
        run_ids = list(ledger._runs)
    total = 0
    for run_id in run_ids:
        for name, data in ledger.summary(run_id)["by_agent"].items():
            if canonical(name) == agent_id:
                total += data["total_tokens"]
    return total


def used_tokens(agent_id: str) -> int:
    return max(_ledger_tokens(agent_id) - _offsets.get(agent_id, 0), 0)


def get_config(agent_id: str) -> tuple[bool, int, int]:
    """``(paused, budget_tokens, used_tokens)`` for the agent."""
    agent_id = canonical(agent_id)
    with storage._transaction() as session:
        row = _row(session, agent_id)
        used = max(used_tokens(agent_id), row.used_tokens)
        row.used_tokens = used
        return row.paused, row.budget_tokens, used


def set_paused(agent_id: str, paused: bool) -> None:
    with storage._transaction() as session:
        row = _row(session, canonical(agent_id))
        row.paused = paused
        row.updated_at = datetime.now(UTC)


def pause(agent_id: str) -> None:
    set_paused(agent_id, True)


def resume(agent_id: str) -> None:
    set_paused(agent_id, False)


def set_budget(agent_id: str, budget_tokens: int) -> None:
    if budget_tokens < 0:
        raise ValueError("budget_tokens must be >= 0")
    with storage._transaction() as session:
        row = _row(session, canonical(agent_id))
        row.budget_tokens = budget_tokens
        row.updated_at = datetime.now(UTC)


def check_gate(agent: str) -> str | None:
    """``"paused"``, ``"budget_exhausted"`` or ``None`` (free to run)."""
    try:
        paused, budget, used = get_config(agent)
    except Exception:  # the registry must never break a run
        return None
    if paused:
        return "paused"
    if used >= budget:
        return "budget_exhausted"
    return None


# --- views --------------------------------------------------------------------


def _decisions(agent_id: str) -> list[dict]:
    with _lock:
        return [e for e in _log if e["agent"] == agent_id and e["type"] == "decision"]


def _metrics(agent_id: str) -> dict:
    decisions = _decisions(agent_id)
    leaks = 0
    money = Decimal("0.00")
    for entry in decisions:
        output = entry["data"].get("output")
        found = output.get("leaks") if isinstance(output, dict) else None
        if not isinstance(found, list):
            continue
        leaks += len(found)
        for leak in found:
            try:
                money += Decimal(str(leak.get("annual_amount", "0")))
            except Exception:
                pass
    return {"decisions": len(decisions), "leaks_found": leaks, "money_detected": money.quantize(Decimal("0.01"))}


def agent_info(agent_id: str) -> dict:
    """Registry view of a built-in agent, shaped like ``AgentInfo``."""
    agent_id = canonical(agent_id)
    if agent_id not in BUILTIN_AGENTS:
        raise KeyError(agent_id)
    name, role = BUILTIN_AGENTS[agent_id]
    paused, budget, used = get_config(agent_id)
    recent = sorted(_decisions(agent_id), key=lambda e: e["ts"], reverse=True)[:3]
    return {
        "id": agent_id,
        "name": name,
        "role": role,
        "builtin": True,
        "status": "paused" if paused else ("working" if agent_id in _working else "idle"),
        "tools": [],
        "permissions": ["read", "propose"] if agent_id in ("negotiator", "builder") else ["read"],
        "budget_tokens": budget,
        "used_tokens": used,
        "metrics": _metrics(agent_id),
        "last_decisions": [{"ts": e["ts"], "summary": e["message"][:280], "ref": None} for e in recent],
        "spec": None,
    }


def list_agents() -> list[dict]:
    return [agent_info(agent_id) for agent_id in BUILTIN_AGENTS]


def is_known(agent_id: str) -> bool:
    return canonical(agent_id) in BUILTIN_AGENTS


def activity(agent: str | None = None, run_id: str | None = None, limit: int = 50, offset: int = 0) -> list[dict]:
    """Events of every run, newest first, filtered and paginated.

    Merges the in-process log with events persisted in the ``events`` table.
    """
    with _lock:
        entries = list(_log)
    seen = {(e["run_id"], e["ts"].isoformat(), e["agent"], e["type"], e["message"]) for e in entries}
    try:
        with storage._transaction() as session:
            raws = list(session.scalars(select(storage.EventRow.json)))
        for raw in raws:
            ev = AgentEvent.model_validate_json(raw)
            key = (ev.run_id, ev.ts.isoformat(), canonical(ev.agent), ev.type, ev.message)
            if key not in seen:
                seen.add(key)
                entries.append(
                    {"ts": ev.ts, "agent": canonical(ev.agent), "type": ev.type, "message": ev.message, "run_id": ev.run_id}
                )
    except Exception:
        pass
    if agent:
        entries = [e for e in entries if e["agent"] == canonical(agent)]
    if run_id:
        entries = [e for e in entries if e["run_id"] == run_id]
    entries.sort(key=lambda e: e["ts"], reverse=True)
    return entries[offset : offset + limit]
