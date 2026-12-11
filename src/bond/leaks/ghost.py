"""Ghost subscriptions: optional services the user keeps paying every month.

A recurring charge (``bond.leaks.recurrence.Recurring``) is a candidate when:

* its cadence is ``monthly``,
* its category is optional (``bond.ingest.merchants.is_optional``: streaming,
  gym, software, delivery), and
* it shows up in at least ``MIN_MONTHS`` (3) months.

Frequent purchases are not subscriptions: when the merchant has 2+ charges in
more than half of the months (food delivery orders, app stores), it is
skipped. ``recurrence`` qualifies those as monthly on dates alone.

Confidence formula (rounded to 2 decimals)::

    confidence = min(0.95, 0.60
                           + 0.20 if another recurring charge has the same category
                           + 0.10 if the amount was the same in every observed month)

So one optional service with a stable price scores 0.70, two streaming
services with stable prices score 0.90 each, and a lone service whose price
changed scores 0.60.

Amounts: ``monthly_amount`` is the latest monthly amount; ``annual_amount`` is
``monthly_amount * 12``. ``evidence`` lists the ids of every charge in the
series. ``details`` is ``{"months": n, "same_category": [merchants...],
"category": category}``.

Nothing here logs: transactions carry descriptions, which must never reach a log.
"""

from __future__ import annotations

import hashlib
from decimal import Decimal

from bond.core.models import Leak, LeakKind
from bond.ingest.merchants import is_optional
from bond.leaks.recurrence import Recurring

__all__ = ["BASE_CONFIDENCE", "MAX_CONFIDENCE", "MIN_MONTHS", "detect_ghost"]

MIN_MONTHS = 3
BASE_CONFIDENCE = 0.60
SAME_CATEGORY_BONUS = 0.20
STABLE_AMOUNT_BONUS = 0.10
MAX_CONFIDENCE = 0.95

_CENT = Decimal("0.01")


def detect_ghost(recurring: list[Recurring]) -> list[Leak]:
    """Return one ``ghost_subscription`` leak per qualifying recurring charge.

    Output order follows ``recurring`` (``find_recurring`` sorts by merchant).
    """
    candidates = [r for r in recurring if _is_candidate(r)]
    leaks = []
    for rec in candidates:
        same_category = sorted(
            {o.merchant for o in recurring if o.merchant != rec.merchant and o.category == rec.category}
        )
        leaks.append(_build_leak(rec, same_category))
    return leaks


def _is_candidate(rec: Recurring) -> bool:
    return (
        rec.cadence == "monthly"
        and rec.category is not None
        and is_optional(rec.category)
        and len(rec.months) >= MIN_MONTHS
        and not _looks_like_purchases(rec)
    )


def _looks_like_purchases(rec: Recurring) -> bool:
    """True when most months have several charges (orders, not a plan)."""
    per_month: dict[str, int] = {}
    for t in rec.transactions:
        key = f"{t.date:%Y-%m}"
        per_month[key] = per_month.get(key, 0) + 1
    busy = sum(1 for n in per_month.values() if n >= 2)
    return busy * 2 > len(per_month)


def _confidence(rec: Recurring, same_category: list[str]) -> float:
    score = BASE_CONFIDENCE
    if same_category:
        score += SAME_CATEGORY_BONUS
    if len(set(rec.amounts)) == 1:
        score += STABLE_AMOUNT_BONUS
    return round(min(score, MAX_CONFIDENCE), 2)


def _build_leak(rec: Recurring, same_category: list[str]) -> Leak:
    monthly = Decimal(rec.amounts[-1]).quantize(_CENT)
    n = len(rec.months)
    evidence = [t.id for t in rec.transactions]
    return Leak(
        id=_leak_id(rec.merchant, evidence),
        kind=LeakKind.ghost_subscription,
        merchant=rec.merchant,
        monthly_amount=monthly,
        annual_amount=(monthly * 12).quantize(_CENT),
        confidence=_confidence(rec, same_category),
        evidence=evidence,
        summary=f"Pagas {_money(monthly)} al mes por {rec.merchant} desde hace {n} meses",
        details={"months": n, "same_category": same_category, "category": rec.category},
    )


def _leak_id(merchant: str, evidence: list[str]) -> str:
    """Deterministic: same merchant and same charges give the same id."""
    key = "|".join([LeakKind.ghost_subscription.value, merchant, *evidence])
    return hashlib.sha1(key.encode("utf-8")).hexdigest()[:16]


def _money(amount: Decimal) -> str:
    return f"${amount:,.2f}"
