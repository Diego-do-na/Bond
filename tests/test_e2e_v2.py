"""End-to-end v2: watched statement through Consultor, own agent and MCP, offline."""
from __future__ import annotations

import json
import shutil
import time
from decimal import Decimal
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from bond.core import config, storage
from bond.privacy import outbound
from bond.product import agents_registry

RUN_TIMEOUT_S = 14
FLOW_TIMEOUT_S = 20


@pytest.fixture
def client(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    for key in (
        "ANTHROPIC_API_KEY",
        "BOND_SECRET",
        "BOND_HOST_URL",
        "BOND_HOST_TOKEN",
        "RESEND_API_KEY",
        "SMTP_HOST",
        "EMAIL_ALLOWLIST",
    ):
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setenv("EMAIL_PROVIDER", "dry")
    monkeypatch.setenv("BOND_DB_URL", f"sqlite:///{tmp_path.as_posix()}/bond.db")
    monkeypatch.setenv("BOND_WATCH_DIR", str(tmp_path / "bandeja"))
    monkeypatch.setenv("BOND_DEMO_DROP_DIR", str(tmp_path / "demo_drop"))
    monkeypatch.setenv("BOND_DEMO", "1")
    monkeypatch.setenv("OLLAMA_URL", "http://127.0.0.1:9")
    config.reset_settings()
    storage.init_db(config.get_settings().bond_db_url)
    outbound.reset_airplane_cache()
    agents_registry.reset_runtime()

    from bond.api import routes_apps
    from bond.api.app import create_app

    with TestClient(create_app()) as test_client:
        yield test_client
    for host_app in routes_apps._local_hosts.values():
        host_app.state.db.dispose()
    routes_apps._local_hosts.clear()
    storage.init_db("sqlite:///:memory:")
    outbound.reset_airplane_cache()
    agents_registry.reset_runtime()
    config.reset_settings()


def _answer(response) -> dict:
    assert response.status_code == 200, response.text
    assert response.headers["content-type"].startswith("text/event-stream")
    events = {}
    for event_text in response.text.strip().split("\n\n"):
        lines = event_text.splitlines()
        event = next(line[7:] for line in lines if line.startswith("event: "))
        data = next(line[6:] for line in lines if line.startswith("data: "))
        events[event] = json.loads(data)
    assert "step" in events and "answer" in events and events.get("done") == {}
    return events["answer"]


def _metric(answer: dict) -> Decimal:
    metric = next(block for block in answer["blocks"] if block["type"] == "metric")
    assert metric["unit"] == "MXN"
    return Decimal(metric["value"])


def _food_total(client: TestClient, quarter: str) -> Decimal:
    response = client.get(f"/v2/money/summary?period=quarter&ref={quarter}")
    assert response.status_code == 200, response.text
    food = next(row for row in response.json()["by_category"] if row["category"] == "Comida")
    return Decimal(food["amount"])


def test_v2_file_to_consultor_offline(client: TestClient, tmp_path: Path):
    started = time.monotonic()

    seeded = client.post("/v2/demo/reset")
    assert seeded.status_code == 200, seeded.text
    assert seeded.json()["seeded"]["runs"] == 5

    before = client.get("/v2/overview?period=month&ref=2026-10")
    assert before.status_code == 200, before.text
    before_overview = before.json()
    assert before_overview["achieved_annual"] != "0.00"
    initial_leaks = client.get("/v2/leaks")
    assert initial_leaks.status_code == 200, initial_leaks.text
    old_leaks = {item["id"] for item in initial_leaks.json()["items"]}

    # The demo seed stages November separately; dropping it into the watched
    # folder exercises the same stable-file path used by the running product.
    drop_file = tmp_path / "demo_drop" / "2026-11.csv"
    inbox_file = tmp_path / "bandeja" / drop_file.name
    shutil.copy2(drop_file, inbox_file)

    deadline = time.monotonic() + RUN_TIMEOUT_S
    source = None
    while time.monotonic() < deadline:
        response = client.get("/v2/money/sources")
        assert response.status_code == 200, response.text
        source = next(
            (item for item in response.json()["items"]
             if item["period_start"][:7] == "2026-11" and item["origin"] == "watch_dir"),
            None,
        )
        if source and source["status"] in {"done", "failed"}:
            break
        time.sleep(0.1)
    assert source is not None, "watcher did not create a November run"
    assert source["status"] == "done", source
    assert source["transactions"] > 0
    assert (tmp_path / "bandeja" / "procesados" / "2026-11.csv").is_file()

    after = client.get("/v2/overview?period=month&ref=2026-11")
    assert after.status_code == 200, after.text
    after_overview = after.json()
    assert after_overview["period"] == {"kind": "month", "ref": "2026-11"}
    assert after_overview["detected_annual"] != before_overview["detected_annual"]

    leaks_before = client.get("/v2/leaks")
    assert leaks_before.status_code == 200, leaks_before.text
    # Match the proposal against the new leak ids, not the proposals already
    # created while seeding the five-month history.
    proposals = client.get("/v2/proposals")
    assert proposals.status_code == 200, proposals.text
    new_leak_proposals = [
        item for item in proposals.json()["items"]
        if item["kind"] == "new_leak" and item["payload"].get("leak_id") not in old_leaks
    ]
    assert new_leak_proposals, "November run produced no proposal for a new leak"
    proposal_leak_id = new_leak_proposals[0]["payload"]["leak_id"]
    assert any(item["id"] == proposal_leak_id for item in leaks_before.json()["items"])

    # Verify both chained answers against the independently exposed quarterly
    # category totals, and retain the first answer's live query as a widget.
    first = _answer(client.post(
        "/v2/ask", json={"question": "¿cuánto gasté en comida este trimestre?"}
    ))
    assert first["pinnable"] is not None
    assert first["pinnable"]["slots"]["period"] == {"kind": "quarter", "ref": "2026-Q4"}
    q4_food = _food_total(client, "2026-Q4")
    assert _metric(first) == q4_food
    second = _answer(client.post(
        "/v2/ask",
        json={"question": "¿y el trimestre pasado?", "conversation_id": first["conversation_id"]},
    ))
    assert second["turn_id"] == f"{first['conversation_id']}-t2"
    assert second["pinnable"]["slots"]["category"] == "Comida"
    assert second["pinnable"]["slots"]["period"] == {"kind": "quarter", "ref": "2026-Q3"}
    q3_food = _food_total(client, "2026-Q3")
    assert _metric(second) == q3_food
    assert q4_food > 0 and q3_food > 0 and q4_food != q3_food

    widget = client.post(
        "/v2/widgets", json={"title": "Comida este trimestre", "query": first["pinnable"]}
    )
    assert widget.status_code == 201, widget.text
    assert widget.json()["query"]["slots"]["period"]["ref"] == "2026-Q4"

    draft = client.post(
        "/v2/agents/draft",
        json={"text": "Avísame si gasto en Uber pasa de $200 al mes"},
    )
    assert draft.status_code == 200, draft.text
    spec = draft.json()["spec"]
    backtest = client.post("/v2/agents/draft-preview/backtest", json={"spec": spec})
    assert backtest.status_code == 200, backtest.text
    assert backtest.json()["hits"] and backtest.json()["fired_count"] > 0
    created = client.post("/v2/agents", json=spec)
    assert created.status_code == 201, created.text
    agent_id = created.json()["id"]
    activated = client.patch(f"/v2/agents/{agent_id}", json={"paused": False})
    assert activated.status_code == 200, activated.text
    assert activated.json()["status"] != "paused"

    airplane = client.post("/v2/privacy/airplane", json={"enabled": True})
    assert airplane.status_code == 200 and airplane.json()["airplane"] is True
    from bond.mcp.server import resumen_dinero

    mcp_summary = json.loads(resumen_dinero("quarter:2026-Q4"))
    assert Decimal(mcp_summary["gastos"]) > 0
    assert Decimal(mcp_summary["gastos"]) == Decimal(
        client.get("/v2/money/summary?period=quarter&ref=2026-Q4").json()["expenses"]
    )
    assert client.get("/v2/privacy/summary").json()["airplane"] is True

    deleted = client.delete("/v2/data?confirm=BORRAR")
    assert deleted.status_code == 200, deleted.text
    assert client.get("/v2/money/sources").json()["items"] == []
    elapsed = time.monotonic() - started
    print(f"\nv2 e2e timings (s), total={elapsed:.2f}")
    assert elapsed < FLOW_TIMEOUT_S
