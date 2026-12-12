"""Pinned widgets (T095): pin a Consultor answer, upload a new month, see it recomputed."""
from __future__ import annotations

from decimal import Decimal
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from bond.agents import consultant
from bond.api.v2 import schemas as s
from bond.core import config, storage
from bond.ingest.pipeline import load_files
from bond.leaks.report import detect_all
from bond.privacy import outbound
from bond.product import agents_registry, money

SYNTHETIC = Path(__file__).resolve().parents[1] / "data" / "synthetic"


@pytest.fixture(autouse=True)
def env(monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.delenv("BOND_AIRPLANE", raising=False)
    monkeypatch.setenv("OLLAMA_URL", "http://127.0.0.1:9")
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


def upload(run_id: str, months: list[str]) -> None:
    result = load_files([SYNTHETIC / f"2026-{m}.csv" for m in months])
    storage.save_run(run_id, status="done")
    storage.save_transactions(run_id, result.transactions)
    storage.save_leaks(run_id, detect_all(result.transactions))


def food(month: str) -> Decimal:
    for row in money.summary(s.Period(kind="month", ref=month))["by_category"]:
        if row["category"] == "Comida":
            return row["amount"]
    return Decimal("0.00")


def metric_value(data: dict) -> Decimal:
    return Decimal(next(b for b in data["blocks"] if b["type"] == "metric")["value"])


def pin_food(client) -> dict:
    answer = consultant.ask("¿Cuánto gasté en comida este mes?").model_dump(mode="json")
    assert answer["pinnable"]
    response = client.post("/v2/widgets", json={"title": "Comida este mes", "query": answer["pinnable"]})
    assert response.status_code == 201
    return response.json()


def test_pin_then_new_month_recomputes(client):
    upload("r1", ["06", "07", "08", "09", "10"])
    widget = pin_food(client)
    assert widget["id"].startswith("wg-")
    s.Widget.model_validate(widget)

    before = client.get(f"/v2/widgets/{widget['id']}/data")
    assert before.status_code == 200
    s.WidgetData.model_validate(before.json())
    assert metric_value(before.json()) == food("2026-10")
    assert before.json()["explain"]["short"]

    upload("r2", ["11"])  # a new month arrives
    after = client.get(f"/v2/widgets/{widget['id']}/data").json()
    assert metric_value(after) == food("2026-11")
    assert food("2026-11") != food("2026-10")
    # the stored query is untouched; only the data moved
    assert client.get("/v2/widgets").json()["items"][0]["query"]["slots"]["period"]["ref"] == "2026-10"


def test_explicit_period_stays_fixed(client):
    upload("r1", ["06", "07", "08", "09", "10", "11"])
    query = {"intent": "spend_total", "slots": {"metric": "spend", "category": "Comida", "merchant": None,
                                                "period": {"kind": "month", "ref": "2026-08"}}}
    widget = client.post("/v2/widgets", json={"title": "Comida agosto", "query": query}).json()
    assert metric_value(client.get(f"/v2/widgets/{widget['id']}/data").json()) == food("2026-08")


def test_list_order_and_delete(client):
    upload("r1", ["10"])
    ids = [pin_food(client)["id"] for _ in range(3)]
    assert [w["id"] for w in client.get("/v2/widgets").json()["items"]] == ids

    reordered = client.patch("/v2/widgets/order", json={"ids": [ids[2], ids[0]]})
    assert [w["id"] for w in reordered.json()["items"]] == [ids[2], ids[0], ids[1]]
    assert [w["id"] for w in client.get("/v2/widgets").json()["items"]] == [ids[2], ids[0], ids[1]]
    assert client.patch("/v2/widgets/order", json={"ids": ["wg-nope"]}).status_code == 404

    assert client.delete(f"/v2/widgets/{ids[0]}").status_code == 204
    assert [w["id"] for w in client.get("/v2/widgets").json()["items"]] == [ids[2], ids[1]]


def test_not_found_and_validation(client):
    assert client.get("/v2/widgets/wg-nope/data").status_code == 404
    assert client.delete("/v2/widgets/wg-nope").status_code == 404
    assert client.post("/v2/widgets", json={"title": "", "query": {}}).status_code == 422


def test_empty_workspace_data_is_friendly(client):
    query = {"intent": "spend_total", "slots": {"metric": "spend", "category": None, "merchant": None,
                                                "period": {"kind": "month", "ref": "2026-10"}}}
    widget = client.post("/v2/widgets", json={"title": "Gasto", "query": query}).json()
    data = client.get(f"/v2/widgets/{widget['id']}/data")
    assert data.status_code == 200
    assert data.json()["blocks"][0]["type"] == "text"
