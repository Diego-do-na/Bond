import pytest
from fastapi.testclient import TestClient

from bond.core import config
from bond.replace.examples.cotizador import get_example
from host.app import create_app

TOKEN = "test-service-token"
PUBLIC = "https://host.example.test"


@pytest.fixture
def client(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)  # nl_edit in dry mode
    config.reset_settings()
    app = create_app(database_url="sqlite://", token=TOKEN, public_url=PUBLIC, web_dist=tmp_path / "no-dist")
    with TestClient(app) as c:
        yield c
    app.state.db.dispose()
    config.reset_settings()


def spec_json(spec_id="cotizaciones_ab12cd"):
    spec = get_example("cotizaciones").model_copy(update={"id": spec_id})
    return spec.model_dump(mode="json")


def publish(client, spec=None, seed=None, token=TOKEN):
    spec = spec or spec_json()
    body = {"spec": spec, "seed": spec["seed"] if seed is None else seed}
    headers = {"X-Bond-Token": token} if token else {}
    return client.post("/apps", json=body, headers=headers)


def test_health(client):
    assert client.get("/health").json() == {"status": "ok"}


@pytest.mark.parametrize("token", [None, "wrong-token"])
def test_publish_without_valid_token_is_401(client, token):
    r = publish(client, token=token)
    assert r.status_code == 401
    assert r.json()["error"]["code"] == "unauthorized"


def test_publish_refused_when_host_has_no_token(tmp_path):
    app = create_app(database_url="sqlite://", token="", public_url=PUBLIC, web_dist=tmp_path)
    r = publish(TestClient(app), token="")
    assert r.status_code == 401


def test_publish_creates_app_and_returns_url(client):
    r = publish(client)
    assert r.status_code == 201
    assert r.json() == {"id": "cotizaciones_ab12cd", "app_id": "cotizaciones_ab12cd", "version": 1,
                        "url": f"{PUBLIC}/a/cotizaciones_ab12cd"}
    spec = client.get("/apps/cotizaciones_ab12cd/spec").json()
    assert spec["name"] == "Cotizador" and spec["version"] == 1
    assert [n["view"] for n in client.get("/apps/cotizaciones_ab12cd/nav").json()] == [
        "cotizaciones_list", "clientes_list", "productos_list"]
    form = client.get("/apps/cotizaciones_ab12cd/views/cotizaciones_form").json()
    assert form["subforms"][0]["table"] == "partidas"
    quote = client.get("/apps/cotizaciones_ab12cd/cotizaciones/1").json()
    assert quote["total"] == "6729.74"  # seed loaded, computed on read


def test_republish_bumps_version_and_keeps_data(client):
    publish(client)
    client.post("/apps/cotizaciones_ab12cd/clientes", json={"nombre": "Nuevo cliente"})
    r = publish(client)
    assert r.json()["version"] == 2
    assert client.get("/apps/cotizaciones_ab12cd/clientes").json()["total"] == 4  # no reseed, no loss


def test_invalid_spec_is_rejected(client):
    bad = spec_json()
    bad["tables"][0]["name"] = "Clientes Mal"
    r = publish(client, spec=bad)
    assert r.status_code == 422 and r.json()["error"]["code"] == "invalid_spec"
    r = publish(client, spec=spec_json("../evil"))
    assert r.status_code == 422


def test_crud_productos(client):
    publish(client)
    base = "/apps/cotizaciones_ab12cd/productos"
    listed = client.get(base).json()
    assert listed["total"] == 5 and listed["rows"][0]["precio"] == "3500.00"

    r = client.post(base, json={"nombre": "Sticker", "precio": "12.5", "unidad": "pza"})
    assert r.status_code == 201
    new = r.json()
    assert new["id"] == 6 and new["precio"] == "12.50"

    r = client.put(f"{base}/6", json={"precio": "15"})
    assert r.status_code == 200 and r.json()["precio"] == "15.00"
    assert client.get(base, params={"q": "stick"}).json()["total"] == 1

    r = client.post(base, json={"nombre": "Sin precio", "unidad": "pza"})
    assert r.status_code == 422
    body = r.json()["error"]
    assert body["code"] == "validation_error" and body["fields"] == [{"field": "precio", "message": "Es obligatorio."}]

    assert client.delete(f"{base}/6").status_code == 204
    assert client.get(f"{base}/6").status_code == 404
    r = client.delete(f"{base}/1")  # used by partidas
    assert r.status_code == 422 and "Partidas" in r.json()["error"]["message"]


def test_unknown_app_table_and_view_are_404(client):
    publish(client)
    assert client.get("/apps/no_existe/spec").status_code == 404
    assert client.get("/apps/cotizaciones_ab12cd/facturas").status_code == 404
    r = client.get("/apps/cotizaciones_ab12cd/views/no_existe")
    assert r.status_code == 404 and r.json()["error"]["code"] == "not_found"


def test_edit_bumps_version_and_migrates(client):
    publish(client)
    r = client.post("/apps/cotizaciones_ab12cd/edit", json={"instruction": "agrega campo descuento a cotizaciones"})
    assert r.status_code == 200
    body = r.json()
    assert body["version"] == 2 and body["spec"]["version"] == 2 and body["url"] == f"{PUBLIC}/a/cotizaciones_ab12cd"
    assert client.get("/apps/cotizaciones_ab12cd/spec").json()["version"] == 2

    r = client.put("/apps/cotizaciones_ab12cd/cotizaciones/1", json={"descuento": "100"})
    assert r.status_code == 200 and r.json()["descuento"] == "100.00"

    r = client.post("/apps/cotizaciones_ab12cd/edit", json={"instruction": "quita campo notas"})
    assert r.json()["version"] == 3
    notas = next(f for t in r.json()["spec"]["tables"] for f in t["fields"] if f["name"] == "notas")
    assert notas["hidden"] is True
    assert client.get("/apps/cotizaciones_ab12cd/cotizaciones/1").json()["notas"]  # data kept


def test_edit_not_understood_and_empty(client):
    publish(client)
    r = client.post("/apps/cotizaciones_ab12cd/edit", json={"instruction": "hazlo bonito"})
    assert r.status_code == 422 and r.json()["error"]["code"] == "not_understood"
    r = client.post("/apps/cotizaciones_ab12cd/edit", json={"instruction": " "})
    assert r.status_code == 422


def test_cors_open_for_get(client):
    r = client.options("/health", headers={"Origin": "https://cualquiera.example.com",
                                           "Access-Control-Request-Method": "GET"})
    assert r.headers["access-control-allow-origin"] == "*"


def test_serves_runtime_when_dist_exists(tmp_path):
    dist = tmp_path / "dist"
    (dist / "assets").mkdir(parents=True)
    (dist / "index.html").write_text("<html>runtime</html>", encoding="utf-8")
    (dist / "assets" / "app.js").write_text("console.log(1)", encoding="utf-8")
    (dist / "favicon.svg").write_text("<svg/>", encoding="utf-8")
    c = TestClient(create_app(database_url="sqlite://", token=TOKEN, public_url=PUBLIC, web_dist=dist))
    assert "runtime" in c.get("/").text
    assert "runtime" in c.get("/a/cotizaciones_ab12cd").text
    assert "runtime" in c.get("/a/cotizaciones_ab12cd/productos/3").text
    assert c.get("/assets/app.js").text == "console.log(1)"
    assert c.get("/favicon.svg").status_code == 200
    assert c.get("/..%2Fsecret").status_code == 404
    assert c.get("/health").json() == {"status": "ok"}



def test_contract_with_bond_core_publish(client, monkeypatch):
    """bond.replace.publish (bond-core side) talks to this host as documented."""
    from bond.core import storage
    from bond.replace import publish as pub

    monkeypatch.setenv("BOND_HOST_URL", PUBLIC)
    monkeypatch.setenv("BOND_HOST_TOKEN", TOKEN)
    config.reset_settings()
    storage.init_db("sqlite:///:memory:")
    monkeypatch.setattr(pub, "_new_client", lambda timeout: client)
    monkeypatch.setattr(client, "close", lambda: None)  # publish closes its client after each call

    spec = get_example("cotizaciones").model_copy(update={"id": "cotizaciones_c0ffee"})
    result = pub.publish(spec, run_id="run-1")
    assert result.mode == "remote" and result.url == f"{PUBLIC}/a/cotizaciones_c0ffee"

    edited = pub.edit_remote("cotizaciones_c0ffee", "agrega campo descuento a cotizaciones")
    assert edited.version == 2 and edited.url == result.url
