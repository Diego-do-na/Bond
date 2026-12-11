from decimal import Decimal

from bond.leaks.ghost import detect_ghost
from bond.leaks.recurrence import find_recurring
from tests.helpers import monthly


def test_optional_recurring_is_ghost():
    rec = find_recurring(monthly("Disney+", "streaming", [159] * 6))
    leaks = detect_ghost(rec)
    assert len(leaks) == 1
    g = leaks[0]
    assert g.kind.value == "ghost_subscription" and g.merchant == "Disney+"
    assert g.monthly_amount == Decimal("159.00") and g.annual_amount == Decimal("1908.00")
    assert 0.6 <= g.confidence <= 0.95 and len(g.evidence) == 6
    assert "Disney+" in g.summary


def test_non_optional_category_is_not_ghost():
    rec = find_recurring(monthly("Telcel", "telecom", [499] * 6))
    assert detect_ghost(rec) == []


def test_confidence_bonus_for_same_category():
    rec = find_recurring(monthly("Disney+", "streaming", [159] * 6) + monthly("HBO Max", "streaming", [149] * 6))
    leaks = detect_ghost(rec)
    assert len(leaks) == 2 and all(l.confidence >= 0.8 for l in leaks)
    assert all("same_category" in l.details for l in leaks)
