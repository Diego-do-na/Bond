"""Workspace: the unified "current state" that Inicio, Dinero and Fugas read.

Definition of "estado actual"
    * Transactions: the union, deduplicated by ``Transaction.id``, of the
      transactions of every run whose status is ``done``. When the same id shows
      up in several runs (overlapping statements) it is counted once; the copy
      from the most recent run wins.
    * Leaks: for each ``(kind, merchant)`` pair, the leak from the most recent
      ``done`` run that reports it. Its status comes from ``leak_state`` (by
      leak id); a leak without a row is ``detected``.
    * "Most recent run" is ordered by ``(created_at, id)``.

Periods
    ``month`` (``2026-11``), ``quarter`` (``2026-Q4``) and ``year`` (``2026``).
    Bounds are inclusive calendar dates. The default reference is the period of
    the given kind that contains the most recent transaction of the workspace.
    "Trimestre pasado" is ``previous_period`` of a quarter (Q1 goes back to Q4
    of the previous year).

Overview figures (all ``Decimal`` with 2 decimals, positive = money out)
    * ``detected_annual``: sum of ``annual_amount`` of leaks that are not
      ``ignored``.
    * ``detected_monthly``: ``detected_annual / 12``, rounded half up.
    * ``confirmed_annual``: same sum over ``sent``, ``resolved`` and
      ``resolved_verified``.
    * ``achieved_annual``: same sum over ``resolved_verified`` only.
    * ``leaks_open``: leaks in ``detected``, ``proposed`` or ``sent``.
    * ``actions_pending``: leaks in ``proposed``.
    * ``next_avoidable``: the soonest projected charge among open leaks. The
      projection takes the recurring series of the leak's merchant
      (``bond.leaks.recurrence``), adds its cadence (1 month or 1 year) to the
      last charge until the date is not before ``today``, and uses that
      series' latest amount. ``None`` if no open leak has a recurring series.
    Leaks are not filtered by period: a leak is a standing condition of the
    account, so ``period`` in the overview only echoes the selected period.
"""
from __future__ import annotations

import calendar
from datetime import date
from decimal import ROUND_HALF_UP, Decimal

from sqlalchemy import select

from bond.api.v2.schemas import Period
from bond.core import storage
from bond.core.models import Leak, LeakStatus, Transaction
from bond.leaks.recurrence import find_recurring

OPEN_STATUSES = frozenset({"detected", "proposed", "sent"})
CONFIRMED_STATUSES = frozenset({"sent", "resolved", "resolved_verified"})
_CENTS = Decimal("0.01")


class NoData(Exception):
    """The workspace has no transactions to derive a period from."""


# --- periods -------------------------------------------------------------------


def parse_period(kind: str | None, ref: str | None = None, *, latest: date | None = None) -> Period:
    """Validate ``kind``/``ref`` into a ``Period``.

    ``kind`` defaults to ``month``. Without ``ref`` the period containing
    ``latest`` (default: the most recent workspace transaction) is used.
    Raises ``ValueError`` for an invalid pair and ``NoData`` if no default can be
    derived.
    """
    kind = kind or "month"
    if kind not in ("month", "quarter", "year"):
        raise ValueError(f"invalid period kind {kind!r}")
    if ref is None:
        latest = latest or latest_date()
        if latest is None:
            raise NoData("no transactions")
        return _containing(kind, latest)
    period = Period(kind=kind, ref=ref)  # type: ignore[arg-type]
    period_bounds(period)
    return period


def _containing(kind: str, day: date) -> Period:
    if kind == "month":
        ref = f"{day:%Y-%m}"
    elif kind == "quarter":
        ref = f"{day.year}-Q{(day.month - 1) // 3 + 1}"
    else:
        ref = f"{day.year}"
    return Period(kind=kind, ref=ref)  # type: ignore[arg-type]


def period_bounds(period: Period) -> tuple[date, date]:
    """Inclusive (first day, last day) of the period."""
    if period.kind == "month":
        year, month = int(period.ref[:4]), int(period.ref[5:7])
        return date(year, month, 1), date(year, month, calendar.monthrange(year, month)[1])
    if period.kind == "quarter":
        year, quarter = int(period.ref[:4]), int(period.ref[-1])
        first, last = 3 * quarter - 2, 3 * quarter
        return date(year, first, 1), date(year, last, calendar.monthrange(year, last)[1])
    year = int(period.ref)
    return date(year, 1, 1), date(year, 12, 31)


def previous_period(period: Period) -> Period:
    """The period of the same kind right before (Q1 -> previous year's Q4)."""
    start, _ = period_bounds(period)
    before = date.fromordinal(start.toordinal() - 1)
    return _containing(period.kind, before)


# --- state ---------------------------------------------------------------------


def _done_runs() -> list[storage.Run]:
    with storage._transaction() as session:
        runs = list(session.scalars(select(storage.Run).where(storage.Run.status == "done")))
        session.expunge_all()
    return sorted(runs, key=lambda r: (r.created_at, r.id))


def transactions(period: Period | None = None) -> list[Transaction]:
    """Deduplicated transactions of all done runs, sorted by (date, id).

    With ``period`` only those inside its bounds.
    """
    by_id: dict[str, Transaction] = {}
    for run in _done_runs():  # oldest first: newer runs overwrite
        for tx in storage.load_transactions(run.id):
            by_id[tx.id] = tx
    items = sorted(by_id.values(), key=lambda t: (t.date, t.id))
    if period is not None:
        start, end = period_bounds(period)
        items = [t for t in items if start <= t.date <= end]
    return items


def latest_date() -> date | None:
    items = transactions()
    return items[-1].date if items else None


def leaks() -> list[tuple[Leak, str]]:
    """Latest leak per (kind, merchant) with its status, as ``(leak, status)``."""
    latest: dict[tuple[str, str], Leak] = {}
    for run in _done_runs():
        for leak in storage.load_leaks(run.id):
            latest[(leak.kind.value, leak.merchant)] = leak
    states = _states(leak.id for leak in latest.values())
    return [(leak, states.get(leak.id, "detected")) for leak in latest.values()]


def _states(ids) -> dict[str, str]:
    from bond.product.tables import LeakStateRow

    ids = list(ids)
    if not ids:
        return {}
    with storage._transaction() as session:
        rows = session.execute(
            select(LeakStateRow.leak_id, LeakStateRow.status).where(LeakStateRow.leak_id.in_(ids))
        )
        return {leak_id: status for leak_id, status in rows}


# --- overview ------------------------------------------------------------------


def _money(value: Decimal) -> Decimal:
    return value.quantize(_CENTS, rounding=ROUND_HALF_UP)


def _add_months(day: date, months: int) -> date:
    index = day.month - 1 + months
    year, month = day.year + index // 12, index % 12 + 1
    return date(year, month, min(day.day, calendar.monthrange(year, month)[1]))


def next_avoidable(
    items: list[tuple[Leak, str]], txs: list[Transaction], today: date
) -> dict | None:
    """Soonest projected charge of an open leak, or ``None`` (see module doc)."""
    series = {rec.merchant: rec for rec in find_recurring(txs)}
    best: tuple[date, str, Decimal, str] | None = None
    for leak, status in items:
        rec = series.get(leak.merchant)
        if status not in OPEN_STATUSES or rec is None:
            continue
        step = 1 if rec.cadence == "monthly" else 12
        last = rec.transactions[-1].date
        n = 1
        due = _add_months(last, step)
        while due < today:
            n += 1
            due = _add_months(last, step * n)
        candidate = (due, leak.id, rec.amounts[-1], leak.merchant)
        if best is None or candidate[:2] < best[:2]:
            best = candidate
    if best is None:
        return None
    due, leak_id, amount, merchant = best
    return {"merchant": merchant, "amount": _money(amount), "date": due, "leak_id": leak_id}


def overview(period: Period, today: date | None = None) -> dict:
    """The ``Overview`` payload for ``period`` (see module docstring)."""
    today = today or date.today()
    items = leaks()
    total = lambda keep: _money(  # noqa: E731
        sum((leak.annual_amount for leak, st in items if keep(st)), Decimal("0"))
    )
    detected = total(lambda st: st != "ignored")
    return {
        "period": period,
        "detected_annual": detected,
        "detected_monthly": _money(detected / 12),
        "confirmed_annual": total(lambda st: st in CONFIRMED_STATUSES),
        "achieved_annual": total(lambda st: st == "resolved_verified"),
        "leaks_open": sum(1 for _, st in items if st in OPEN_STATUSES),
        "actions_pending": sum(1 for _, st in items if st == "proposed"),
        "next_avoidable": next_avoidable(items, transactions(), today),
    }


__all__ = [
    "NoData",
    "LeakStatus",
    "latest_date",
    "leaks",
    "next_avoidable",
    "overview",
    "parse_period",
    "period_bounds",
    "previous_period",
    "transactions",
]
