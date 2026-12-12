"""Custom agents (T094): dry drafts, YAML, backtest, trigger evaluation and API guards. No network."""
from __future__ import annotations

import asyncio
import json
from collections import defaultdict
from decimal import Decimal
from pathlib import Path

import pytest
import yaml
from fastapi.testclient import TestClient
from sqlalchemy import select

from bond.api.v2.schemas import BacktestResult, CustomAgentSpec
from bond.core import config, storage
from bond.core.ledger import Ledger
from bond.product import agents_registry, custom_agents
from tests.helpers import tx

SYNTHETIC = Path(__file__).resolve().parents[1] / "data" / "synthetic"


@pytest.fixture(autouse=True)
def isolated(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    for key in ("ANTHROPIC_API_KEY", "BOND_HOST_URL", "BOND_HOST_TOKEN", "BOND_AIRPLANE"):
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setenv("OLLAMA_URL", "http://127.0.0.1:9")
    config.reset_settings()
    Ledger.get().reset()
    storage.init_db(f"sqlite:///{tmp_path / 'custom.db'}")
    agents_registry.reset_runtime()
    custom_agents.reset_runtime()
    yield
    from bond.product import scheduler

    scheduler.unregister_callback("weekly", custom_agents._weekly)
    config.reset_settings()
    Ledger.get().reset()


@pytest.fixture()
def client():
    from bond.api.app import create_app

    return TestClient(create_app())


def _proposals():
    from bond.product.tables import ProposalRow

    with storage._transaction() as session:
        return [json.loads(r.json) | {"key": r.key} for r in session.scalars(select(ProposalRow))]


# --- (1) six phrases -> correct specs in dry ---------------------------------------

PHRASES = [
    (
        "Avísame si gasto en Uber pasa de $1,500 al mes",
        dict(trigger="on_upload", metric="merchant_spend", target="Uber", op="gt", threshold="1500.00",
             window="month", effect="notify", permissions=["read"]),
    ),
    (
        "Avísame si gasto más de 4000 en súper",
        dict(trigger="on_upload", metric="category_spend", target="Súper", op="gt", threshold="4000.00",
             window="month", effect="notify", permissions=["read"]),
    ),
    (
        "Mándame un resumen semanal",
        dict(trigger="weekly", metric="category_spend", target=None, op="gte", threshold="0.00",
             window="month", effect="notify", permissions=["read"]),
    ),
    (
        "Vigila mis suscripciones y avísame si sube alguna",
        dict(trigger="on_upload", metric="subscription_price", target=None, op="gt", threshold="0.00",
             window="month", effect="notify", permissions=["read"]),
    ),
    (
        "Alerta si hay una fuga nueva",
        dict(trigger="on_leak", metric="new_leak_kind", target=None, op="gte", threshold=None,
             window="month", effect="notify", permissions=["read"]),
    ),
    (
        "Negocia retención con Netflix si sube",
        dict(trigger="on_upload", metric="subscription_price", target="Netflix", op="gt", threshold="0.00",
             window="month", effect="propose", permissions=["read", "propose"]),
    ),
]


@pytest.mark.parametrize("text,expected", PHRASES, ids=[p for p, _ in PHRASES])
def test_dry_draft_phrases(text, expected):
    result = custom_agents.draft(text)
    spec: CustomAgentSpec = result["spec"]
    c = spec.condition
    got = dict(
        trigger=spec.trigger, metric=c.metric, target=c.target, op=c.op,
        threshold=None if c.threshold is None else f"{c.threshold:.2f}",
        window=c.window, effect=spec.effect, permissions=list(spec.permissions),
    )
    assert got == expected
    # the YAML is readable (comments) and round-trips to the same spec
    assert "#" in result["yaml"]
    loaded = yaml.safe_load(result["yaml"])
    if loaded["condition"]["threshold"] is not None:
        loaded["condition"]["threshold"] = str(loaded["condition"]["threshold"])
    assert CustomAgentSpec.model_validate(loaded) == spec


def test_more_templates_quarter_lt_and_leak_kind():
    spec = custom_agents.draft("Avísame si gasto en comida pasa de 3 mil al trimestre")["spec"]
    assert (spec.condition.metric, spec.condition.target, spec.condition.threshold, spec.condition.window) == (
        "category_spend", "Comida", Decimal("3000.00"), "quarter")
    spec = custom_agents.draft("Alerta si hay una fuga nueva por comisiones")["spec"]
    assert spec.condition.target == "avoidable_fee"


def test_unknown_phrase_raises_draft_error():
    with pytest.raises(custom_agents.DraftError):
        custom_agents.draft("hola, ¿qué tal?")


# --- (2) backtest of 'Uber > $1,500' vs an independent calculation ------------------

UBER = [
    ("2026-06-03", "620.00"), ("2026-06-18", "455.50"),                       # 1075.50
    ("2026-07-02", "900.00"), ("2026-07-20", "700.00"),                       # 1600.00
    ("2026-08-11", "1500.00"),                                                # 1500.00 (not > )
    ("2026-09-05", "800.10"), ("2026-09-15", "400.00"), ("2026-09-28", "350.25"),  # 1550.35
    ("2026-10-09", "120.00"),                                                 # 120.00
    ("2026-11-01", "1499.99"), ("2026-11-21", "2.00"),                        # 1501.99
]
OTHERS = [
    ("2026-06-10", "980.00", "WALMART SUPERCENTER", "Walmart", "Súper"),
    ("2026-07-11", "2000.00", "DIDI VIAJE", "Didi", "Transporte"),
    ("2026-08-14", "-12500.00", "NOMINA QUINCENAL", None, "Ingresos"),
    ("2026-09-03", "219.00", "NETFLIX.COM", "Netflix", "Suscripciones"),
    ("2026-10-21", "-300.00", "UBER REEMBOLSO", "Uber", "Transporte"),  # credit: not spend
    ("2026-11-12", "450.32", "WALMART SUPERCENTER", "Walmart", "Súper"),
]


def _seed_history():
    txs = [tx(d, a, "UBER TRIP", "Uber", "Transporte") for d, a in UBER]
    txs += [tx(d, a, desc, m, c) for d, a, desc, m, c in OTHERS]
    storage.save_run("hist", status="done")
    storage.save_transactions("hist", txs)
    return txs


def _uber_spec(effect="notify"):
    return CustomAgentSpec.model_validate({
        "name": "Vigía de Uber", "goal": "Avisarme si Uber pasa de $1,500 al mes", "trigger": "on_upload",
        "condition": {"metric": "merchant_spend", "target": "Uber", "op": "gt", "threshold": "1500.00",
                      "window": "month"},
        "effect": effect, "permissions": ["read", "propose"] if effect == "propose" else ["read"],
    })


def test_backtest_uber_matches_independent_sum():
    _seed_history()
    expected = defaultdict(Decimal)
    for day, amount in UBER:
        expected[day[:7]] += Decimal(amount)

    result = BacktestResult.model_validate(custom_agents.backtest(_uber_spec()))
    by_period = {h.period: h for h in result.hits}
    assert list(by_period) == ["2026-06", "2026-07", "2026-08", "2026-09", "2026-10", "2026-11"]
    for period, total in expected.items():
        assert by_period[period].value == total.quantize(Decimal("0.01"))
        assert by_period[period].would_fire is (total > Decimal("1500"))
    assert result.fired_count == sum(1 for t in expected.values() if t > Decimal("1500")) == 3


def test_backtest_route_with_stored_and_unsaved_spec(client):
    _seed_history()
    created = client.post("/v2/agents", json=_uber_spec().model_dump(mode="json"))
    assert created.status_code == 201, created.text
    agent_id = created.json()["id"]
    assert agent_id.startswith("ag-") and created.json()["builtin"] is False
    body = client.post(f"/v2/agents/{agent_id}/backtest").json()
    assert body["fired_count"] == 3
    draft = _uber_spec().model_dump(mode="json")
    draft["condition"]["threshold"] = "100.00"
    body = client.post("/v2/agents/draft-preview/backtest", json={"spec": draft}).json()
    assert body["fired_count"] == 6
    assert client.post("/v2/agents/ag-nope/backtest").status_code == 404


# --- (3) an active agent creates a proposal when a run finishes ----------------------


def test_active_agent_creates_proposal_after_run():
    from bond.agents.runs import execute_run
    from bond.core.events import EventBus

    spec = _uber_spec("propose").model_copy(
        update={"condition": _uber_spec().condition.model_copy(update={"threshold": Decimal("100.00")})}
    )
    agent_id = custom_agents.create(spec)
    paused_id = custom_agents.create(spec)
    agents_registry.pause(paused_id)

    asyncio.run(execute_run("run-custom", sorted(SYNTHETIC.glob("*.csv")), bus=EventBus(), store=storage))

    proposals = _proposals()
    assert len(proposals) == 1
    p = proposals[0]
    assert p["payload"]["agent_id"] == agent_id
    assert p["kind"] == "budget"
    assert Decimal(p["payload"]["value"]) > Decimal("100.00")
    # it shows up in the registry activity, and the second run does not duplicate it
    types = [e["type"] for e in agents_registry.activity(agent=agent_id)]
    assert "decision" in types and "started" in types
    assert custom_agents.evaluate("on_upload") and len(_proposals()) == 1
    assert custom_agents.agent_info(agent_id)["metrics"]["decisions"] == 1
    assert custom_agents.agent_info(paused_id)["status"] == "paused"


def test_notify_effect_and_weekly_callback_registered():
    from bond.product import scheduler

    _seed_history()
    assert custom_agents.sync_weekly() is False
    spec = custom_agents.draft("Mándame un resumen semanal")["spec"]
    agent_id = custom_agents.create(spec)
    assert custom_agents._weekly in scheduler._callbacks.get("weekly", [])
    assert asyncio.run(scheduler.fire("weekly")) >= 1
    notes = custom_agents.notifications(agent_id)
    assert len(notes) == 1 and notes[0]["payload"]["period"] == "2026-11"
    assert _proposals() == []  # notify never creates a proposal, and never an action
    custom_agents.delete(agent_id)
    assert custom_agents._weekly not in scheduler._callbacks.get("weekly", [])


def test_on_leak_fires_once_per_new_leak():
    from bond.leaks.report import detect_all
    from bond.ingest.pipeline import load_files

    loaded = load_files(sorted(SYNTHETIC.glob("2026-*.csv")))
    storage.save_run("r1", status="done")
    storage.save_transactions("r1", loaded.transactions)
    storage.save_leaks("r1", detect_all(loaded.transactions))
    spec = custom_agents.draft("Alerta si hay una fuga nueva")["spec"].model_copy(
        update={"effect": "propose", "permissions": ["read", "propose"]})
    custom_agents.create(spec)
    first = custom_agents.evaluate("on_leak")
    assert first[0]["fired"] is True
    assert _proposals()[0]["kind"] == "new_leak"
    assert custom_agents.evaluate("on_leak")[0]["fired"] is False


# --- (4) no route allows an effect other than notify/propose -------------------------

BAD = [
    {"effect": "execute"},
    {"effect": "send_email"},
    {"permissions": ["read", "execute"]},
    {"permissions": ["read", "send"]},
    {"effect": "propose", "permissions": ["read"]},  # propose needs the permission
    {"condition": {"metric": "balance", "target": None, "op": "gt", "threshold": "1.00", "window": "month"}},
    {"condition": {"metric": "category_spend", "target": "Viajes", "op": "gt", "threshold": "1.00",
                   "window": "month"}},
    {"action": "cancel_email"},
]


@pytest.mark.parametrize("change", BAD, ids=[json.dumps(c, ensure_ascii=False)[:40] for c in BAD])
def test_routes_reject_disallowed_specs(client, change):
    _seed_history()
    bad = _uber_spec().model_dump(mode="json") | change
    for path, body in (
        ("/v2/agents", bad),
        ("/v2/agents", {"spec": bad}),
        ("/v2/agents/whatever/backtest", {"spec": bad}),
    ):
        response = client.post(path, json=body)
        assert response.status_code == 422, (path, response.text)
        assert response.json()["error"]["code"] == "validation_error"
    assert custom_agents.list_ids() == []
    with pytest.raises(custom_agents.SpecError):
        custom_agents.validate_spec(bad)


def test_api_draft_create_list_patch_activity_delete(client):
    draft = client.post("/v2/agents/draft", json={"text": "Avísame si gasto más de 4000 en súper"})
    assert draft.status_code == 200, draft.text
    body = draft.json()
    assert body["spec"]["condition"]["target"] == "Súper" and "condition:" in body["yaml"]
    assert body["spec"]["effect"] in ("notify", "propose")

    created = client.post("/v2/agents", json={"spec": body["spec"]})
    assert created.status_code == 201, created.text
    agent_id = created.json()["id"]
    items = client.get("/v2/agents").json()["items"]
    assert len(items) == 6 and items[-1]["id"] == agent_id and items[-1]["spec"]["name"]

    patched = client.patch(f"/v2/agents/{agent_id}", json={"paused": True, "budget_tokens": 5000})
    assert patched.status_code == 200
    assert patched.json()["status"] == "paused" and patched.json()["budget_tokens"] == 5000

    assert client.post("/v2/agents/draft", json={"text": "cuéntame un chiste"}).status_code == 422
    assert client.delete("/v2/agents/auditor").status_code == 409
    assert client.delete(f"/v2/agents/{agent_id}").status_code == 204
    assert client.delete(f"/v2/agents/{agent_id}").status_code == 404
    assert len(client.get("/v2/agents").json()["items"]) == 5
