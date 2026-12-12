"""Leaks v2: state machine, calibration and /v2/leaks. No network."""
from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient

from bond.actions.steps import CancelSteps
from bond.api.app import create_app
from bond.api.v2 import routes_leaks
from bond.core import storage
from bond.core.models import Leak, LeakKind
from bond.insights import calibration
from bond.product import leak_state
from tests.helpers import monthly

T0 = datetime(2026, 12, 1, tzinfo=timezone.utc)


@pytest.fixture(autouse=True)
def memory_db():
    storage.init_db("sqlite:///:memory:")
    yield
    storage.init_db("sqlite:///:memory:")


@pytest.fixture
def client():
    return TestClient(create_app())


def make_leak(leak_id, merchant, annual, confidence=0.9, evidence=(), kind=LeakKind.ghost_subscription):
    annual = Decimal(annual)
    return Leak(id=leak_id, kind=kind, merchant=merchant, monthly_amount=(annual / 12).quantize(Decimal("0.01")),
                annual_amount=annual, confidence=confidence, evidence=list(evidence), summary="Resumen.", details={})


def seed(leaks, txs=()):
    storage.save_run("r1", status="done")
    with storage._transaction() as session:
        session.get(storage.Run, "r1").created_at = T0
    storage.save_transactions("r1", list(txs))
    storage.save_leaks("r1", list(leaks))


# --- state machine -----------------------------------------------------------------


def test_valid_chain_and_verified_only_by_system():
    for status in ("proposed", "sent", "resolved"):
        leak_state.set_status("L1", status)
    assert leak_state.get_state("L1")[0] == "resolved"
    with pytest.raises(leak_state.InvalidTransition):
        leak_state.set_status("L1", "resolved_verified", by="user")
    leak_state.set_status("L1", "resolved_verified", by="system")
    with pytest.raises(leak_state.InvalidTransition):
        leak_state.set_status("L1", "ignored", by="system")


def test_verified_not_reachable_from_detected():
    assert not leak_state.can_transition("detected", "resolved_verified", by="system")
    assert not leak_state.can_transition("proposed", "resolved_verified", by="system")
    assert leak_state.can_transition("sent", "resolved_verified", by="system")


def test_mark_sent_walks_to_sent():
    assert leak_state.mark_sent("L2") == "sent"
    assert leak_state.mark_sent("L2") == "sent"
    leak_state.set_status("L3", "ignored")
    assert leak_state.mark_sent("L3") == "ignored"


# --- calibration -------------------------------------------------------------------


def test_calibration_without_decisions_keeps_confidence():
    cal = calibration.calibrate(0.9, [])
    assert cal.confidence == 0.9 and cal.decisions == 0


def test_calibration_drops_when_user_ignores_and_only_in_that_interval():
    decisions = [(0.9, False), (0.85, False), (0.95, False)]
    cal = calibration.calibrate(0.9, decisions)
    assert cal.confidence < 0.9 and cal.decisions == 3
    assert "3 decisiones" in calibration.explain(cal, 0.9)
    assert calibration.calibrate(0.5, decisions).confidence == 0.5


def test_calibration_rises_with_accepted():
    assert calibration.calibrate(0.5, [(0.5, True)] * 4).confidence > 0.5


# --- API ---------------------------------------------------------------------------


def test_list_get_and_timeline(client):
    txs = monthly("Netflix", "Suscripciones", [199, 199, 199])
    seed([make_leak("L1", "Netflix", 2388, evidence=[t.id for t in txs])], txs)
    body = client.get("/v2/leaks").json()
    assert body["counts"]["detected"] == 1
    item = body["items"][0]
    assert item["status"] == "detected" and len(item["timeline"]) == 3
    assert item["timeline"][0]["amount"] == "199.00"
    one = client.get("/v2/leaks/L1").json()
    assert set(one["explain"]) == {"short", "detail", "method", "trace"}
    assert client.get("/v2/leaks/nope").status_code == 404


def test_invalid_transitions_409(client):
    seed([make_leak("L1", "Netflix", 100)])
    for target in ("resolved", "sent", "resolved_verified"):
        r = client.patch("/v2/leaks/L1", json={"status": target})
        assert r.status_code == 409
        assert r.json()["error"]["code"] == "invalid_transition"
    assert client.patch("/v2/leaks/nope", json={"status": "ignored"}).status_code == 404


def test_patch_ok_and_filters(client):
    seed([make_leak("L1", "Netflix", 100), make_leak("L2", "Spotify", 200)])
    r = client.patch("/v2/leaks/L1", json={"status": "ignored"})
    assert r.status_code == 200 and r.json()["status"] == "ignored"
    assert [i["id"] for i in client.get("/v2/leaks?status=ignored").json()["items"]] == ["L1"]
    body = client.get("/v2/leaks?status=detected").json()
    assert [i["id"] for i in body["items"]] == ["L2"]
    assert body["counts"]["ignored"] == 1  # counts ignore filters
    assert client.get("/v2/leaks?kind=fx_fee").json()["items"] == []


def test_ignoring_lowers_calibrated_confidence(client):
    seed([make_leak("L1", "A", 100), make_leak("L2", "B", 100), make_leak("L3", "C", 100)])
    before = client.get("/v2/leaks/L3").json()["calibrated_confidence"]
    assert before == 0.9
    client.patch("/v2/leaks/L1", json={"status": "ignored"})
    client.patch("/v2/leaks/L2", json={"status": "ignored"})
    item = client.get("/v2/leaks/L3").json()
    assert item["calibrated_confidence"] < before
    assert "2 decisiones" in item["explain"]["detail"]


def test_sort_by_amount_and_ease(client, monkeypatch):
    def fake_lookup(merchant):
        if merchant == "Mail":
            return CancelSteps(merchant=merchant, email_contact="baja@x.mx", url_cancel="", steps=["a"], notes="", is_generic=False)
        if merchant == "Web":
            return CancelSteps(merchant=merchant, email_contact="", url_cancel="u", steps=["a"], notes="", is_generic=False)
        return CancelSteps(merchant=merchant, email_contact="", url_cancel="", steps=["g"], notes="", is_generic=True)

    monkeypatch.setattr(routes_leaks, "lookup", fake_lookup)
    seed([make_leak("L1", "Other", 900), make_leak("L2", "Web", 500), make_leak("L3", "Mail", 100)])
    by_amount = client.get("/v2/leaks?sort=amount").json()["items"]
    assert [i["id"] for i in by_amount] == ["L1", "L2", "L3"]
    by_ease = client.get("/v2/leaks?sort=ease").json()["items"]
    assert [(i["id"], i["ease"]) for i in by_ease] == [("L3", 1), ("L2", 2), ("L1", 3)]
