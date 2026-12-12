"""Live demo seed (T099): history, widgets, agent, app, verified savings and a safe, idempotent reset."""
from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from bond.core import config, storage
from bond.privacy import outbound
from bond.product import agents_registry, custom_agents

ROOT = Path(__file__).resolve().parents[1]


def _load_script():
    spec = importlib.util.spec_from_file_location("seed_demo_under_test", ROOT / "scripts" / "seed_demo.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


seed_demo = _load_script()


@pytest.fixture(autouse=True)
def env(monkeypatch, tmp_path):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.delenv("BOND_AIRPLANE", raising=False)
    monkeypatch.setenv("OLLAMA_URL", "http://127.0.0.1:9")
    monkeypatch.setenv("BOND_WATCH_DIR", str(tmp_path / "bandeja"))
    config.reset_settings()
    storage.init_db("sqlite:///:memory:")
    outbound.reset_airplane_cache()
    agents_registry.reset_runtime()
    yield
    outbound.reset_airplane_cache()
    agents_registry.reset_runtime()
    config.reset_settings()
    storage.init_db("sqlite:///:memory:")


@pytest.fixture()
def client():
    from bond.api.app import create_app

    return TestClient(create_app())


def _counts(client) -> dict:
    overview = client.get("/v2/overview?period=month&ref=2026-10").json()
    return {
        "detected_annual": overview["detected_annual"],
        "achieved_annual": overview["achieved_annual"],
        "widgets": len(client.get("/v2/widgets").json()["items"]),
        "agents": len(client.get("/v2/agents").json()["items"]),
        "apps": len(client.get("/v2/apps").json()["items"]),
        "conversations": len(client.get("/v2/conversations").json()["items"]),
    }


def test_seed_fills_overview_widgets_agents_and_apps(client, tmp_path):
    drop = tmp_path / "demo_drop"
    seeded = seed_demo.seed(drop)

    assert seeded["runs"] == 5 and seeded["transactions"] > 150
    assert (drop / "2026-11.csv").is_file()
    assert [p.name for p in drop.iterdir()] == ["2026-11.csv"]

    overview = client.get("/v2/overview?period=month&ref=2026-10").json()
    assert float(overview["detected_annual"]) > 0
    assert float(overview["achieved_annual"]) > 0  # Sports World, verified

    widgets = client.get("/v2/widgets").json()["items"]
    assert [w["title"] for w in widgets] == [
        "Gasto en comida este mes",
        "Suscripciones del trimestre",
        "Ingresos vs gastos",
    ]
    for widget in widgets:
        data = client.get(f"/v2/widgets/{widget['id']}/data")
        assert data.status_code == 200 and data.json()["blocks"]

    agents = client.get("/v2/agents").json()["items"]
    assert any(a["name"] == seed_demo.AGENT_NAME for a in agents)
    assert len(custom_agents.list_ids()) == 1

    apps = client.get("/v2/apps").json()["items"]
    assert apps and any("cotiz" in (a.get("id", "") + a.get("name", "")).lower() for a in apps)

    assert seeded["conversations"] == 2
    assert len(client.get("/v2/conversations").json()["items"]) == 2
    assert seeded["proposals"] >= 1


def test_sports_world_is_resolved_verified_with_verification(client, tmp_path):
    seed_demo.seed(tmp_path / "drop")
    leaks = client.get("/v2/leaks").json()["items"]
    sports = [x for x in leaks if "sports world" in x["merchant"].lower()]
    assert sports and sports[0]["status"] == "resolved_verified"

    from bond.product.tables import SavingsVerificationRow

    with storage._transaction() as session:
        row = session.get(SavingsVerificationRow, sports[0]["id"])
        assert row is not None and row.evidence


def test_reset_is_idempotent(client, tmp_path):
    seed_demo.seed(tmp_path / "drop")
    first = _counts(client)
    seed_demo.seed(tmp_path / "drop")
    assert _counts(client) == first
    assert first["widgets"] == 3 and first["conversations"] == 2


def test_reset_route_requires_bond_demo(client, monkeypatch):
    monkeypatch.delenv("BOND_DEMO", raising=False)
    config.reset_settings()
    response = client.post("/v2/demo/reset")
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "demo_disabled"
    assert client.get("/v2/widgets").json()["items"] == []


def test_reset_route_seeds_with_bond_demo(client, monkeypatch, tmp_path):
    monkeypatch.setenv("BOND_DEMO", "1")
    monkeypatch.setenv("BOND_DEMO_DROP_DIR", str(tmp_path / "drop"))
    config.reset_settings()
    first = client.post("/v2/demo/reset")
    assert first.status_code == 200
    body = first.json()
    assert body["status"] == "ok" and body["seeded"]["runs"] == 5
    second = client.post("/v2/demo/reset")
    assert second.status_code == 200 and second.json() == body
    assert len(client.get("/v2/widgets").json()["items"]) == 3


def test_demo_status_is_read_only_probe(monkeypatch):
    """GET /v2/demo/status answers without seeding (the web probes it on every load)."""
    from fastapi.testclient import TestClient

    import bond.api.v2.routes_demo as routes_demo
    from bond.api.app import create_app
    from bond.core.config import get_settings

    calls = []
    monkeypatch.setattr(routes_demo, "_load_seed", lambda: calls.append("seed"))
    for flag, expected in (("1", True), ("0", False)):
        monkeypatch.setenv("BOND_DEMO", flag)
        get_settings.cache_clear()
        with TestClient(create_app()) as client:
            resp = client.get("/v2/demo/status")
        assert resp.status_code == 200
        assert resp.json() == {"enabled": expected}
    get_settings.cache_clear()
    assert calls == []
