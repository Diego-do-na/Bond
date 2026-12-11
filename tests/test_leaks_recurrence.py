from bond.leaks.recurrence import find_recurring
from tests.helpers import monthly, tx


def test_monthly_recurring_detected():
    txs = monthly("Netflix", "streaming", [219, 219, 219, 219])
    rec = find_recurring(txs)
    assert len(rec) == 1
    r = rec[0]
    assert r.merchant == "Netflix" and r.cadence == "monthly" and len(r.months) == 4


def test_two_occurrences_are_not_recurring():
    assert find_recurring(monthly("Netflix", "streaming", [219, 219])) == []


def test_tolerates_one_gap_month():
    txs = monthly("Spotify", "streaming", [115, 115, 115, 115, 115])
    del txs[2]
    rec = find_recurring(txs)
    assert len(rec) == 1 and len(rec[0].months) == 4


def test_abonos_and_unknown_merchant_ignored():
    txs = monthly("Nomina", "payroll", [-8500, -8500, -8500])
    txs += [tx("2026-06-01", 50, "VARIOS"), tx("2026-07-01", 50, "VARIOS"), tx("2026-08-01", 50, "VARIOS")]
    assert find_recurring(txs) == []


def test_double_charge_same_month_kept_in_transactions():
    txs = monthly("Telcel", "telecom", [499, 499, 499, 499])
    dup = tx(txs[3].date.isoformat(), 499, "TELCEL", "Telcel", "telecom", source=txs[3].source + "x")
    rec = find_recurring(txs + [dup])
    assert len(rec) == 1 and len(rec[0].months) == 4 and len(rec[0].transactions) == 5
