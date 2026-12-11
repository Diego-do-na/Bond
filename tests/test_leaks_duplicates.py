from decimal import Decimal

from bond.leaks.duplicates import detect_duplicates
from bond.leaks.recurrence import find_recurring
from tests.helpers import monthly, tx


def test_same_merchant_amount_within_3_days():
    txs = [tx("2026-10-03", 499, "TELCEL", "Telcel", "telecom"), tx("2026-10-03", 499, "TELCEL PAGO", "Telcel", "telecom")]
    leaks = detect_duplicates(txs, find_recurring(txs))
    assert len(leaks) == 1
    d = leaks[0]
    assert d.kind.value == "duplicate_charge" and set(d.evidence) == {txs[0].id, txs[1].id}
    assert d.monthly_amount == d.annual_amount == Decimal("499.00")
    assert d.details["rule"] == 1 and d.confidence >= 0.9


def test_recurring_twice_in_same_month_rule_2():
    txs = monthly("Telcel", "telecom", [499, 499, 499, 499])
    txs.append(tx("2026-09-20", 499, "TELCEL", "Telcel", "telecom", source="2026-09.csv"))
    leaks = detect_duplicates(txs, find_recurring(txs))
    assert len(leaks) == 1 and leaks[0].details["rule"] in (1, 2)


def test_no_false_positive_on_different_amounts_or_far_dates():
    txs = [tx("2026-10-03", 499, "TELCEL", "Telcel", "telecom"), tx("2026-10-20", 499, "TELCEL", "Telcel", "telecom"),
           tx("2026-10-03", 120, "OXXO", None, "other"), tx("2026-10-04", 125, "OXXO", None, "other")]
    assert detect_duplicates(txs, find_recurring(txs)) == []


def test_pair_is_reported_once_and_extra_repeats_add_leaks():
    txs = monthly("Telcel", "telecom", [499, 499, 499])
    txs.append(tx("2026-08-06", 499, "TELCEL", "Telcel", "telecom", source="2026-08.csv"))
    txs.append(tx("2026-08-25", 499, "TELCEL", "Telcel", "telecom", source="2026-08.csv"))
    leaks = detect_duplicates(txs, find_recurring(txs))
    assert [d.details["rule"] for d in leaks] == [1, 2]
    assert leaks[0].summary == "Cobro doble de Telcel el 2026-08-06"


def test_unknown_merchant_matches_by_description_and_same_id_is_ignored():
    a, b = tx("2026-10-03", 120, "FARMACIA X"), tx("2026-10-06", 120, "FARMACIA X")
    leaks = detect_duplicates([a, a, b], [])
    assert len(leaks) == 1 and leaks[0].merchant == "FARMACIA X" and leaks[0].evidence == [a.id, b.id]


def test_frequent_merchant_is_not_flagged_by_rule_2():
    txs = monthly("Rappi", "delivery", [150, 150, 150]) + monthly("Rappi", "delivery", [150, 150, 150], start="2026-06-20")
    assert detect_duplicates(txs, find_recurring(txs)) == []
