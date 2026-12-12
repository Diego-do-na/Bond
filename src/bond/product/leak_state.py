"""Leak lifecycle state machine (docs/contratos-v2.md §3.2).

Valid transitions::

    detected -> proposed | ignored
    proposed -> sent | ignored
    sent     -> resolved | ignored | resolved_verified
    resolved -> resolved_verified | ignored
    ignored  -> detected            (the user changes their mind)

``resolved_verified`` is only reachable from ``sent`` or ``resolved`` and only
by the system (``by != "user"``), never by hand; nothing leaves it. Asking for
the current status again is a no-op. Confirming a v1 action moves the leak to
``sent`` (``mark_sent``).
"""
from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import select

from bond.core import storage
from bond.core.models import LeakStatus
from bond.product.tables import LeakStateRow

TRANSITIONS: dict[str, frozenset[str]] = {
    "detected": frozenset({"proposed", "ignored"}),
    "proposed": frozenset({"sent", "ignored"}),
    "sent": frozenset({"resolved", "ignored", "resolved_verified"}),
    "resolved": frozenset({"resolved_verified", "ignored"}),
    "resolved_verified": frozenset(),
    "ignored": frozenset({"detected"}),
}


class InvalidTransition(Exception):
    """The requested status change is not allowed."""


def _value(status: LeakStatus | str) -> str:
    return status.value if isinstance(status, LeakStatus) else str(status)


def can_transition(current: LeakStatus | str, new: LeakStatus | str, *, by: str = "user") -> bool:
    cur, nxt = _value(current), _value(new)
    if cur == nxt:
        return True
    if nxt == "resolved_verified" and by == "user":
        return False
    return nxt in TRANSITIONS.get(cur, frozenset())


def get_state(leak_id: str) -> tuple[str, datetime | None]:
    """(status, status_changed_at); ``("detected", None)`` without a row."""
    with storage._transaction() as session:
        row = session.get(LeakStateRow, leak_id)
        if row is None:
            return "detected", None
        return row.status, row.status_changed_at


def get_states() -> dict[str, tuple[str, datetime]]:
    with storage._transaction() as session:
        rows = session.scalars(select(LeakStateRow))
        return {r.leak_id: (r.status, r.status_changed_at) for r in rows}


def set_status(
    leak_id: str,
    new: LeakStatus | str,
    *,
    by: str = "user",
    note: str | None = None,
    run_id: str | None = None,
) -> tuple[str, datetime]:
    """Apply a transition and record it in the history.

    Raises ``InvalidTransition``. Returns the new status and its timestamp.
    """
    nxt = _value(new)
    with storage._transaction() as session:
        row = session.get(LeakStateRow, leak_id)
        cur = row.status if row is not None else "detected"
        if not can_transition(cur, nxt, by=by):
            raise InvalidTransition(f"{cur} -> {nxt}")
        now = datetime.now(timezone.utc)
        if row is None:
            row = LeakStateRow(leak_id=leak_id, status="detected", status_changed_at=now, history=[])
            session.add(row)
        if cur != nxt:
            row.status = nxt
            row.status_changed_at = now
            row.history = [*(row.history or []), {"status": nxt, "at": now.isoformat(), "by": by}]
        if note is not None:
            row.note = note
        if run_id and not row.run_id:
            row.run_id = run_id
        return row.status, row.status_changed_at


def mark_sent(leak_id: str, *, by: str = "agent:negotiator") -> str:
    """Move a leak to ``sent`` after the user confirms a v1 action.

    Walks ``detected -> proposed -> sent``; leaks already ``sent`` or beyond,
    or ignored, are left alone. Returns the final status.
    """
    cur, _ = get_state(leak_id)
    if cur == "detected":
        set_status(leak_id, "proposed", by=by)
        cur = "proposed"
    if cur == "proposed":
        set_status(leak_id, "sent", by=by)
        cur = "sent"
    return cur
