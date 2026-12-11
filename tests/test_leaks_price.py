from decimal import Decimal

from bond.leaks.price_increase import detect_price_increase
from bond.leaks.recurrence import find_recurring
from tests.helpers import monthly


def test_sustained_increase_detected():
    rec = find_recurring(monthly("Spotify", "streaming", [115, 115, 115, 129, 129, 129]))
    leaks = detect_price_increase(rec)
    assert len(leaks) == 1
    p = leaks[0]
    assert p.kind.value == "price_increase"
    assert p.details["old_price"] == "115.00" or Decimal(str(p.details["old_price"])) == Decimal("115")
    assert Decimal(str(p.details["new_price"])) == Decimal("129")
    assert p.monthly_amount == Decimal("14.00") and p.annual_amount == Decimal("168.00")
    assert p.confidence >= 0.7


def test_single_month_spike_is_not_increase():
    rec = find_recurring(monthly("Spotify", "streaming", [115, 115, 115, 129, 115, 115]))
    assert detect_price_increase(rec) == []


def test_small_increase_below_5pct_ignored():
    rec = find_recurring(monthly("Netflix", "streaming", [219, 219, 219, 225, 225, 225]))
    assert detect_price_increase(rec) == []
