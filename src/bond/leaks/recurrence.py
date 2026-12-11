"""Recurring charge detection per merchant.

This is the base for ghost subscriptions, price increases and duplicate charges.

Only charges (``amount > 0``) with a known merchant are considered. Charges are
grouped by merchant and then by calendar month: a month counts once, however
many charges it has. Two consecutive months with charges are linked when any
charge of the first and any charge of the second are separated by the cadence
window.

Thresholds:

* ``monthly``: at least 3 months, 25 to 35 days apart. One missed month (50 to
  70 days) is tolerated once per series.
* ``annual``: at least 2 occurrences, 350 to 380 days apart, no missed periods.

A link outside the window ends the series. Every series long enough is kept, so
a subscription that was paused and resumed keeps its earlier history. Monthly
is tried first; a merchant is reported at most once.

Dates alone decide: a merchant with frequent purchases (food delivery, for
instance) also qualifies as monthly. Compare ``len(transactions)`` with
``len(months)`` to tell those apart.
"""
from collections import defaultdict
from dataclasses import dataclass
from decimal import Decimal
from itertools import groupby
from statistics import median_low
from typing import Literal

from bond.core.models import Transaction

MONTHLY_DAYS = (25, 35)
MONTHLY_GAP_DAYS = (50, 70)
MONTHLY_MIN_OCCURRENCES = 3
ANNUAL_DAYS = (350, 380)
ANNUAL_MIN_OCCURRENCES = 2


@dataclass(frozen=True)
class Recurring:
    """A recurring charge from one merchant.

    ``months`` ("YYYY-MM") and ``amounts`` are parallel and ascending: one entry
    per month. ``transactions`` is sorted by date and keeps every charge of
    those months, including repeated ones. In a month with several charges, the
    amount is the one closest to the typical amount of the merchant.
    """

    merchant: str
    category: str | None
    transactions: list[Transaction]
    cadence: Literal["monthly", "annual"]
    amounts: list[Decimal]
    months: list[str]


def find_recurring(transactions: list[Transaction]) -> list[Recurring]:
    """Return the recurring charges found, sorted by merchant."""
    by_merchant: dict[str, list[Transaction]] = defaultdict(list)
    for t in transactions:
        if t.amount > 0 and t.merchant is not None:
            by_merchant[t.merchant].append(t)

    found = []
    for merchant, charges in sorted(by_merchant.items()):
        charges.sort(key=lambda t: (t.date, t.id))
        months = [list(g) for _, g in groupby(charges, key=lambda t: _month(t))]

        cadence: Literal["monthly", "annual"] = "monthly"
        kept = _series(months, MONTHLY_DAYS, MONTHLY_GAP_DAYS, MONTHLY_MIN_OCCURRENCES)
        if not kept:
            cadence = "annual"
            kept = _series(months, ANNUAL_DAYS, None, ANNUAL_MIN_OCCURRENCES)
        if not kept:
            continue

        selected = [t for month in kept for t in month]
        typical = median_low(t.amount for t in selected)
        found.append(
            Recurring(
                merchant=merchant,
                category=selected[-1].category,
                transactions=selected,
                cadence=cadence,
                amounts=[min(m, key=lambda t: abs(t.amount - typical)).amount for m in kept],
                months=[_month(m[0]) for m in kept],
            )
        )
    return found


def _month(t: Transaction) -> str:
    return f"{t.date:%Y-%m}"


def _series(
    months: list[list[Transaction]],
    window: tuple[int, int],
    gap_window: tuple[int, int] | None,
    min_occurrences: int,
) -> list[list[Transaction]]:
    """Month groups that belong to a series of at least ``min_occurrences``."""

    def linked(a: list[Transaction], b: list[Transaction], limits: tuple[int, int]) -> bool:
        low, high = limits
        return any(low <= (y.date - x.date).days <= high for x in a for y in b)

    kept: list[list[Transaction]] = []
    run: list[list[Transaction]] = []
    gap_used = False
    for month in months:
        if run and linked(run[-1], month, window):
            run.append(month)
        elif run and gap_window and not gap_used and linked(run[-1], month, gap_window):
            run.append(month)
            gap_used = True
        else:
            if len(run) >= min_occurrences:
                kept += run
            run = [month]
            gap_used = False
    if len(run) >= min_occurrences:
        kept += run
    return kept
