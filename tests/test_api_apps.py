from decimal import Decimal

import pytest
from fastapi.testclient import TestClient

from bond.api import routes_apps
from bond.core import config, storage
from bond.core.models import Leak, LeakKind
from bond.replace.validator import assert_valid

RUN = "run-apps"


@pytest.fixture
def client(monkeypatch, tmp_path):
    """Dry mode, no host, file database (the local runtime shares it)."""
    monkeypatch.chdir(tmp_path)
    for key in ("ANTHROPIC_API_KEY", "BOND_HOST_URL", "BOND_HOST_TOKEN"):
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setenv("BOND_DB_URL", f"sqlite:///{tmp_path.as_posix()}/bond.db")
    monkeypatch.setenv("OLLAMA_URL", "http://127.0.0.1:9")
    config.reset_settings()
    storage.init_db(config.get_settings().bond_db_url)
    storage.save_leaks(RUN, [ghost("Alegra"), ghost("Netflix", "streaming")])
    from bond.api.app import create_app

    with TestClient(create_app()) as c:
        yield c
    for host_app in routes_apps._local_hosts.values():
        host_app.state.db.dispose()
    routes_apps._local_hosts.clear()
    storage.init_db("sqlite:///:memory:")  # release the file
    config.reset_settings()


def ghost(merchant, category="software"):
    return Leak(
        id=f"leak-{merchant.lower()}", kind=LeakKind.ghost_subscription, merchant=merchant,
        monthly_amount=Decimal("299.00"), annual_amount=Decimal("3588.00"), confidence=0.8,
        evidence=["tx-1", "tx-2", "tx-3"], summary=f"Pagas {merchant} sin usarlo.",
        details={"category": category},
    )


def propose(client, leak_id="leak-alegra"):
    return client.post("/apps/propose", json={"run_id": RUN, "leak_id": leak_id, "business_context": "imprenta"})


def test_propose_returns_valid_spec(client):
    r = propose(client)
    assert r.status_code == 200
    body = r.json()
    assert body["family"] == "cotizaciones" and body["spec_id"].startswith("cotizaciones_")
    spec = storage.load_spec(body["spec_id"])
    assert_valid(spec)
    assert body["spec"]["id"] == spec.id


def test_propose_errors(client):
    r = propose(client, "leak-netflix")
    assert r.status_code == 422 and r.json()["error"]["code"] == "not_replaceable"
    assert propose(client, "leak-nope").status_code == 404
    assert client.post("/apps/propose", json={}).status_code == 422


def test_publish_without_host_returns_local_url(client):
    spec_id = propose(client).json()["spec_id"]
    r = client.post(f"/apps/{spec_id}/publish", json={"run_id": RUN})
    assert r.status_code == 200
    assert r.json() == {"url": f"http://localhost:8000/a/{spec_id}", "app_id": spec_id, "version": 1,
                        "mode": "local"}
    assert client.post("/apps/no_existe/publish").status_code == 404


def test_local_runtime_serves_host_routes(client):
    spec_id = propose(client).json()["spec_id"]
    client.post(f"/apps/{spec_id}/publish")

    spec = client.get(f"/a/{spec_id}/spec")
    assert spec.status_code == 200 and spec.json()["id"] == spec_id
    assert client.get(f"/a/{spec_id}/nav").json()[0]["view"] == "cotizaciones_list"
    assert client.get(f"/a/{spec_id}/views/cotizaciones_form").json()["subforms"][0]["table"] == "partidas"

    quote = client.get(f"/a/{spec_id}/cotizaciones/1").json()
    assert quote["total"] == "6729.74"
    created = client.post(f"/a/{spec_id}/clientes", json={"nombre": "Local"})
    assert created.status_code == 201
    assert client.put(f"/a/{spec_id}/clientes/{created.json()['id']}", json={"telefono": "1"}).status_code == 200
    assert client.get(f"/a/{spec_id}/clientes").json()["total"] == 4
    assert client.delete(f"/a/{spec_id}/clientes/{created.json()['id']}").status_code == 204
    assert client.get(f"/a/{spec_id}/facturas").status_code == 404
    assert client.get("/a/no_existe/spec").status_code == 404

    page = client.get(f"/a/{spec_id}")
    assert page.status_code == 200 and "text/html" in page.headers["content-type"]


def test_edit_bumps_version_and_migrates_locally(client):
    spec_id = propose(client).json()["spec_id"]
    client.post(f"/apps/{spec_id}/publish")

    r = client.post(f"/apps/{spec_id}/edit", json={"instruction": "agrega campo descuento a cotizaciones"})
    assert r.status_code == 200
    body = r.json()
    assert body["version"] == 2 and body["url"] == f"http://localhost:8000/a/{spec_id}"
    assert storage.load_spec(spec_id).version == 2

    # the local runtime picks up version 2 and its new column
    assert client.get(f"/a/{spec_id}/spec").json()["version"] == 2
    row = client.put(f"/a/{spec_id}/cotizaciones/1", json={"descuento": "50"}).json()
    assert row["descuento"] == "50.00"

    r = client.post(f"/a/{spec_id}/edit", json={"instruction": "quita campo notas"})
    assert r.status_code == 200 and r.json()["version"] == 3
    assert client.get(f"/a/{spec_id}/cotizaciones/1").json()["notas"]  # data kept

    r = client.post(f"/apps/{spec_id}/edit", json={"instruction": "hazlo bonito"})
    assert r.status_code == 422 and r.json()["error"]["code"] == "not_understood"


def test_edit_unpublished_spec_only_saves(client):
    spec_id = propose(client).json()["spec_id"]
    r = client.post(f"/apps/{spec_id}/edit", json={"instruction": "agrega campo descuento a cotizaciones"})
    assert r.status_code == 200 and r.json()["version"] == 2 and r.json()["url"] is None


def test_edit_goes_to_host_when_published_there(client, monkeypatch):
    spec_id = propose(client).json()["spec_id"]
    spec = storage.load_spec(spec_id)
    storage.save_spec(spec, url=f"https://host.example.test/a/{spec_id}")
    monkeypatch.setenv("BOND_HOST_URL", "https://host.example.test")
    config.reset_settings()
    calls = []

    def fake_edit_remote(app_id, instruction, *, run_id=None):
        calls.append((app_id, instruction))
        new = spec.model_copy(update={"version": 2})
        storage.save_spec(new, url=f"https://host.example.test/a/{app_id}")
        return routes_apps.publisher.PublishResult(
            url=f"https://host.example.test/a/{app_id}", app_id=app_id, version=2, mode="remote")

    monkeypatch.setattr(routes_apps.publisher, "edit_remote", fake_edit_remote)
    r = client.post(f"/apps/{spec_id}/edit", json={"instruction": "agrega campo descuento a cotizaciones"})
    assert r.status_code == 200 and r.json()["version"] == 2
    assert calls == [(spec_id, "agrega campo descuento a cotizaciones")]
