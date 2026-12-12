"""Upcoming recurring charges.

Method
    ``bond.leaks.recurrence.find_recurring`` finds merchants charged monthly or
    annually. For each one the next charge is the last observed charge moved
    forward by one period (one month keeping the day of month, clamped to the
    month length; one year for annual), repeated until it falls after
    ``today``. The amount is the last typical amount of the series (so a recent
    price increase is respected).

    A charge is listed when ``today < date <= today + days``. A series is
    skipped when it looks stale (its next date is more than one period behind
    today: the user probably cancelled) or when the merchant has many more
    charges than months (frequent purchases such as food delivery, which are not
    a subscription).

    ``is_leak`` is true when the merchant has a detected leak (any kind); the
    ``leak_id`` and ``leak_kind`` are included. Leaks are computed with
    ``bond.agents.auditor.detect_with_v2`` unless ``leaks`` is given.

Assumptions
    ``today`` defaults to the latest transaction date, so results are
    reproducible on a fixed statement. Dates are estimates, not promises.
    Nothing here logs descriptions.
"""

from __future__ import annotations

import calendar
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Iterable, Sequence

from bond.core.models import Leak, Transaction
from bond.leaks.recurrence import Recurring, find_recurring

FREQUENT_RATIO = 1.5


@dataclass(frozen=True)
class UpcomingCharge:
    merchant: str
    category: str | None
    date: date
    amount: Decimal
    cadence: str  # "monthly" | "annual"
    is_leak: bool
    leak_id: str | None
    leak_kind: str | None
    explain: str


def charges(
    transactions: Sequence[Transaction],
    days: int = 45,
    today: date | None = None,
    leaks: Iterable[Leak] | None = None,
) -> list[UpcomingCharge]:
    """Recurring charges expected in the next ``days`` days, sorted by date."""
    if days < 1:
        raise ValueError("days must be >= 1")
    txs = list(transactions)
    if not txs:
        return []
    today = today or max(t.date for t in txs)
    horizon = today.toordinal() + days

    if leaks is None:
        from bond.agents.auditor import detect_with_v2  # lazy: heavy import

        leaks = detect_with_v2(txs)
    by_merchant: dict[str, Leak] = {}
    for leak in leaks:
        by_merchant.setdefault(leak.merchant, leak)

    out: list[UpcomingCharge] = []
    for rec in find_recurring(txs):
        if len(rec.transactions) > len(rec.months) * FREQUENT_RATIO:
            continue
        when = _next_charge(rec, today)
        if when is None or when.toordinal() > horizon:
            continue
        amount = rec.amounts[-1]
        leak = by_merchant.get(rec.merchant)
        explain = (
            f"{rec.merchant}: {len(rec.months)} cobros {'mensuales' if rec.cadence == 'monthly' else 'anuales'}; "
            f"el último fue de ${amount:,.2f}, el siguiente se estima el {when.isoformat()}."
        )
        if leak:
            explain += " Está marcado como fuga."
        out.append(
            UpcomingCharge(
                merchant=rec.merchant,
                category=rec.category,
                date=when,
                amount=amount,
                cadence=rec.cadence,
                is_leak=leak is not None,
                leak_id=leak.id if leak else None,
                leak_kind=leak.kind.value if leak else None,
                explain=explain,
            )
        )
    out.sort(key=lambda c: (c.date, c.merchant))
    return out


def _add_months(d: date, n: int, day: int) -> date:
    index = d.year * 12 + d.month - 1 + n
    year, month = divmod(index, 12)
    month += 1
    return date(year, month, min(day, calendar.monthrange(year, month)[1]))


def _next_charge(rec: Recurring, today: date) -> date | None:
    last = rec.transactions[-1].date
    step = 1 if rec.cadence == "monthly" else 12
    nxt = _add_months(last, step, last.day)
    n = 1
    while nxt <= today:
        n += 1
        if n > 2:  # more than one whole period overdue: stale series
            return None
        nxt = _add_months(last, step * n, last.day)
    return nxt
