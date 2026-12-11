from datetime import date
from decimal import Decimal
from email import message_from_bytes, policy

import pytest

from bond.actions import executor
from bond.actions.cancel_email import UserProfile, build_cancel
from bond.core import config, storage
from bond.core.events import EventBus
from bond.core.models import Action, ActionKind, Leak, LeakKind

RUN = "run-exec"


@pytest.fixture(autouse=True)
def env(monkeypatch, tmp_path):
    storage.init_db("sqlite:///:memory:")
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("BOND_SECRET", raising=False)
    monkeypatch.setenv("EMAIL_PROVIDER", "dry")
    monkeypatch.setenv("EMAIL_ALLOWLIST", "example.com")
    config.reset_settings()
    yield
    config.reset_settings()


def make_leak():
    return Leak(
        id="l1",
        kind=LeakKind.ghost_subscription,
        merchant="Streamflix",
        monthly_amount=Decimal("199.00"),
        annual_amount=Decimal("2388.00"),
        confidence=0.9,
        evidence=["t1", "t2"],
        summary="Suscripción sin uso.",
        details={},
    )


def save(action_id="a1", kind=ActionKind.cancel_email, payload=None, status="proposed"):
    if payload is None:
        user = UserProfile(name="Ana Prueba", email="ana@example.com", last4="1234")
        payload = build_cancel(make_leak(), user, effective_date=date(2026, 12, 31))
        # the recipient comes from steps.lookup; pin it so the allowlist is predictable
        payload = {**payload, "to": "bajas@example.com", "to_is_user": False}
    action = Action(
        id=action_id,
        leak_id="l1",
        kind=kind,
        status=status,
        rationale="Cargo sin uso.",
        payload=payload,
        executed_at=None,
        result=None,
    )
    storage.save_action(RUN, action)
    return action


def outbox(tmp_path):
    return sorted((tmp_path / "outbox").glob("*.eml")) if (tmp_path / "outbox").exists() else []


@pytest.mark.asyncio
async def test_full_flow_sends_and_writes_eml(tmp_path):
    action = save()
    assert action.payload["missing_fields"] == []
    bus = EventBus()

    result = await executor.confirm_and_execute(
        "a1", executor.make_token("a1"), bus=bus, store=storage
    )

    assert result.status == "sent"
    assert result.executed_at is not None
    assert result.result["ok"] is True and result.result["provider"] == "dry"
    stored = storage.load_action("a1")
    assert stored.status == "sent"
    assert stored.result["message_id"] == result.result["message_id"]

    files = outbox(tmp_path)
    assert len(files) == 1
    msg = message_from_bytes(files[0].read_bytes(), policy=policy.default)
    assert msg["To"] == "bajas@example.com"
    assert msg["Subject"] == action.payload["subject"]
    assert msg["Message-ID"] == result.result["message_id"]

    events = bus.history(RUN)
    assert [(e.agent, e.type) for e in events] == [("negotiator", "tool_result")]
    assert events[0].data["action_id"] == "a1"
    assert events[0].data["status"] == "sent"
    assert action.payload["body_text"] not in str(events[0].model_dump())
    assert [e.type for e in storage.load_events(RUN)] == ["tool_result"]


@pytest.mark.asyncio
async def test_invalid_token_raises_and_sends_nothing(tmp_path):
    save()
    bus = EventBus()
    with pytest.raises(ValueError):
        await executor.confirm_and_execute("a1", "nope", bus=bus, store=storage)
    with pytest.raises(ValueError):
        await executor.confirm_and_execute(
            "a1", executor.make_token("a2"), bus=bus, store=storage
        )
    assert storage.load_action("a1").status == "proposed"
    assert outbox(tmp_path) == []
    assert bus.history(RUN) == []


@pytest.mark.asyncio
async def test_second_confirm_does_not_resend(tmp_path):
    save()
    bus = EventBus()
    token = executor.make_token("a1")
    await executor.confirm_and_execute("a1", token, bus=bus, store=storage)
    with pytest.raises(ValueError):
        await executor.confirm_and_execute("a1", token, bus=bus, store=storage)
    assert len(outbox(tmp_path)) == 1
    assert storage.load_action("a1").status == "sent"
    assert len(bus.history(RUN)) == 1


@pytest.mark.asyncio
async def test_unknown_action_raises_key_error():
    with pytest.raises(KeyError):
        await executor.confirm_and_execute(
            "missing", executor.make_token("missing"), bus=EventBus(), store=storage
        )


@pytest.mark.asyncio
async def test_disallowed_domain_marks_failed_with_error_event(tmp_path, monkeypatch):
    monkeypatch.setenv("EMAIL_ALLOWLIST", "otro-dominio.test")
    monkeypatch.setenv("EMAIL_PROVIDER", "smtp")
    monkeypatch.setenv("BOND_SECRET", "s3cr3t-test")
    config.reset_settings()
    save()
    bus = EventBus()

    result = await executor.confirm_and_execute(
        "a1", executor.make_token("a1"), bus=bus, store=storage
    )

    assert result.status == "failed"
    assert result.result["ok"] is False and result.result["error"]
    assert storage.load_action("a1").status == "failed"
    [event] = bus.history(RUN)
    assert event.type == "error" and event.agent == "negotiator"


@pytest.mark.asyncio
async def test_missing_fields_fail_without_sending(tmp_path):
    payload = {"to": "", "subject": "x", "body_text": "y", "missing_fields": ["email_contact"]}
    save(payload=payload)
    result = await executor.confirm_and_execute(
        "a1", executor.make_token("a1"), bus=EventBus(), store=storage
    )
    assert result.status == "failed"
    assert result.result["missing_fields"] == ["email_contact"]
    assert outbox(tmp_path) == []


@pytest.mark.asyncio
async def test_replace_with_miniapp_is_confirmed_for_publish(tmp_path):
    save(kind=ActionKind.replace_with_miniapp, payload={"spec_id": "cotizador"})
    bus = EventBus()
    result = await executor.confirm_and_execute(
        "a1", executor.make_token("a1"), bus=bus, store=storage
    )
    assert result.status == "confirmed"
    assert result.result == {"next": "publish"}
    assert storage.load_action("a1").status == "confirmed"
    assert bus.history(RUN)[0].type == "tool_result"
    assert outbox(tmp_path) == []


@pytest.mark.asyncio
async def test_ignore_is_skipped(tmp_path):
    save(kind=ActionKind.ignore, payload={})
    result = await executor.confirm_and_execute(
        "a1", executor.make_token("a1"), bus=EventBus(), store=storage
    )
    assert result.status == "skipped"
    assert storage.load_action("a1").status == "skipped"
    assert outbox(tmp_path) == []


@pytest.mark.parametrize("status", ["sent", "failed", "skipped"])
@pytest.mark.asyncio
async def test_terminal_states_are_rejected(status, tmp_path):
    save(status=status)
    with pytest.raises(ValueError):
        await executor.confirm_and_execute(
            "a1", executor.make_token("a1"), bus=EventBus(), store=storage
        )
    assert outbox(tmp_path) == []


def test_token_uses_bond_secret(monkeypatch):
    dev = executor.make_token("a1")
    monkeypatch.setenv("BOND_SECRET", "otro")
    assert executor.make_token("a1") != dev
    assert executor.verify_token("a1", executor.make_token("a1"))
    assert not executor.verify_token("a1", dev)


def test_live_provider_without_secret_raises(monkeypatch):
    monkeypatch.setenv("EMAIL_PROVIDER", "smtp")
    config.reset_settings()
    with pytest.raises(RuntimeError):
        executor.make_token("a1")
