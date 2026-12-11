from decimal import Decimal

from bond.agents.policy import decide
from bond.core.models import ActionKind, Leak, LeakKind
from bond.replace.evaluator import Feasibility


def L(kind, annual, conf=0.8, category="streaming", **details):
    details.setdefault("category", category)
    return Leak(id="l", kind=kind, merchant="M", monthly_amount=Decimal(str(annual)) / 12,
                annual_amount=Decimal(str(annual)), confidence=conf, evidence=[], summary="s", details=details)


def feas(ok):
    return Feasibility(replaceable=ok, family="cotizaciones" if ok else None, reason_es="r", confidence=0.9)


def test_duplicate_is_claim():
    assert decide(L(LeakKind.duplicate_charge, 499), None).kind == ActionKind.claim_email


def test_price_increase_threshold_300():
    assert decide(L(LeakKind.price_increase, 168), None).kind == ActionKind.ignore
    assert decide(L(LeakKind.price_increase, 300), None).kind == ActionKind.cancel_email


def test_ghost_low_confidence_ignored():
    assert decide(L(LeakKind.ghost_subscription, 1908, conf=0.5), None).kind == ActionKind.ignore


def test_ghost_software_replaceable_goes_to_miniapp():
    d = decide(L(LeakKind.ghost_subscription, 1788, category="software"), feas(True))
    assert d.kind == ActionKind.replace_with_miniapp and "1788" in d.rationale_es.replace(",", "").replace(".00", "")


def test_ghost_not_replaceable_is_cancel():
    assert decide(L(LeakKind.ghost_subscription, 1908, category="software"), feas(False)).kind == ActionKind.cancel_email
    assert decide(L(LeakKind.ghost_subscription, 1908), None).kind == ActionKind.cancel_email


def test_fees_one_off_claim_recurring_ignore():
    assert decide(L(LeakKind.avoidable_fee, 950, occurrences=1), None).kind == ActionKind.claim_email
    assert decide(L(LeakKind.avoidable_fee, 1440, occurrences=6), None).kind == ActionKind.ignore
