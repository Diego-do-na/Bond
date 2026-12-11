"""Free trials that converted into a full charge (``free_trial_converted``).

A trial is a charge of ``$0`` to ``$10`` (``TRIAL_MAX``) from a merchant whose
category is optional (``bond.ingest.merchants.is_optional``). It converted when
the same merchant has a charge above ``TRIAL_MAX`` that is also larger than the
trial, ``MIN_DAYS`` to ``MAX_DAYS`` (6 to 31) days after it. Only the merchant's
first charge can be the trial, and a merchant yields at most one leak.

Amounts: ``monthly_amount`` is the full charge that followed the trial and
``annual_amount`` is ``monthly_amount * 12``. Confidence is always ``0.85``.
``evidence`` lists the trial charge, the conversion and every later charge of
the merchant. ``details`` is ``{"since", "trial_amount", "trial_date",
"converted_date", "days_to_convert", "category"}`` (amounts as strings, dates in
ISO format).

Nothing here logs: transactions carry descriptions, which must never reach a log.
"""

from __future__ import annotations

import hashlib
from collections import defaultdict
from decimal import Decimal

from bond.core.models import Leak, LeakKind, Transaction
from bond.ingest.merchants import is_optional

__all__ = ["CONFIDENCE", "MAX_DAYS", "MIN_DAYS", "TRIAL_MAX", "detect_free_trials"]

TRIAL_MAX = Decimal("10.00")
MIN_DAYS = 6
MAX_DAYS = 31
CONFIDENCE = 0.85

_CENT = Decimal("0.01")


def detect_free_trials(transactions: list[Transaction]) -> list[Leak]:
    """Return one ``free_trial_converted`` leak per merchant, sorted by merchant."""
    by_merchant: dict[str, list[Transaction]] = defaultdict(list)
    for t in transactions:
        if t.merchant is not None and t.amount >= 0 and t.category is not None and is_optional(t.category):
            by_merchant[t.merchant].append(t)

    leaks = []
    for merchant in sorted(by_merchant):
        charges = sorted(by_merchant[merchant], key=lambda t: (t.date, t.id))
        trial = charges[0]
        if trial.amount > TRIAL_MAX:
            continue
        converted = next(
            (
                t
                for t in charges[1:]
                if t.amount > TRIAL_MAX
                and t.amount > trial.amount
                and MIN_DAYS <= (t.date - trial.date).days <= MAX_DAYS
            ),
            None,
        )
        if converted is not None:
            leaks.append(_build_leak(merchant, trial, converted, charges))
    return leaks


def _build_leak(merchant: str, trial: Transaction, converted: Transaction, charges: list[Transaction]) -> Leak:
    monthly = Decimal(converted.amount).quantize(_CENT)
    evidence = [trial.id, converted.id, *[t.id for t in charges if t.date > converted.date]]
    days = (converted.date - trial.date).days
    since = trial.date.isoformat()
    return Leak(
        id=_leak_id(merchant, since),
        kind=LeakKind.free_trial_converted,
        merchant=merchant,
        monthly_amount=monthly,
        annual_amount=(monthly * 12).quantize(_CENT),
        confidence=CONFIDENCE,
        evidence=evidence,
        summary=(
            f"Tu prueba de {merchant} se convirtió en un cargo de {_money(monthly)} al mes "
            f"{days} días después"
        ),
        details={
            "since": since,
            "trial_amount": str(Decimal(trial.amount).quantize(_CENT)),
            "trial_date": since,
            "converted_date": converted.date.isoformat(),
            "days_to_convert": days,
            "category": converted.category,
        },
    )


def _leak_id(merchant: str, since: str) -> str:
    """Same formula as ``bond.leaks.report``: ``sha1(kind|merchant|since)[:12]``."""
    key = f"{LeakKind.free_trial_converted.value}|{merchant}|{since}"
    return hashlib.sha1(key.encode("utf-8")).hexdigest()[:12]


def _money(amount: Decimal) -> str:
    return f"${amount:,.2f}"
