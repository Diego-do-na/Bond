"""Robust anomalies and regime changes (synthetic data, no network)."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

import pytest

from bond.core.models import Transaction
from bond.insights.anomalies import anomalies
from bond.insights.changepoints import changepoints


def tx(i: int, d: date, amount: str, merchant: str, category: str = "Servicios") -> Transaction:
    return Transaction(
        id=f"t{i}", date=d, amount=Decimal(amount), description="X",
        merchant=merchant, category=category, source="test", raw_hash=f"h{i}",
    )


def _cfe_history() -> list[Transaction]:
    amounts = ["452.10", "470.30", "489.90", "481.45", "510.20", "1350.00"]
    return [tx(i, date(2026, 6 + i, 18), a, "CFE") for i, a in enumerate(amounts)]


def test_planted_cfe_anomaly_detected():
    found = anomalies(_cfe_history())
    assert [a.tx_id for a in found] == ["t5"]
    a = found[0]
    assert a.z > 3.5
    assert a.expected == Decimal("485.68") or a.expected == Decimal("485.67")
    assert a.explain.startswith("Este cargo de CFE es 2.")
    assert a.explain.endswith("× lo habitual")


def test_payroll_not_flagged():
    rows = [tx(i, date(2026, 6 + i % 6, 15), "-18500.00", "NOMINA ACME", "Ingresos") for i in range(6)]
    rows.append(tx(9, date(2026, 12, 1), "-40000.00", "NOMINA ACME", "Ingresos"))
    assert anomalies(rows) == []
    assert anomalies(rows, by="category") == []


def test_mad_zero_uses_relative_deviation():
    rows = [tx(i, date(2026, 6 + i, 1), "199.00", "NETFLIX") for i in range(5)]
    assert anomalies(rows) == []
    rows.append(tx(9, date(2026, 11, 1), "399.00", "NETFLIX"))
    assert [a.tx_id for a in anomalies(rows)] == ["t9"]


def test_needs_four_observations():
    rows = _cfe_history()[:3] + _cfe_history()[-1:]
    assert len(rows) == 4
    assert anomalies(rows)  # four is enough
    assert anomalies(rows[:3]) == []


def test_by_category():
    found = anomalies(_cfe_history(), by="category")
    assert found and found[0].explain.startswith("Este cargo en Servicios")
    with pytest.raises(ValueError):
        anomalies([], by="other")  # type: ignore[arg-type]


def _months(values: list[float], start_month: int = 3) -> dict[str, float]:
    return {f"2026-{start_month + i:02d}": v for i, v in enumerate(values)}


def test_regime_change_detected():
    delivery = _months([1000, 1040, 980, 1020, 1350, 1380, 1340, 1400], start_month=3)
    found = changepoints({"delivery": delivery})
    assert len(found) == 1
    c = found[0]
    assert c.changed_at == "2026-07"
    assert c.direction == "up"
    assert 30 <= c.pct <= 40
    assert c.explain == f"Tu gasto en delivery subió {round(c.pct)} % desde julio"


def test_downward_change_phrase():
    found = changepoints({"ocio": _months([800, 820, 790, 400, 410, 395, 405])})
    assert len(found) == 1 and found[0].direction == "down"
    assert "bajó" in found[0].explain


def test_flat_series_has_no_changes():
    flat = _months([1000, 1020, 985, 1010, 990, 1005, 995, 1015])
    constant = _months([500.0] * 8)
    assert changepoints({"a": flat, "b": constant}) == []


def test_short_series_ignored():
    assert changepoints({"a": _months([100, 100, 500, 500])}) == []
