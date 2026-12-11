"""Savings totals and ranking for detected leaks, without double counting.

Double counting rule (the UI explains it to the user):

* When the same merchant has a ``ghost_subscription`` and a ``price_increase``,
  cancelling the subscription already saves the whole new price, increase
  included. The ghost leak counts in full and the price increase adds nothing:
  it is left out of every total and gets ``details["superseded_by"]`` set to the
  id of the ghost leak. It stays in the list so it can still be shown.
* A ``duplicate_charge`` is money lost once. Its amount is added a single time
  to the annual total, never multiplied by 12. It also adds that amount once to
  the monthly total.

Every other leak adds its own ``monthly_amount`` and ``annual_amount`` as the
detector reported them; nothing is annualized here.

Nothing here logs.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

from bond.core.models import Leak, LeakKind

__all__ = ["Totals", "compute_totals", "rank"]

_ZERO = Decimal("0.00")


@dataclass(frozen=True)
class Totals:
    """``by_kind`` maps a ``LeakKind`` value to its annual amount.

    Only kinds with at least one counted leak appear, and the values add up to
    ``annual``.
    """

    monthly: Decimal
    annual: Decimal
    by_kind: dict[str, Decimal]


def compute_totals(leaks: list[Leak]) -> Totals:
    """Add up the savings, applying the double counting rule of this module.

    Updates ``details["superseded_by"]`` on the given leaks: set on each price
    increase covered by a ghost subscription, removed from any other leak.
    """
    ghosts = {leak.merchant: leak.id for leak in leaks if leak.kind == LeakKind.ghost_subscription}
    monthly = annual = _ZERO
    by_kind: dict[str, Decimal] = {}
    for leak in leaks:
        if leak.kind == LeakKind.price_increase and leak.merchant in ghosts:
            leak.details["superseded_by"] = ghosts[leak.merchant]
            continue
        leak.details.pop("superseded_by", None)
        monthly += leak.monthly_amount
        annual += leak.annual_amount
        by_kind[leak.kind.value] = by_kind.get(leak.kind.value, _ZERO) + leak.annual_amount
    return Totals(monthly=monthly, annual=annual, by_kind=by_kind)


def rank(leaks: list[Leak]) -> list[Leak]:
    """Return a new list: highest annual amount first, then highest confidence.

    Full ties keep their input order. Superseded leaks are not removed.
    """
    return sorted(leaks, key=lambda leak: (-leak.annual_amount, -leak.confidence))
