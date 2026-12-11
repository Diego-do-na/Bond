"""Overlapping services (``overlapping_service``).

Two or more active recurring charges (``bond.leaks.recurrence.Recurring``,
monthly) that sit in the same overlap group do the same job, so the cheapest
one is the leak. Groups (``GROUPS``):

* ``music``: Spotify, Apple Music, YouTube Music, Deezer, Tidal, Amazon Music.
* ``video``: only services that share a catalog or bundle (HBO Max with Max,
  Disney+ with Star+). Netflix, Disney+ and HBO Max together are different
  catalogs, not an overlap.
* ``cloud``: iCloud, Dropbox, Google One, OneDrive.

A series is active when its last charge is at most ``ACTIVE_DAYS`` (45) days
before the latest transaction date in ``recurring``. The cheapest is the lowest
latest monthly amount; ties go to the service that started later (the one added
on top), then to the name.

Amounts: ``monthly_amount`` is the cheapest service's latest amount and
``annual_amount`` is ``monthly_amount * 12``. Confidence is always ``0.75``.
``evidence`` lists the charges of the cheapest service. ``details`` is
``{"since", "category", "overlaps_with": [merchants...]}``.

Totals: if the same merchant is already a ``ghost_subscription``, the auditor
leaves the overlap out of the totals (see ``bond.agents.auditor``).

Nothing here logs: transactions carry descriptions, which must never reach a log.
"""

from __future__ import annotations

import hashlib
from datetime import timedelta
from decimal import Decimal

from bond.core.models import Leak, LeakKind
from bond.leaks.recurrence import Recurring

__all__ = ["ACTIVE_DAYS", "CONFIDENCE", "GROUPS", "detect_overlaps"]

CONFIDENCE = 0.75
ACTIVE_DAYS = 45

# (subcategory, group name) -> merchants (canonical names from bond.ingest.merchants)
GROUPS: dict[tuple[str, str], frozenset[str]] = {
    ("music", "music"): frozenset(
        {"Spotify", "Apple Music", "YouTube Music", "Deezer", "Tidal", "Amazon Music"}
    ),
    ("video", "hbo"): frozenset({"HBO Max", "Max"}),
    ("video", "disney"): frozenset({"Disney+", "Star+"}),
    ("cloud", "cloud"): frozenset({"iCloud", "Dropbox", "Google One", "OneDrive"}),
}

_CENT = Decimal("0.01")


def detect_overlaps(recurring: list[Recurring]) -> list[Leak]:
    """Return one ``overlapping_service`` leak per group with 2+ active services."""
    monthly = [r for r in recurring if r.cadence == "monthly"]
    if not monthly:
        return []
    latest = max(r.transactions[-1].date for r in monthly)
    cutoff = latest - timedelta(days=ACTIVE_DAYS)

    leaks = []
    for (category, _), merchants in GROUPS.items():
        active = [r for r in monthly if r.merchant in merchants and r.transactions[-1].date >= cutoff]
        if len(active) < 2:
            continue
        cheapest = min(
            active,
            key=lambda r: (r.amounts[-1], -r.transactions[0].date.toordinal(), r.merchant),
        )
        names = [r.merchant for r in sorted(active, key=lambda r: (r.transactions[0].date, r.merchant))]
        leaks.append(_build_leak(cheapest, category, names))
    return sorted(leaks, key=lambda leak: leak.merchant)


def _build_leak(rec: Recurring, category: str, names: list[str]) -> Leak:
    amount = Decimal(rec.amounts[-1]).quantize(_CENT)
    others = [n for n in names if n != rec.merchant]
    since = rec.transactions[0].date.isoformat()
    return Leak(
        id=_leak_id(rec.merchant, since),
        kind=LeakKind.overlapping_service,
        merchant=rec.merchant,
        monthly_amount=amount,
        annual_amount=(amount * 12).quantize(_CENT),
        confidence=CONFIDENCE,
        evidence=[t.id for t in rec.transactions],
        summary=(
            f"Pagas {', '.join(others)} y {rec.merchant}; "
            f"{rec.merchant} ({_money(amount)} al mes) es el más barato de los que se repiten"
        ),
        details={"since": since, "category": category, "overlaps_with": names},
    )


def _leak_id(merchant: str, since: str) -> str:
    """Same formula as ``bond.leaks.report``: ``sha1(kind|merchant|since)[:12]``."""
    key = f"{LeakKind.overlapping_service.value}|{merchant}|{since}"
    return hashlib.sha1(key.encode("utf-8")).hexdigest()[:12]


def _money(amount: Decimal) -> str:
    return f"${amount:,.2f}"
