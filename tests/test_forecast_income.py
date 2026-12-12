"""Forecast, recurring income and upcoming charges. No network."""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest

from bond.ingest.pipeline import load_files
from bond.insights import forecast, income, upcoming
from bond.privacy.pipeline import redact_transactions
from tests.helpers import monthly, tx

SYNTHETIC = Path(__file__).resolve().parents[1] / "data" / "synthetic"


@pytest.fixture(scope="module")
def txs():
    ingest = load_files(sorted(SYNTHETIC.glob("*.csv")))
    assert ingest.errors == []
    return redact_transactions(ingest.transactions, use_llm=False).transactions


def test_income_detects_biweekly_payroll(txs):
    sources = income.detect(txs)
    by_label = {s.label: s for s in sources}
    acme = by_label["Nomina Acme Sa"]
    assert acme.cadence == "quincenal"
    assert acme.typical_amount == Decimal("18500.00")
    assert acme.occurrences == 12
    assert acme.next_date == date(2026, 12, 15)
    assert by_label["Nomina Quincenal"].cadence == "quincenal"
    assert acme.explain


def test_income_freelance_is_irregular_and_single_deposits_ignored(txs):
    sources = income.detect(txs)
    free = next(s for s in sources if "Spei" in s.label)
    assert free.cadence == "irregular"
    assert free.next_date is None
    assert free.typical_amount in (Decimal("10400.00"),)
    assert all(s.occurrences >= 2 for s in sources)


def test_income_monthly_with_end_of_month_anchor():
    rows = [tx(f"2026-0{m}-{d}", -5000, "RENTA CLIENTE") for m, d in ((1, 31), (2, 28), (3, 31), (4, 30))]
    (src,) = income.detect(rows)
    assert src.cadence == "mensual"
    assert src.next_date == date(2026, 5, 31)


def test_upcoming_matches_synthetic(txs):
    found = upcoming.charges(txs, days=45)
    by_merchant = {c.merchant: c for c in found}
    today = max(t.date for t in txs)
    assert all(today < c.date <= date.fromordinal(today.toordinal() + 45) for c in found)
    assert [c.date for c in found] == sorted(c.date for c in found)
    alegra = by_merchant["Alegra"]
    assert alegra.is_leak and alegra.leak_id
    assert alegra.amount == Decimal("699.00")
    assert alegra.date == date(2026, 12, 6)
    assert alegra.explain
    assert all(c.is_leak == (c.leak_id is not None) for c in found)
    assert "Netflix" in by_merchant and by_merchant["Netflix"].date == date(2026, 12, 3)


def test_upcoming_skips_stale_and_frequent_and_respects_window():
    rows = monthly("Netflix", "streaming", ["199.00"] * 4, start="2026-01-10")
    assert upcoming.charges(rows, days=45, today=date(2026, 4, 12), leaks=[])[0].date == date(2026, 5, 10)
    assert upcoming.charges(rows, days=10, today=date(2026, 4, 12), leaks=[]) == []
    assert upcoming.charges(rows, days=45, today=date(2026, 9, 1), leaks=[]) == []
    with pytest.raises(ValueError):
        upcoming.charges(rows, days=0, leaks=[])


def test_holt_follows_linear_trend():
    result = forecast.monthly([100, 110, 120, 130, 140, 150])
    assert [p.forecast for p in result.points] == [Decimal("160.00"), Decimal("170.00"), Decimal("180.00")]
    assert all(p.low <= p.forecast <= p.high for p in result.points)
    assert "Holt" in result.explain
    with pytest.raises(ValueError):
        forecast.monthly([1, 2])


def test_holt_interval_widens_with_horizon():
    result = forecast.monthly([1000, 1080, 990, 1100, 1020, 1150, 1040, 1190], horizon=4)
    widths = [p.high - p.low for p in result.points]
    assert widths == sorted(widths) and widths[0] > 0


def test_holt_interval_backtest_contains_actual():
    noise = [12, -25, 30, -8, 18, -30, 5, 22, -14, 27, -20, 9, -28, 16, 3, -11, 24, -17, 29, -6]
    y = [1000 + 40 * i + n for i, n in enumerate(noise)]
    hits = 0
    cuts = range(8, len(y))
    for cut in cuts:
        p = forecast.monthly(y[:cut], horizon=1).points[0]
        hits += p.low <= Decimal(y[cut]) <= p.high
    assert hits / len(cuts) >= 0.8


def test_balance_adds_income_and_charges_and_marks_lowest(txs):
    today = max(t.date for t in txs)
    result = forecast.balance(Decimal("1000.00"), days=30, transactions=txs, today=today)
    assert len(result.days) == 30
    assert result.days[0].date == date(2026, 12, 1)
    paid = {d.date: d.income for d in result.days if d.income}
    assert paid[date(2026, 12, 15)] == Decimal("31000.00")
    assert result.lowest == min(result.days, key=lambda d: (d.balance, d.date))
    assert result.lowest.balance <= Decimal("1000.00")
    assert result.explain


def test_balance_without_income_goes_down():
    rows = monthly("Netflix", "streaming", ["200.00"] * 4, start="2026-01-10")
    result = forecast.balance(500, days=40, transactions=rows, today=date(2026, 4, 12), leaks=[])
    # 40 days from Apr 12 end on May 22: only the May 10 charge falls inside.
    assert result.lowest.date == date(2026, 5, 10)
    assert result.lowest.balance == Decimal("300.00")
