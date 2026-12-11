from datetime import date
from decimal import Decimal

from bond.actions.cancel_email import UserProfile, build_cancel
from bond.actions.claim_email import build_claim
from bond.actions.steps import GENERIC_STEP, CancelSteps
from bond.core.models import Action, ActionKind, Leak, LeakKind


def _ghost_netflix_leak() -> Leak:
    return Leak(
        id="leak-netflix-01",
        kind=LeakKind.ghost_subscription,
        merchant="Netflix",
        monthly_amount=Decimal("219.00"),
        annual_amount=Decimal("2628.00"),
        confidence=0.9,
        evidence=["tx-nf-1", "tx-nf-2", "tx-nf-3"],
        summary="Pagas $219.00 al mes por Netflix desde hace 3 meses",
        details={"months": 3, "same_category": ["Spotify"], "category": "streaming"},
    )


def _duplicate_telcel_leak() -> Leak:
    return Leak(
        id="leak-telcel-dup-01",
        kind=LeakKind.duplicate_charge,
        merchant="Telcel",
        monthly_amount=Decimal("499.00"),
        annual_amount=Decimal("499.00"),
        confidence=0.9,
        evidence=["tx-tc-orig", "tx-tc-dup"],
        summary="Cobro doble de Telcel el 2026-10-05",
        details={
            "dates": ["2026-10-03", "2026-10-05"],
            "rule": 1,
            "category": "telecom",
        },
    )


def test_build_cancel_netflix_ghost_has_subject_steps_and_user_fallback():
    user = UserProfile(name="Ana Torres", email="ana@example.com", last4="4417")
    payload = build_cancel(_ghost_netflix_leak(), user, effective_date=date(2026, 12, 31))

    assert "Netflix" in payload["subject"]
    assert payload["to"] == "ana@example.com"
    assert payload["to_is_user"] is True
    assert isinstance(payload["steps"], list) and len(payload["steps"]) >= 3
    assert payload["url_cancel"].startswith("https://")
    assert "4417" in payload["body_text"]
    assert "Netflix" in payload["body_html"]
    assert payload["missing_fields"] == []


def test_build_cancel_uses_merchant_email_contact_when_present(monkeypatch):
    def fake_lookup(merchant: str) -> CancelSteps:
        return CancelSteps(
            merchant=merchant,
            email_contact="bajas@comercio.test",
            url_cancel="https://comercio.test/cancel",
            steps=["Paso 1", "Paso 2"],
            notes="Nota de prueba",
            is_generic=False,
        )

    monkeypatch.setattr("bond.actions.cancel_email.lookup", fake_lookup)
    user = UserProfile(name="Ana Torres", email="ana@example.com", last4="4417")
    payload = build_cancel(_ghost_netflix_leak(), user)

    assert payload["to"] == "bajas@comercio.test"
    assert payload["to_is_user"] is False
    assert payload["steps"] == ["Paso 1", "Paso 2"]
    assert payload["missing_fields"] == []


def test_build_cancel_marks_missing_last4_and_generic_merchant():
    leak = Leak(
        id="leak-unknown-01",
        kind=LeakKind.ghost_subscription,
        merchant="Gimnasio Local",
        monthly_amount=Decimal("600.00"),
        annual_amount=Decimal("7200.00"),
        confidence=0.7,
        evidence=["tx-1", "tx-2", "tx-3"],
        summary="Pagas $600.00 al mes por Gimnasio Local",
        details={"months": 3, "same_category": [], "category": "gym"},
    )
    user = UserProfile(name="Ana Torres", email="ana@example.com")
    payload = build_cancel(leak, user)

    assert "last4" in payload["missing_fields"]
    assert "[ÚLTIMOS 4 DÍGITOS]" in payload["body_text"]
    assert payload["steps"] == [GENERIC_STEP]
    assert payload["to"] == "ana@example.com"
    assert payload["to_is_user"] is True


def test_build_claim_duplicate_includes_both_dates_evidence_and_user_recipient():
    user = UserProfile(name="Ana Torres", email="ana@example.com", last4="8801")
    payload = build_claim(_duplicate_telcel_leak(), user)

    assert "Telcel" in payload["subject"]
    assert payload["to"] == "ana@example.com"
    assert payload["to_is_user"] is True
    assert "03/10/2026" in payload["body_text"]
    assert "05/10/2026" in payload["body_text"]
    assert "03/10/2026" in payload["body_html"]
    assert "05/10/2026" in payload["body_html"]
    assert "tx-tc-orig" in payload["body_text"]
    assert "tx-tc-dup" in payload["body_text"]
    assert "CONDUSEF" in payload["body_text"]
    assert isinstance(payload["steps"], list) and len(payload["steps"]) >= 1
    assert payload["missing_fields"] == []


def test_build_claim_single_fee_and_missing_fields():
    leak = Leak(
        id="leak-fee-01",
        kind=LeakKind.avoidable_fee,
        merchant="Banco Demo",
        monthly_amount=Decimal("350.00"),
        annual_amount=Decimal("350.00"),
        confidence=0.85,
        evidence=["tx-fee-1"],
        summary="Comisión evitable de Banco Demo",
        details={"date": date(2026, 11, 12)},
    )
    user = UserProfile(name="", email="ana@example.com", last4=None)
    payload = build_claim(leak, user)

    assert "12/11/2026" in payload["body_text"]
    assert "tx-fee-1" in payload["body_text"]
    assert "last4" in payload["missing_fields"]
    assert "user_name" in payload["missing_fields"]
    assert payload["to"] == "ana@example.com"
    assert payload["to_is_user"] is True


def test_payloads_fit_action_contract_and_json_roundtrip():
    user = UserProfile(name="Ana Torres", email="ana@example.com", last4="4417")
    cancel_action = Action(
        id="act-1",
        leak_id="leak-netflix-01",
        kind=ActionKind.cancel_email,
        status="proposed",
        rationale="Suscripción fantasma de streaming",
        payload=build_cancel(_ghost_netflix_leak(), user),
        executed_at=None,
        result=None,
    )
    claim_action = Action(
        id="act-2",
        leak_id="leak-telcel-dup-01",
        kind=ActionKind.claim_email,
        status="proposed",
        rationale="Cargo duplicado en el mismo periodo",
        payload=build_claim(_duplicate_telcel_leak(), user),
        executed_at=None,
        result=None,
    )

    for action in (cancel_action, claim_action):
        restored = Action.model_validate_json(action.model_dump_json())
        assert restored.payload == action.payload
