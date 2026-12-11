import asyncio
from decimal import Decimal

import pytest

from bond.agents.base import AgentError
from bond.agents.builder import Builder
from bond.core import config, llm, storage
from bond.core.events import EventBus
from bond.core.models import Leak, LeakKind
from bond.replace.evaluator import evaluate
from bond.replace.validator import assert_valid

RUN = "run-builder"


@pytest.fixture
def env(monkeypatch, tmp_path):
    """Dry mode, no host, fresh in-memory database."""
    monkeypatch.chdir(tmp_path)
    for key in ("ANTHROPIC_API_KEY", "BOND_HOST_URL", "BOND_HOST_TOKEN"):
        monkeypatch.delenv(key, raising=False)
    config.reset_settings()
    storage.init_db("sqlite:///:memory:")
    yield monkeypatch
    config.reset_settings()


def ghost(merchant, amount="229.00", category="software"):
    monthly = Decimal(amount)
    return Leak(
        id=f"leak-{merchant.lower()}",
        kind=LeakKind.ghost_subscription,
        merchant=merchant,
        monthly_amount=monthly,
        annual_amount=monthly * 12,
        confidence=0.8,
        evidence=["tx-1", "tx-2", "tx-3"],
        summary=f"Pagas {merchant} cada mes y no hay señales de uso.",
        details={"category": category},
    )


def run(payload):
    bus = EventBus()
    output = asyncio.run(Builder(bus, RUN).run(payload))
    return output, bus.history(RUN)


def by_type(events, kind):
    return [e for e in events if e.type == kind]


def test_canva_ghost_follows_the_evaluator(env):
    leak = ghost("Canva")
    verdict = evaluate(leak)
    output, events = run({"leak": leak, "user": {"name": "Usuario"}, "business_context": "diseño gráfico"})

    assert output["replaceable"] == verdict.replaceable and output["family"] == verdict.family
    assert by_type(events, "tool_call")[0].data["tool"] == "evaluate_replacement"
    if verdict.replaceable:
        assert verdict.family in ("formularios", "cotizaciones")
        spec = storage.load_spec(output["spec_id"])
        assert spec is not None and spec.id.startswith(verdict.family)
    else:
        assert "spec_id" not in output
        assert "No propongo una mini-app para Canva" in by_type(events, "decision")[0].message


@pytest.mark.parametrize("merchant,family", [("Jotform", "formularios"), ("Alegra", "cotizaciones")])
def test_replaceable_ghost_saves_spec_and_proposes(env, merchant, family):
    output, events = run({"leak": ghost(merchant).model_dump(mode="json"), "business_context": {"giro": "imprenta"}})

    assert output["replaceable"] and output["family"] == family
    spec = storage.load_spec(output["spec_id"])
    assert_valid(spec)
    assert spec.id.startswith(f"{family}_") and output["tables"] == len(spec.tables)
    assert [e.type for e in events] == [
        "started", "tool_call", "tool_result", "tool_call", "tool_result", "decision", "finished",
    ]
    assert [e.data["tool"] for e in by_type(events, "tool_call")] == ["evaluate_replacement", "propose_miniapp"]
    decision = by_type(events, "decision")[0]
    assert decision.message == f"Propongo {spec.name} con {len(spec.tables)} tablas"
    assert all(e.agent == "builder" for e in events)
    assert storage.load_spec_url(spec.id) is None  # proposing never publishes


def test_not_replaceable_ghost_proposes_nothing(env):
    output, events = run({"leak": ghost("Netflix", "299.00", "streaming")})
    assert not output["replaceable"] and "spec_id" not in output
    assert [e.data["tool"] for e in by_type(events, "tool_call")] == ["evaluate_replacement"]


def test_publish_without_host_returns_local_url(env):
    proposed, _ = run({"leak": ghost("Alegra")})
    output, events = run({"publish": True, "spec_id": proposed["spec_id"]})

    url = f"http://localhost:8000/a/{proposed['spec_id']}"
    assert output["url"] == url and output["mode"] == "local"
    result = by_type(events, "tool_result")[0]
    assert result.data["tool"] == "publish_miniapp" and result.data["output"]["url"] == url
    assert storage.load_spec_url(proposed["spec_id"]) == url
    assert url in by_type(events, "decision")[0].message


def test_publish_unknown_spec_fails(env):
    with pytest.raises(AgentError):
        run({"publish": True, "spec_id": "cotizaciones_000000"})


def test_live_mode_offers_only_the_tools_of_the_request(env, monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key-not-real")
    config.reset_settings()
    offered = []

    def fake_loop(prompt, tools, max_steps=8, *, on_step=None, tool_specs=None, **kwargs):
        offered.append(sorted(tools))
        evaluation = tools["evaluate_replacement"](leak_id="leak-alegra")
        on_step({"step": 1, "type": "tool_call", "name": "evaluate_replacement", "input": {"leak_id": "leak-alegra"}})
        on_step({"step": 1, "type": "tool_result", "name": "evaluate_replacement", "output": evaluation})
        with pytest.raises(PermissionError):
            tools["propose_miniapp"](family="crm")  # not what the evaluator approved
        proposal = tools["propose_miniapp"](family=evaluation["family"])
        return llm.LLMResult(text=f"Propongo algo con {proposal['tables']} tablas", stop_reason="end_turn")

    monkeypatch.setattr(llm, "run_tool_loop", fake_loop)
    output, events = run({"leak": ghost("Alegra")})

    assert offered == [["evaluate_replacement", "propose_miniapp"]]
    assert output["family"] == "cotizaciones" and storage.load_spec(output["spec_id"]) is not None
    assert by_type(events, "decision")[0].message.startswith("Propongo Cotizador con 4 tablas")
