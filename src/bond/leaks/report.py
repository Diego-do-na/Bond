"""Assemble ranked leak reports from redacted transactions.

Orchestrates the full leak-detection pipeline:

1. ``find_recurring`` groups monthly and annual recurring charges.
2. Detectors run over the transactions and recurring series:
   ``detect_ghost``, ``detect_price_increase``, ``detect_duplicates``,
   and ``detect_fees``.
3. Each leak receives a stable 12-character id:
   ``sha1(f"{kind}|{merchant}|{since}")[:12]``.
4. ``compute_totals`` calculates non-double-counted monthly and annual savings
   (marking any ``price_increase`` superseded by a ``ghost_subscription``).
5. ``rank`` orders leaks by ``annual_amount`` descending, then ``confidence``
   descending.

Nothing here logs transaction descriptions.
"""

from __future__ import annotations

import hashlib
from datetime import date

from bond.core.models import Leak, Report, Transaction
from bond.leaks.duplicates import detect_duplicates
from bond.leaks.fees import detect_fees
from bond.leaks.ghost import detect_ghost
from bond.leaks.price_increase import detect_price_increase
from bond.leaks.recurrence import find_recurring
from bond.leaks.savings import compute_totals, rank

__all__ = ["build_report", "detect_all"]


def detect_all(transactions: list[Transaction]) -> list[Leak]:
    """Run every leak detector and return leaks with stable 12-char ids.

    Intended both for ``build_report`` and for agents calling leak detection
    directly.
    """
    if not transactions:
        return []

    recurring = find_recurring(transactions)
    raw_leaks: list[Leak] = [
        *detect_ghost(recurring),
        *detect_price_increase(recurring),
        *detect_duplicates(transactions, recurring),
        *detect_fees(transactions),
    ]

    tx_by_id = {tx.id: tx for tx in transactions}
    return [_with_stable_id(leak, tx_by_id) for leak in raw_leaks]


def build_report(run_id: str, transactions: list[Transaction]) -> Report:
    """Detect all leaks, compute totals without double counting, and rank them.

    ``period_start`` and ``period_end`` come from the min and max dates of
    ``transactions``. When ``transactions`` is empty, both default to today and
    totals are zero.
    """
    leaks = detect_all(transactions)
    totals = compute_totals(leaks)
    ranked = rank(leaks)

    if transactions:
        period_start = min(tx.date for tx in transactions)
        period_end = max(tx.date for tx in transactions)
    else:
        today = date.today()
        period_start = today
        period_end = today

    return Report(
        run_id=run_id,
        period_start=period_start,
        period_end=period_end,
        leaks=ranked,
        total_monthly=totals.monthly,
        total_annual=totals.annual,
        transactions_count=len(transactions),
    )


def _leak_since(leak: Leak, tx_by_id: dict[str, Transaction]) -> str:
    """Extract a stable ISO date anchor for ``leak``."""
    since = leak.details.get("since")
    if isinstance(since, str) and since:
        return since

    dates = leak.details.get("dates")
    if isinstance(dates, list) and dates:
        last = dates[-1]
        if isinstance(last, str) and last:
            return last

    evidence_dates = [tx_by_id[tid].date for tid in leak.evidence if tid in tx_by_id]
    if evidence_dates:
        return min(evidence_dates).isoformat()

    return ""


def _stable_id(leak: Leak, since: str) -> str:
    key = f"{leak.kind.value}|{leak.merchant}|{since}"
    return hashlib.sha1(key.encode("utf-8")).hexdigest()[:12]


def _with_stable_id(leak: Leak, tx_by_id: dict[str, Transaction]) -> Leak:
    since = _leak_since(leak, tx_by_id)
    return leak.model_copy(
        update={
            "id": _stable_id(leak, since),
            "details": dict(leak.details),
        }
    )
