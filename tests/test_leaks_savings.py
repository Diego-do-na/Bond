from decimal import Decimal

from bond.core.models import Leak, LeakKind
from bond.leaks.savings import compute_totals, rank


def L(kind, merchant, monthly, annual, conf=0.8, **details):
    return Leak(id=f"{kind.value}-{merchant}", kind=kind, merchant=merchant, monthly_amount=Decimal(str(monthly)),
                annual_amount=Decimal(str(annual)), confidence=conf, evidence=[], summary="s", details=details)


def test_totals_sum_and_by_kind():
    leaks = [L(LeakKind.ghost_subscription, "Disney+", 159, 1908), L(LeakKind.duplicate_charge, "Telcel", 499, 499)]
    t = compute_totals(leaks)
    assert t.annual == Decimal("2407.00") and t.monthly == Decimal("658.00")
    assert set(t.by_kind) == {"ghost_subscription", "duplicate_charge"}


def test_ghost_supersedes_price_increase_same_merchant():
    leaks = [L(LeakKind.ghost_subscription, "Spotify", 129, 1548), L(LeakKind.price_increase, "Spotify", 14, 168)]
    t = compute_totals(leaks)
    assert t.annual == Decimal("1548.00")
    pi = next(l for l in leaks if l.kind == LeakKind.price_increase)
    assert pi.details.get("superseded_by") == "ghost_subscription-Spotify"


def test_rank_by_annual_then_confidence():
    a = L(LeakKind.ghost_subscription, "A", 100, 1200, conf=0.6)
    b = L(LeakKind.ghost_subscription, "B", 100, 1200, conf=0.9)
    c = L(LeakKind.avoidable_fee, "C", 10, 120)
    assert [l.merchant for l in rank([c, a, b])] == ["B", "A", "C"]
