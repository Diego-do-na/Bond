import asyncio
from decimal import Decimal

import pytest

from bond.actions.cancel_email import UserProfile
from bond.agents.base import AgentError
from bond.agents.negotiator import Negotiator
from bond.core import config, llm, storage
from bond.core.events import EventBus
from bond.core.models import ActionKind, Leak, LeakKind
from bond.replace.evaluator import Feasibility

RUN = "run-negotiator"


@pytest.fixture
def env(monkeypatch, tmp_path):
    """Dry mode, fresh in-memory database."""
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    config.reset_settings()
    storage.init_db("sqlite:///:memory:")
    yield monkeypatch
    config.reset_settings()


def _user() -> UserProfile:
    return UserProfile(name="María López", email="maria@ejemplo.mx", last4="4821")


def _canva_ghost() -> Leak:
    return Leak(
        id="leak-canva",
        kind=LeakKind.ghost_subscription,
        merchant="Canva",
        monthly_amount=Decimal("229.00"),
        annual_amount=Decimal("2748.00"),
        confidence=0.85,
        evidence=["tx-c1", "tx-c2", "tx-c3"],
        summary="Pagas Canva cada mes sin señales de uso.",
        details={"category": "software"},
    )


def _telcel_duplicate() -> Leak:
    return Leak(
        id="leak-telcel",
        kind=LeakKind.duplicate_charge,
        merchant="Telcel",
        monthly_amount=Decimal("499.00"),
        annual_amount=Decimal("499.00"),
        confidence=0.95,
        evidence=["tx-t1", "tx-t2"],
        summary="Cargo duplicado de Telcel el mismo día.",
        details={"dates": ["2026-05-10", "2026-05-10"], "amounts": ["499.00", "499.00"]},
    )


def _disney_ghost() -> Leak:
    return Leak(
        id="leak-disney",
        kind=LeakKind.ghost_subscription,
        merchant="Disney+",
        monthly_amount=Decimal("219.00"),
        annual_amount=Decimal("2628.00"),
        confidence=0.8,
        evidence=["tx-d1", "tx-d2", "tx-d3"],
        summary="Suscripción fantasma en Disney+.",
        details={"category": "streaming"},
    )


def _small_price_increase() -> Leak:
    return Leak(
        id="leak-spotify",
        kind=LeakKind.price_increase,
        merchant="Spotify",
        monthly_amount=Decimal("14.00"),
        annual_amount=Decimal("168.00"),
        confidence=0.9,
        evidence=["tx-s1", "tx-s2"],
        summary="Spotify subió 14 MXN al mes.",
        details={"old_price": "115.00", "new_price": "129.00", "since": "2026-04-01"},
    )


def _run(payload: dict, run_id: str = RUN):
    bus = EventBus()
    agent = Negotiator(bus, run_id)
    output = asyncio.run(agent.run(payload))
    return output, bus.history(run_id)


def _by_type(events, kind: str):
    return [e for e in events if e.type == kind]


def test_registered_tools(env):
    agent = Negotiator(EventBus(), RUN)
    assert set(agent.tools.names()) == {
        "lookup_cancel_steps",
        "draft_cancel_email",
        "draft_claim_email",
    }


def test_canva_ghost_replaceable_creates_replace_action(env):
    leak = _canva_ghost()
    feasibility = Feasibility(
        replaceable=True,
        family="formularios",
        reason_es="Se puede reemplazar por una mini-app de plantillas.",
        confidence=0.9,
    )
    output, events = _run({"leak": leak, "feasibility": feasibility, "user": _user(), "app_spec_id": "formularios_1"})

    assert output["kind"] == ActionKind.replace_with_miniapp.value
    assert output["status"] == "proposed"

    saved = storage.load_action(output["action_id"])
    assert saved is not None
    assert saved.leak_id == leak.id
    assert saved.kind == ActionKind.replace_with_miniapp
    assert saved.status == "proposed"
    assert saved.rationale == output["rationale"]
    assert saved.payload["app_spec_id"] == "formularios_1"
    assert saved.payload["family"] == "formularios"

    assert _by_type(events, "tool_call") == []
    decisions = _by_type(events, "decision")
    assert len(decisions) == 1
    # The message is the human explanation (T091); the action kind travels in the data.
    assert decisions[0].data["output"]["kind"] == "replace_with_miniapp"
    assert saved.rationale in decisions[0].message
    assert [e.type for e in events] == ["started", "decision", "finished"]
    assert all(e.agent == "negotiator" for e in events)


def test_telcel_duplicate_creates_claim_email_with_payload_to(env):
    leak = _telcel_duplicate()
    user = _user()
    output, events = _run({"leak": leak, "feasibility": None, "user": user})

    assert output["kind"] == ActionKind.claim_email.value

    saved = storage.load_action(output["action_id"])
    assert saved is not None
    assert saved.kind == ActionKind.claim_email
    assert saved.status == "proposed"
    assert saved.payload["to"] == user.email
    assert saved.payload["to_is_user"] is True
    assert "Telcel" in saved.payload["subject"]
    assert saved.payload["missing_fields"] == []

    assert [e.data["tool"] for e in _by_type(events, "tool_call")] == ["draft_claim_email"]
    decisions = _by_type(events, "decision")
    assert len(decisions) == 1
    assert decisions[0].data["output"]["kind"] == "claim_email"
    assert [e.type for e in events] == ["started", "tool_call", "tool_result", "decision", "finished"]


def test_disney_ghost_creates_cancel_email_with_steps(env):
    leak = _disney_ghost()
    user = {"name": "Carlos Ruiz", "email": "carlos@ejemplo.mx", "last4": "9012"}
    output, events = _run({"leak": leak.model_dump(mode="json"), "feasibility": None, "user": user})

    assert output["kind"] == ActionKind.cancel_email.value

    saved = storage.load_action(output["action_id"])
    assert saved is not None
    assert saved.kind == ActionKind.cancel_email
    assert saved.status == "proposed"
    assert saved.payload["to"]
    assert saved.payload["steps"]
    assert "Disney+" in saved.payload["subject"]

    assert [e.data["tool"] for e in _by_type(events, "tool_call")] == [
        "lookup_cancel_steps",
        "draft_cancel_email",
    ]
    assert len(_by_type(events, "decision")) == 1


def test_small_price_increase_creates_ignore_action(env):
    leak = _small_price_increase()
    output, events = _run({"leak": leak, "feasibility": None, "user": _user()})

    assert output["kind"] == ActionKind.ignore.value
    saved = storage.load_action(output["action_id"])
    assert saved is not None
    assert saved.kind == ActionKind.ignore
    assert saved.status == "proposed"
    assert saved.payload == {}
    assert _by_type(events, "tool_call") == []
    assert _by_type(events, "decision")[0].data["output"]["kind"] == "ignore"


def test_action_ids_are_unique_across_runs(env):
    leak = _telcel_duplicate()
    out1, _ = _run({"leak": leak, "feasibility": None, "user": _user()}, run_id="run-1")
    out2, _ = _run({"leak": leak, "feasibility": None, "user": _user()}, run_id="run-2")

    assert out1["action_id"] != out2["action_id"]
    assert storage.load_action(out1["action_id"]) is not None
    assert storage.load_action(out2["action_id"]) is not None


def test_live_mode_polishes_tone_with_light_tier_and_never_changes_kind(env, monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key-not-real")
    config.reset_settings()

    calls = []

    def fake_complete(prompt, **kwargs):
        calls.append((prompt, kwargs))
        # Ensure user PII was masked before reaching the LLM.
        assert "María López" not in prompt
        assert "maria@ejemplo.mx" not in prompt
        assert "4821" not in prompt
        return llm.LLMResult(
            json={
                "subject": "Solicitud formal de aclaración por cargo duplicado en Telcel",
                "body_text": (
                    "Estimado equipo de aclaraciones:\n\n"
                    "Yo, [TU NOMBRE], solicito la aclaración del cargo duplicado de Telcel "
                    "en mi tarjeta terminación [ÚLTIMOS 4 DÍGITOS]."
                ),
            }
        )

    monkeypatch.setattr(llm, "complete", fake_complete)

    output, events = _run({"leak": _telcel_duplicate(), "feasibility": None, "user": _user()})

    assert len(calls) == 1
    assert calls[0][1]["tier"] == "light"
    assert calls[0][1]["already_redacted"] is True
    assert calls[0][1]["agent"] == "negotiator"

    saved = storage.load_action(output["action_id"])
    assert saved is not None
    assert saved.kind == ActionKind.claim_email
    assert saved.payload["subject"] == "Solicitud formal de aclaración por cargo duplicado en Telcel"
    assert "María López" in saved.payload["body_text"]
    assert "4821" in saved.payload["body_text"]
    assert "<p>" in saved.payload["body_html"]
    assert len(_by_type(events, "decision")) == 1


def test_live_mode_falls_back_to_template_on_llm_error(env, monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key-not-real")
    config.reset_settings()

    def boom(*args, **kwargs):
        raise llm.LLMError("service unavailable")

    monkeypatch.setattr(llm, "complete", boom)

    output, _ = _run({"leak": _telcel_duplicate(), "feasibility": None, "user": _user()})
    saved = storage.load_action(output["action_id"])
    assert saved is not None
    assert saved.kind == ActionKind.claim_email
    assert saved.payload["to"] == "maria@ejemplo.mx"
    assert "Telcel" in saved.payload["subject"]


def test_live_mode_skips_llm_for_replace_with_miniapp(env, monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key-not-real")
    config.reset_settings()

    def should_not_call(*args, **kwargs):
        raise AssertionError("LLM must not be called for replace_with_miniapp")

    monkeypatch.setattr(llm, "complete", should_not_call)

    feasibility = {"replaceable": True, "family": "cotizaciones", "reason_es": "ok", "confidence": 0.9}
    output, _ = _run({"leak": _canva_ghost(), "feasibility": feasibility, "user": _user()})
    assert output["kind"] == ActionKind.replace_with_miniapp.value


def test_missing_leak_raises_agent_error(env):
    bus = EventBus()
    with pytest.raises(AgentError):
        asyncio.run(Negotiator(bus, RUN).run({"user": _user()}))
    assert any(e.type == "error" for e in bus.history(RUN))
