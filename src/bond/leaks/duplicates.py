"""Duplicate charges: the same amount billed twice by the same merchant.

Only charges (``amount > 0``) are considered, and only pairs of transactions
with different ids and exactly the same amount. Two rules, in this order:

1. Same merchant (or same description when the merchant is unknown), at most
   ``WINDOW_DAYS`` (3) calendar days apart. Confidence 0.9.
2. A recurring merchant (``bond.leaks.recurrence.Recurring``) that bills twice
   in the same calendar month, however far apart. Confidence 0.75. Merchants
   with 2+ charges in more than half of their months are skipped: those are
   frequent purchases or plans billed several times a month.

A pair is reported once. The earliest charge is the original and each repeat is
one leak against it, so three equal charges give two leaks. A charge reported
as a repeat by rule 1 is not looked at again by rule 2.

Relation with ``ingest.dedupe``: dedupe runs first and drops rows that share an
``id``, that is, the same movement imported twice. This module works on what is
left and never pairs a transaction with itself. The ``id`` includes ``source``,
so the same movement read from two overlapping files keeps two ids and shows up
here as a duplicate unless ingest removes it.

Amounts: ``monthly_amount`` and ``annual_amount`` are both the repeated amount,
because it is money lost once and is not annualized. ``evidence`` holds the two
ids, original first. ``details`` is ``{"dates": [first, repeat], "rule": 1 | 2,
"category": category}``.

Nothing here logs: transactions carry descriptions, which must never reach a log.
"""

from __future__ import annotations

import hashlib
from collections import defaultdict
from collections.abc import Hashable, Iterable
from decimal import Decimal

from bond.core.models import Leak, LeakKind, Transaction
from bond.leaks.recurrence import Recurring

__all__ = ["RULE_CONFIDENCE", "WINDOW_DAYS", "detect_duplicates"]

WINDOW_DAYS = 3
RULE_CONFIDENCE = {1: 0.9, 2: 0.75}


def detect_duplicates(transactions: list[Transaction], recurring: list[Recurring]) -> list[Leak]:
    """Return one ``duplicate_charge`` leak per repeated charge.

    Sorted by the date of the repeat, then by merchant.
    """
    found: list[tuple[Transaction, Transaction, int]] = []

    # Rule 1: close in time.
    for charges in _group(transactions, lambda t: (t.merchant is None, _name(t), t.amount)):
        original = charges[0]
        for t in charges[1:]:
            if (t.date - original.date).days <= WINDOW_DAYS:
                found.append((original, t, 1))
            else:
                original = t

    # Rule 2: same calendar month of a recurring merchant.
    repeated = {t.id for _, t, _ in found}
    for rec in recurring:
        if _bills_often(rec):
            continue
        rest = [t for t in rec.transactions if t.id not in repeated]
        for charges in _group(rest, lambda t: (t.date.year, t.date.month, t.amount)):
            found += [(charges[0], t, 2) for t in charges[1:]]

    found.sort(key=lambda p: (p[1].date, _name(p[1]), p[1].id))
    return [_build_leak(first, repeat, rule) for first, repeat, rule in found]


def _group(transactions: Iterable[Transaction], key) -> list[list[Transaction]]:
    """Charges sharing ``key``, each group sorted by date and unique by id."""
    groups: dict[Hashable, dict[str, Transaction]] = defaultdict(dict)
    for t in sorted(transactions, key=lambda t: (t.date, t.id)):
        if t.amount > 0:
            groups[key(t)][t.id] = t
    return [list(g.values()) for g in groups.values()]


def _name(t: Transaction) -> str:
    return t.description if t.merchant is None else t.merchant


def _bills_often(rec: Recurring) -> bool:
    """True when most months have several charges."""
    per_month: dict[tuple[int, int], int] = defaultdict(int)
    for t in rec.transactions:
        per_month[t.date.year, t.date.month] += 1
    busy = sum(1 for n in per_month.values() if n >= 2)
    return busy * 2 > len(per_month)


def _build_leak(first: Transaction, repeat: Transaction, rule: int) -> Leak:
    merchant = _name(repeat)
    amount = Decimal(repeat.amount)
    key = "|".join([LeakKind.duplicate_charge.value, first.id, repeat.id])
    return Leak(
        id=hashlib.sha1(key.encode("utf-8")).hexdigest()[:16],
        kind=LeakKind.duplicate_charge,
        merchant=merchant,
        monthly_amount=amount,
        annual_amount=amount,
        confidence=RULE_CONFIDENCE[rule],
        evidence=[first.id, repeat.id],
        summary=f"Cobro doble de {merchant} el {repeat.date.isoformat()}",
        details={
            "dates": [first.date.isoformat(), repeat.date.isoformat()],
            "rule": rule,
            "category": repeat.category,
        },
    )
