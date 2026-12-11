import asyncio
from decimal import Decimal

import pytest

from bond.agents.base import Agent, AgentError, DryStep
from bond.agents.tools import Tool, ToolRegistry
from bond.core import config, llm
from bond.core.events import EventBus


@pytest.fixture
def dry_mode(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)  # a developer's real .env must not turn this live
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    config.reset_settings()
    yield
    config.reset_settings()


@pytest.fixture
def live_mode(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key-not-real")
    config.reset_settings()
    yield
    config.reset_settings()


def make_tools(fn=None):
    def add(a: int, b: int) -> dict:
        return {"sum": a + b, "money": Decimal("1.50")}

    return ToolRegistry([
        Tool(
            name="add",
            description_es="Suma dos números.",
            schema={
                "type": "object",
                "properties": {"a": {"type": "integer"}, "b": {"type": "integer"}},
                "required": ["a", "b"],
            },
            fn=fn or add,
        )
    ])


class AddAgent(Agent):
    def dry_plan(self, input):
        return [
            DryStep("add", {"a": input["x"], "b": 1}),
            DryStep("add", lambda results: {"a": results["add"]["sum"], "b": 10}),
        ]

    def dry_output(self, input, results):
        return {"text": f"Resultado {results['add']['sum']}", "total": results["add"]["sum"]}


def run(agent, payload):
    return asyncio.run(agent.run(payload))


def types(bus, run_id):
    return [e.type for e in bus.history(run_id)]


def test_dry_run_emits_events_in_order(dry_mode):
    bus = EventBus()
    agent = AddAgent("auditor", "Eres un agente de prueba.", make_tools(), bus, "run-dry")
    out = run(agent, {"x": 2})
    assert out == {"text": "Resultado 13", "total": 13}
    assert types(bus, "run-dry") == [
        "started", "tool_call", "tool_result", "tool_call", "tool_result", "decision", "finished",
    ]
    events = bus.history("run-dry")
    assert all(e.agent == "auditor" and e.run_id == "run-dry" for e in events)
    assert events[0].data == {"mode": "dry"}
    assert events[1].data == {"tool": "add", "input": {"a": 2, "b": 1}}
    # Decimals in tool outputs are JSON-safe strings in the event.
    assert events[2].data["output"] == {"sum": 3, "money": "1.50"}
    assert events[5].message == "Resultado 13"


def test_tool_error_emits_error_and_raises_agent_error(dry_mode):
    def boom(a: int, b: int):
        raise ValueError("dato sensible 4152313412345678")

    bus = EventBus()
    agent = AddAgent("negotiator", "Prueba.", make_tools(boom), bus, "run-err")
    with pytest.raises(AgentError) as info:
        run(agent, {"x": 1})
    assert isinstance(info.value.__cause__, ValueError)
    assert info.value.tool == "add" and info.value.agent == "negotiator"
    assert types(bus, "run-err") == ["started", "tool_call", "error"]
    error = bus.history("run-err")[-1]
    assert error.data == {"tool": "add", "error": "ValueError"}
    # The exception text (which could carry data) never reaches the event.
    assert "4152" not in error.message and "4152" not in str(info.value)


def test_dry_without_plan_is_an_error(dry_mode):
    bus = EventBus()
    agent = Agent("builder", "Prueba.", make_tools(), bus, "run-noplan")
    with pytest.raises(AgentError) as info:
        run(agent, {})
    assert isinstance(info.value.__cause__, NotImplementedError)
    assert types(bus, "run-noplan") == ["started", "error"]


def test_live_uses_tool_loop_redacted_and_emits_steps(live_mode, monkeypatch):
    seen = {}

    def fake_loop(prompt, tools, max_steps, *, on_step, tool_specs, system, tier, already_redacted, run_id, agent):
        seen.update(prompt=prompt, max_steps=max_steps, specs=tool_specs, system=system,
                    redacted=already_redacted, run_id=run_id, agent=agent)
        output = tools["add"](a=4, b=5)
        on_step({"step": 1, "type": "tool_call", "name": "add", "input": {"a": 4, "b": 5}})
        on_step({"step": 1, "type": "tool_result", "name": "add", "output": output, "is_error": False})
        on_step({"step": 2, "type": "final", "text": "Listo: 9"})
        return llm.LLMResult(text="Listo: 9", tool_calls=[{"id": "t1", "name": "add", "input": {"a": 4, "b": 5}}])

    monkeypatch.setattr(llm, "run_tool_loop", fake_loop)
    bus = EventBus()
    agent = AddAgent("builder", "Sistema de prueba.", make_tools(), bus, "run-live")
    out = run(agent, {"x": Decimal("2.00")})
    assert out == {"text": "Listo: 9", "tool_calls": [{"name": "add", "input": {"a": 4, "b": 5}}],
                   "stop_reason": "end_turn"}
    assert seen["redacted"] is True and seen["agent"] == "builder" and seen["run_id"] == "run-live"
    assert seen["system"] == "Sistema de prueba." and seen["max_steps"] == 8
    assert seen["prompt"] == '{"x": "2.00"}'
    assert seen["specs"][0]["name"] == "add"
    assert types(bus, "run-live") == ["started", "tool_call", "tool_result", "decision", "finished"]
    assert bus.history("run-live")[0].data == {"mode": "live"}
    assert bus.history("run-live")[3].message == "Listo: 9"


def test_to_llm_tools_format():
    specs = make_tools().to_llm_tools()
    assert specs == [{
        "name": "add",
        "description": "Suma dos números.",
        "input_schema": {
            "type": "object",
            "properties": {"a": {"type": "integer"}, "b": {"type": "integer"}},
            "required": ["a", "b"],
        },
    }]


def test_registry_rules():
    registry = make_tools()
    assert "add" in registry and len(registry) == 1 and registry.names() == ["add"]
    assert registry.get("add")(a=1, b=2)["sum"] == 3
    with pytest.raises(KeyError):
        registry.get("missing")
    with pytest.raises(ValueError):
        registry.register(registry.get("add"))
    with pytest.raises(ValueError):
        Tool(name="bad name", description_es="x", fn=lambda: None)
    with pytest.raises(ValueError):
        Tool(name="no_schema_obj", description_es="x", schema={"type": "string"}, fn=lambda: None)

    async def coro():
        return 1

    with pytest.raises(ValueError):
        Tool(name="async_tool", description_es="x", fn=coro)
