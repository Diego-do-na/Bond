import asyncio

import pytest
from fastapi.testclient import TestClient

from bond.agents.base import Agent, DryStep
from bond.agents.tools import Tool, ToolRegistry
from bond.api.app import create_app
from bond.core import config, storage
from bond.core.events import EventBus
from bond.core.ledger import Ledger
from bond.product import agents_registry as reg


@pytest.fixture(autouse=True)
def isolated(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.delenv("BOND_AGENT_BUDGET_TOKENS", raising=False)
    config.reset_settings()
    storage.init_db(f"sqlite:///{tmp_path / 'reg.db'}")
    reg.reset_runtime()
    Ledger.get().reset()
    yield
    reg.reset_runtime()
    Ledger.get().reset()
    storage._engine.dispose()
    storage._engine = None
    config.reset_settings()


class PingAgent(Agent):
    def dry_plan(self, input):
        return [DryStep("ping", {})]

    def dry_output(self, input, results):
        return {"text": "listo", "leaks": [{"annual_amount": "120.00"}]}


def make_agent(name="auditor", run_id="r1", bus=None):
    tools = ToolRegistry([Tool(name="ping", description_es="Ping.", schema={"type": "object", "properties": {}}, fn=lambda: {"ok": True})])
    return PingAgent(name, "Prueba.", tools, bus or EventBus(), run_id)


def run(agent):
    return asyncio.run(agent.run({}))


def types(bus, run_id):
    return [e.type for e in bus.history(run_id)]


def test_defaults_five_builtin_agents_idle():
    infos = reg.list_agents()
    assert [i["id"] for i in infos] == ["coordinator", "auditor", "negotiator", "builder", "consultor"]
    assert all(i["status"] == "idle" and i["budget_tokens"] == 200000 and i["used_tokens"] == 0 for i in infos)


def test_status_working_derived_from_events():
    agent = make_agent()
    asyncio.run(agent.emit("started", "x"))
    assert reg.agent_info("auditor")["status"] == "working"
    asyncio.run(agent.emit("finished", "x"))
    assert reg.agent_info("auditor")["status"] == "idle"


def test_paused_agent_is_skipped_without_breaking_the_run():
    reg.pause("auditor")
    bus = EventBus()
    out = run(make_agent(bus=bus))
    assert out == {"skipped": "paused"}
    assert types(bus, "r1") == ["paused"]
    assert reg.agent_info("auditor")["status"] == "paused"
    # other agents are unaffected
    bus2 = EventBus()
    run(make_agent("negotiator", "r2", bus2))
    assert types(bus2, "r2")[-1] == "finished"
    reg.resume("auditor")
    bus3 = EventBus()
    assert run(make_agent(bus=bus3, run_id="r3"))["text"] == "listo"
    assert types(bus3, "r3")[0] == "started"


def test_exhausted_budget_forces_dry_and_emits_event(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key-not-real")  # would be live
    config.reset_settings()
    Ledger.get().record("old-run", "auditor", "dry", 600, 500)
    reg.set_budget("auditor", 1000)
    bus = EventBus()
    out = run(make_agent(bus=bus))
    assert out["text"] == "listo"  # ran the dry plan, no network
    assert types(bus, "r1")[:2] == ["budget_exhausted", "started"]
    assert bus.history("r1")[1].data == {"mode": "dry"}
    info = reg.agent_info("auditor")
    assert info["used_tokens"] == 1100 and info["budget_tokens"] == 1000


def test_metrics_and_last_three_decisions():
    for i in range(4):
        run(make_agent(run_id=f"m{i}"))
    info = reg.agent_info("auditor")
    assert info["metrics"]["decisions"] == 4
    assert info["metrics"]["leaks_found"] == 4
    assert str(info["metrics"]["money_detected"]) == "480.00"
    assert len(info["last_decisions"]) == 3


def test_activity_is_newest_first_and_paginated():
    for i in range(3):
        run(make_agent(run_id=f"a{i}"))
    run(make_agent("negotiator", "n0"))
    everything = reg.activity(limit=500)
    assert len(everything) == 4 * 5  # started, tool_call, tool_result, decision, finished
    stamps = [e["ts"] for e in everything]
    assert stamps == sorted(stamps, reverse=True)
    page1 = reg.activity(limit=7, offset=0)
    page2 = reg.activity(limit=7, offset=7)
    assert page1 + page2 == everything[:14]
    assert {e["agent"] for e in reg.activity(agent="negotiator", limit=50)} == {"negotiator"}
    assert {e["run_id"] for e in reg.activity(run_id="a1", limit=50)} == {"a1"}


def test_api_list_patch_and_activity():
    client = TestClient(create_app())
    items = client.get("/v2/agents").json()["items"]
    assert len(items) == 5

    resp = client.patch("/v2/agents/auditor", json={"paused": True, "budget_tokens": 5000})
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "paused" and body["budget_tokens"] == 5000

    assert client.patch("/v2/agents/nadie", json={"paused": True}).status_code == 404

    run(make_agent("negotiator", "api1"))
    act = client.get("/v2/agents/activity?agent=negotiator&limit=2&offset=1").json()["items"]
    assert len(act) == 2 and all(e["agent"] == "negotiator" for e in act)
    assert client.get("/v2/agents/activity?run_id=api1&limit=500").json()["items"][0]["run_id"] == "api1"

    run(make_agent("auditor", "api2"))  # paused: shows up as an entry, not a crash
    skipped = client.get("/v2/agents/activity?run_id=api2").json()["items"]
    assert [e["message"].endswith("se omitió") for e in skipped] == [True]
