"""Sustained price increases in monthly recurring charges.

Method, for each ``Recurring`` with ``cadence == "monthly"`` and at least
``MIN_OCCURRENCES`` (4) months:

1. **New price**: the latest monthly amount. The *new run* is the trailing run
   of months whose amount is within ``SAME_PRICE_TOLERANCE`` (1 %) of it.
2. **Old price**: the median (``median_low``) of the ``k`` monthly amounts
   before the new run.
3. It is a leak when the new run lasts at least ``MIN_NEW_PERIODS`` (2)
   months and ``new >= old * 1.05`` (``MIN_INCREASE_PCT``).

Frequent purchases are skipped: when the merchant has 2+ charges in more than
half of its months (fuel, groceries), its "monthly amount" is just one
purchase and its changes are not a price increase.

A one-month spike (``115 115 115 129 115 115``) is not an increase: the
trailing run is back at 115 and the median of the earlier months is 115.
Gradual steps (``100 105 110 120 120``) compare the latest price with the
median of everything before it (105 here).

Leak fields:

* ``monthly_amount`` = new - old; ``annual_amount`` = that difference x 12.
* ``confidence`` = 0.70, or 0.90 when the new price held for 3+ months.
* ``details`` = ``{"old_price": "115.00", "new_price": "129.00", "since":
  "2026-09-05", "pct": 12.17, "category": "streaming"}``. Prices are strings
  so the dict survives a JSON round trip unchanged; ``since`` is the ISO date
  of the first charge at the new price.
* ``evidence`` = ids of every charge in the series (before and after).
* ``summary`` = "Spotify subió de $115.00 a $129.00 desde septiembre de 2026".

Nothing here logs: transactions carry descriptions, which must never reach a log.
"""

from __future__ import annotations

import hashlib
from decimal import Decimal
from statistics import median_low

from bond.core.models import Leak, LeakKind, Transaction
from bond.leaks.recurrence import Recurring

__all__ = [
    "MIN_INCREASE_PCT",
    "MIN_NEW_PERIODS",
    "MIN_OCCURRENCES",
    "detect_price_increase",
]

MIN_OCCURRENCES = 4
MIN_NEW_PERIODS = 2
MIN_INCREASE_PCT = Decimal(5)
SAME_PRICE_TOLERANCE = Decimal("0.01")
BASE_CONFIDENCE = 0.70
LONG_RUN_CONFIDENCE = 0.90
LONG_RUN_PERIODS = 3

_CENT = Decimal("0.01")
_MONTHS_ES = (
    "enero", "febrero", "marzo", "abril", "mayo", "junio",
    "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre",
)


def detect_price_increase(recurring: list[Recurring]) -> list[Leak]:
    """Return one ``price_increase`` leak per recurring charge whose price rose and stayed."""
    leaks = []
    for rec in recurring:
        leak = _check(rec)
        if leak is not None:
            leaks.append(leak)
    return leaks


def _check(rec: Recurring) -> Leak | None:
    if rec.cadence != "monthly" or len(rec.amounts) < MIN_OCCURRENCES or _looks_like_purchases(rec):
        return None
    amounts = [Decimal(a) for a in rec.amounts]
    new_price = amounts[-1]
    run = _trailing_run(amounts, new_price)
    old_amounts = amounts[: len(amounts) - run]
    if run < MIN_NEW_PERIODS or not old_amounts:
        return None
    old_price = Decimal(median_low(old_amounts))
    if old_price <= 0 or new_price * 100 < old_price * (100 + MIN_INCREASE_PCT):
        return None

    first_new_month = rec.months[len(amounts) - run]
    since = _first_charge_in(rec.transactions, first_new_month, new_price)
    old_q, new_q = old_price.quantize(_CENT), new_price.quantize(_CENT)
    diff = (new_q - old_q).quantize(_CENT)
    pct = float(((new_price - old_price) / old_price * 100).quantize(_CENT))
    evidence = [t.id for t in rec.transactions]
    return Leak(
        id=_leak_id(rec.merchant, since.isoformat()),
        kind=LeakKind.price_increase,
        merchant=rec.merchant,
        monthly_amount=diff,
        annual_amount=(diff * 12).quantize(_CENT),
        confidence=LONG_RUN_CONFIDENCE if run >= LONG_RUN_PERIODS else BASE_CONFIDENCE,
        evidence=evidence,
        summary=(
            f"{rec.merchant} subió de {_money(old_q)} a {_money(new_q)} "
            f"desde {_MONTHS_ES[since.month - 1]} de {since.year}"
        ),
        details={
            "old_price": str(old_q),
            "new_price": str(new_q),
            "since": since.isoformat(),
            "pct": pct,
            "category": rec.category,
        },
    )


def _looks_like_purchases(rec: Recurring) -> bool:
    """True when most months have several charges (fuel, groceries), not a plan.

    Same rule as ``ghost._looks_like_purchases``: their "monthly amount" is
    just the purchase closest to the typical one, so its changes mean nothing.
    """
    per_month: dict[str, int] = {}
    for t in rec.transactions:
        key = f"{t.date:%Y-%m}"
        per_month[key] = per_month.get(key, 0) + 1
    busy = sum(1 for n in per_month.values() if n >= 2)
    return busy * 2 > len(per_month)


def _same_price(a: Decimal, b: Decimal) -> bool:
    return abs(a - b) <= abs(b) * SAME_PRICE_TOLERANCE


def _trailing_run(amounts: list[Decimal], price: Decimal) -> int:
    run = 0
    for amount in reversed(amounts):
        if not _same_price(amount, price):
            break
        run += 1
    return run


def _first_charge_in(transactions: list[Transaction], month: str, price: Decimal):
    """Date of the first charge at the new price in ``month`` (falls back to the month's first)."""
    in_month = [t for t in transactions if f"{t.date:%Y-%m}" == month]
    at_price = [t for t in in_month if _same_price(Decimal(t.amount), price)]
    return min(t.date for t in (at_price or in_month))


def _leak_id(merchant: str, since: str) -> str:
    """Deterministic: same merchant and same start date give the same id."""
    key = f"{LeakKind.price_increase.value}|{merchant}|{since}"
    return hashlib.sha1(key.encode("utf-8")).hexdigest()[:16]


def _money(amount: Decimal) -> str:
    return f"${amount:,.2f}"
