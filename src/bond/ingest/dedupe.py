"""Deduplicate transactions across overlapping statement files.

Exact rule (``leaks.duplicates`` depends on this contract):

1. **Exact duplicate.** If a transaction has the same ``(id, raw_hash)`` as an
   earlier transaction, it is dropped (the exact same statement line imported
   twice).
2. **Same-file duplicate charges are preserved.** Two rows in the same
   ``source`` with the same ``(date, amount, description)`` are both kept as
   long as their ``raw_hash`` differs (for example, different running balance
   or reference). A per-source occurrence counter assigns each repeat an
   ordinal ``1, 2, ...`` within its ``source``.
3. **Cross-file overlap is removed.** Across different ``source`` files, two
   transactions with the same ``(date, amount, description, occurrence)`` key
   represent the same movement appearing in overlapping statements; only the
   first one seen is kept and the rest are dropped.

Because legitimate duplicate charges within a single file get distinct
occurrence numbers (1 and 2), they survive ``dedupe`` and are later detected
by ``bond.leaks.duplicates``. If an overlapping file also contains both
charges, its occurrences 1 and 2 match the already-seen keys and are dropped.

Nothing here logs: transactions carry descriptions, which must never reach a
log.
"""
from __future__ import annotations

from collections import defaultdict
from datetime import date
from decimal import Decimal

from bond.core.models import Transaction

__all__ = ["dedupe"]


def dedupe(transactions: list[Transaction]) -> tuple[list[Transaction], int]:
    """Remove duplicate transactions while preserving real duplicate charges.

    Returns ``(kept_transactions, dropped_count)`` preserving input order.
    """
    seen_exact: set[tuple[str, str]] = set()
    seen_cross_file: set[tuple[date, Decimal, str, int]] = set()
    per_source_count: dict[tuple[str, date, Decimal, str], int] = defaultdict(int)

    kept: list[Transaction] = []
    dropped = 0

    for tx in transactions:
        exact_key = (tx.id, tx.raw_hash)
        if exact_key in seen_exact:
            dropped += 1
            continue

        source_key = (tx.source, tx.date, tx.amount, tx.description)
        occurrence = per_source_count[source_key] + 1
        cross_key = (tx.date, tx.amount, tx.description, occurrence)

        if cross_key in seen_cross_file:
            dropped += 1
            continue

        seen_exact.add(exact_key)
        per_source_count[source_key] = occurrence
        seen_cross_file.add(cross_key)
        kept.append(tx)

    return kept, dropped
