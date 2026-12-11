from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from bond.actions import executor
from bond.core import config, storage
from bond.core.models import Action, ActionKind, Leak, LeakKind

RUN = "run-actions"


@pytest.fixture
def client(monkeypatch, tmp_path):
    """Dry email provider (writes outbox/*.eml under tmp_path), file database."""
    monkeypatch.chdir(tmp_path)
    for key in ("ANTHROPIC_API_KEY", "BOND_SECRET", "BOND_HOST_URL"):
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setenv("EMAIL_PROVIDER", "dry")
    monkeypatch.setenv("BOND_DB_URL", f"sqlite:///{tmp_path.as_posix()}/bond.db")
    monkeypatch.setenv("OLLAMA_URL", "http://127.0.0.1:9")
    config.reset_settings()
    storage.init_db(config.get_settings().bond_db_url)
    storage.save_run(RUN, status="running", period_start=date(2026, 6, 1), period_end=date(2026, 11, 30))
    storage.save_leaks(RUN, [leak("canva", "229.00"), leak("netflix", "299.00")])
    for action in actions():
        storage.save_action(RUN, action)
    from bond.api.app import create_app

    with TestClient(create_app()) as c:
        yield c
    storage.init_db("sqlite:///:memory:")  # release the file
    config.reset_settings()


def leak(name, monthly):
    amount = Decimal(monthly)
    return Leak(id=f"leak-{name}", kind=LeakKind.ghost_subscription, merchant=name.title(),
                monthly_amount=amount, annual_amount=amount * 12, confidence=0.8,
                evidence=["tx-1"], summary="Sin uso.", details={"category": "software"})


def actions():
    email = {"to": "cancelaciones@canva.example.com", "subject": "Solicitud de cancelación",
             "body_text": "Por favor cancelen mi suscripción."}
    return [
        Action(id="act-email", leak_id="leak-canva", kind=ActionKind.cancel_email, status="proposed",
               rationale="No hay uso.", payload=email, executed_at=None, result=None),
        Action(id="act-app", leak_id="leak-netflix", kind=ActionKind.replace_with_miniapp, status="proposed",
               rationale="Mini-app.", payload={"app_spec_id": "cotizaciones_ab12cd"}, executed_at=None,
               result=None),
        Action(id="act-skip", leak_id="leak-netflix", kind=ActionKind.ignore, status="proposed",
               rationale="Lo usa.", payload={}, executed_at=None, result=None),
    ]


def token_for(client, action_id):
    listed = client.get(f"/runs/{RUN}/actions").json()
    return next(a["confirm_token"] for a in listed if a["id"] == action_id)


def test_list_actions_carries_tokens(client):
    listed = client.get(f"/runs/{RUN}/actions").json()
    assert [a["id"] for a in listed] == ["act-email", "act-app", "act-skip"]
    assert all(a["confirm_token"] == executor.make_token(a["id"]) for a in listed)
    assert client.get("/runs/no-existe/actions").status_code == 404


def test_confirm_cancel_email_sends_and_writes_eml(client):
    r = client.post("/actions/act-email/confirm", json={"token": token_for(client, "act-email")})
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "sent" and body["result"]["provider"] == "dry"
    assert body["executed_at"] and "next" not in body
    assert len(list(Path("outbox").glob("*.eml"))) == 1
    assert storage.load_action("act-email").status == "sent"

    again = client.post("/actions/act-email/confirm", json={"token": token_for(client, "act-email")})
    assert again.status_code == 409 and again.json()["error"]["code"] == "not_confirmable"
    assert len(list(Path("outbox").glob("*.eml"))) == 1  # never re-sent


@pytest.mark.parametrize("body", [{"token": "nope"}, {}, None])
def test_bad_token_is_403_and_runs_nothing(client, body):
    r = client.post("/actions/act-email/confirm", json=body)
    assert r.status_code == 403
    assert r.json() == {"error": {"code": "invalid_token", "message": "El token de confirmación no es válido."}}
    assert storage.load_action("act-email").status == "proposed"
    assert not Path("outbox").exists()


def test_token_of_another_action_is_rejected(client):
    r = client.post("/actions/act-email/confirm", json={"token": token_for(client, "act-skip")})
    assert r.status_code == 403


def test_confirm_miniapp_returns_next_step(client):
    r = client.post("/actions/act-app/confirm", json={"token": token_for(client, "act-app")})
    assert r.status_code == 200
    assert r.json()["status"] == "confirmed" and r.json()["next"] == "/apps/cotizaciones_ab12cd/publish"


def test_confirm_ignore_and_unknown_action(client):
    r = client.post("/actions/act-skip/confirm", json={"token": token_for(client, "act-skip")})
    assert r.json()["status"] == "skipped"
    r = client.post("/actions/act-none/confirm", json={"token": executor.make_token("act-none")})
    assert r.status_code == 404


def test_report_before_finish_is_409(client):
    r = client.get(f"/runs/{RUN}/report")
    assert r.status_code == 409 and r.json()["error"]["code"] == "run_not_finished"
    assert client.get("/runs/no-existe/report").status_code == 404


def test_report_after_finish(client):
    storage.save_run(RUN, status="done")
    r = client.get(f"/runs/{RUN}/report")
    assert r.status_code == 200
    report = r.json()
    assert report["total_monthly"] == "528.00" and report["total_annual"] == "6336.00"
    assert [leak["id"] for leak in report["leaks"]] == ["leak-canva", "leak-netflix"]
    assert report["period_start"] == "2026-06-01" and report["period_end"] == "2026-11-30"
    assert report["transactions_count"] == 0
