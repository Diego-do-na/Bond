"""Tests for bond.ingest.dedupe."""
from datetime import date
from decimal import Decimal

from bond.core.models import Transaction
from bond.ingest.dedupe import dedupe


def _tx(
    *,
    when: date = date(2026, 10, 20),
    amount: str = "499.00",
    description: str = "TELCEL PLAN POSTPAGO",
    source: str = "2026-10.csv",
    raw: str | None = None,
    merchant: str | None = "Telcel",
    category: str | None = "telecom",
) -> Transaction:
    dec = Decimal(amount)
    raw_line = raw if raw is not None else f"{when.isoformat()},{description},{amount}"
    return Transaction(
        id=Transaction.make_id(when, dec, description, source),
        date=when,
        amount=dec,
        description=description,
        merchant=merchant,
        category=category,
        source=source,
        raw_hash=Transaction.hash_raw(raw_line),
    )


def test_cross_file_overlap_is_removed():
    tx_a = _tx(source="2026-06.csv", raw="05/06/2026,NETFLIX.COM,219.00,,10000.00", amount="219.00", description="NETFLIX.COM")
    tx_b = _tx(source="2026-06-overlap.csv", raw="05/06/2026,NETFLIX.COM,219.00,,10000.00", amount="219.00", description="NETFLIX.COM")

    kept, dropped = dedupe([tx_a, tx_b])

    assert dropped == 1
    assert len(kept) == 1
    assert kept[0].source == "2026-06.csv"


def test_same_file_real_duplicate_charge_is_preserved():
    # Two identical charges on the same day in the same file with different running balances.
    tx_1 = _tx(source="2026-10.csv", raw="20/10/2026,TELCEL PLAN POSTPAGO,499.00,,90671.00")
    tx_2 = _tx(source="2026-10.csv", raw="20/10/2026,TELCEL PLAN POSTPAGO,499.00,,90172.00")

    kept, dropped = dedupe([tx_1, tx_2])

    assert dropped == 0
    assert len(kept) == 2
    assert [t.raw_hash for t in kept] == [tx_1.raw_hash, tx_2.raw_hash]


def test_exact_duplicate_same_id_and_raw_hash_is_dropped():
    tx = _tx(source="2026-10.csv", raw="20/10/2026,TELCEL PLAN POSTPAGO,499.00,,90671.00")

    kept, dropped = dedupe([tx, tx])

    assert dropped == 1
    assert len(kept) == 1


def test_overlapping_files_with_real_duplicate_keeps_two_and_drops_overlap():
    # File A has a real duplicate charge (2 occurrences); File B overlaps and has the same 2.
    a1 = _tx(source="a.csv", raw="20/10/2026,TELCEL,499.00,,90671.00", description="TELCEL")
    a2 = _tx(source="a.csv", raw="20/10/2026,TELCEL,499.00,,90172.00", description="TELCEL")
    b1 = _tx(source="b.csv", raw="20/10/2026,TELCEL,499.00,,90671.00", description="TELCEL")
    b2 = _tx(source="b.csv", raw="20/10/2026,TELCEL,499.00,,90172.00", description="TELCEL")

    kept, dropped = dedupe([a1, a2, b1, b2])

    assert dropped == 2
    assert len(kept) == 2
    assert all(t.source == "a.csv" for t in kept)


def test_empty_input():
    kept, dropped = dedupe([])
    assert kept == []
    assert dropped == 0
