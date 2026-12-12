"""Pruebas de Apps v2: plantillas, presupuesto real, comparativa, versiones y diff."""
from __future__ import annotations

import time
from datetime import date
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient

from bond.core import config, storage
from bond.core.models import Leak, LeakKind, Transaction
from bond.replace import compare as app_compare
from bond.replace import engine, templates, validator


@pytest.fixture()
def client(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    for key in ("ANTHROPIC_API_KEY", "BOND_SECRET", "BOND_HOST_URL", "BOND_HOST_TOKEN"):
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setenv("EMAIL_PROVIDER", "dry")
    monkeypatch.setenv("BOND_DB_URL", f"sqlite:///{tmp_path.as_posix()}/apps_v2.db")
    monkeypatch.setenv("OLLAMA_URL", "http://127.0.0.1:9")
    config.reset_settings()
    storage.init_db(config.get_settings().bond_db_url)

    from bond.api import routes_apps as v1_apps
    from bond.api.app import create_app

    with TestClient(create_app()) as c:
        yield c

    for host_app in v1_apps._local_hosts.values():
        host_app.state.db.dispose()
    v1_apps._local_hosts.clear()
    storage.init_db("sqlite:///:memory:")
    config.reset_settings()


def _seed_workspace_run() -> str:
    run_id = "run-apps-v2"
    storage.save_run(run_id, status="done", period_start=date(2026, 11, 1), period_end=date(2026, 11, 30))
    txs = [
        Transaction(
            id="tx-food-1",
            date=date(2026, 11, 5),
            description="UBER EATS",
            description_norm="uber eats",
            amount=Decimal("245.50"),
            merchant="Uber Eats",
            category="food",
            source="demo.csv",
            raw_hash="h1",
        ),
        Transaction(
            id="tx-super-1",
            date=date(2026, 11, 10),
            description="WALMART SUPER",
            description_norm="walmart super",
            amount=Decimal("1250.00"),
            merchant="Walmart",
            category="groceries",
            source="demo.csv",
            raw_hash="h2",
        ),
        Transaction(
            id="tx-sub-1",
            date=date(2026, 11, 12),
            description="ALEGRA",
            description_norm="alegra",
            amount=Decimal("449.00"),
            merchant="Alegra",
            category="software",
            source="demo.csv",
            raw_hash="h3",
        ),
        Transaction(
            id="tx-inc-1",
            date=date(2026, 11, 15),
            description="NOMINA",
            description_norm="nomina",
            amount=Decimal("-18000.00"),
            merchant="Nómina",
            category="income",
            source="demo.csv",
            raw_hash="h4",
        ),
    ]
    storage.save_transactions(run_id, txs)
    leak = Leak(
        id="LK-ALEGRA",
        kind=LeakKind.ghost_subscription,
        merchant="Alegra",
        monthly_amount=Decimal("449.00"),
        annual_amount=Decimal("5388.00"),
        confidence=0.9,
        evidence=["tx-sub-1"],
        summary="Pagas Alegra cada mes.",
        details={"category": "software"},
    )
    storage.save_leaks(run_id, [leak])
    return run_id


@pytest.mark.parametrize("family", templates.FAMILIES)
def test_every_template_validates_and_materializes(family, tmp_path):
    storage.init_db(f"sqlite:///{tmp_path.as_posix()}/tpl_{family}.db")
    spec = templates.build_template(family)
    assert validator.validate(spec) == []
    appdb = engine.materialize(spec, f"sqlite:///{tmp_path.as_posix()}/mat_{family}.db")
    counts = engine.load_seed(appdb)
    assert counts, f"la plantilla {family} debe sembrar datos"


def test_list_templates_route(client):
    r = client.get("/v2/apps/templates")
    assert r.status_code == 200, r.text
    items = r.json()["items"]
    families = [item["family"] for item in items]
    assert families == ["cotizador", "inventario", "agenda", "gastos_compartidos", "suscripciones", "presupuesto"]
    presupuesto_meta = next(item for item in items if item["family"] == "presupuesto")
    assert presupuesto_meta["uses_categories"] is True


def test_presupuesto_reflects_workspace_categories(client):
    _seed_workspace_run()
    r = client.post("/v2/apps/from-template", json={"family": "presupuesto", "name": "Mi presupuesto"})
    assert r.status_code == 201, r.text
    card = r.json()
    assert card["family"] == "presupuesto"
    assert card["name"] == "Mi presupuesto"
    assert card["version"] == 1
    assert card["url"] and card["url"].endswith(f"/a/{card['id']}")

    spec = storage.load_spec(card["id"])
    assert spec is not None
    rows_by_cat = {row["categoria"]: row for row in spec.seed["categorias"]}
    assert rows_by_cat["Comida"]["gasto_mes"] == "245.50"
    assert Decimal(rows_by_cat["Comida"]["meta"]) >= Decimal("245.50")
    assert rows_by_cat["Súper"]["gasto_mes"] == "1250.00"
    assert Decimal(rows_by_cat["Súper"]["meta"]) >= Decimal("1250.00")
    assert "Ingresos" not in rows_by_cat

    # Runtime local sirve las filas con el campo calculado `disponible`
    r_rows = client.get(f"/a/{card['id']}/categorias")
    assert r_rows.status_code == 200, r_rows.text
    runtime_rows = {row["categoria"]: row for row in r_rows.json()["rows"]}
    comida = runtime_rows["Comida"]
    assert Decimal(str(comida["gasto_mes"])) == Decimal("245.50")
    assert Decimal(str(comida["disponible"])) == Decimal(str(comida["meta"])) - Decimal(str(comida["gasto_mes"]))


def test_compare_honest_and_uses_user_leak(client):
    # Sin fugas: usa referencia por defecto
    for family in templates.FAMILIES:
        r = client.get(f"/v2/apps/compare/{family}")
        assert r.status_code == 200, r.text
        data = r.json()
        assert data["app_annual"] == "0.00"
        assert data["covers"] and data["missing"]
    cot = client.get("/v2/apps/compare/cotizador").json()
    assert any("CFDI" in item for item in cot["missing"])

    # Con fuga de Alegra en el workspace: toma el costo anual real del usuario
    storage.save_run("run-custom-alegra", status="done", period_start=date(2026, 11, 1), period_end=date(2026, 11, 30))
    storage.save_leaks(
        "run-custom-alegra",
        [
            Leak(
                id="LK-CUSTOM",
                kind=LeakKind.ghost_subscription,
                merchant="Alegra Pro",
                monthly_amount=Decimal("550.00"),
                annual_amount=Decimal("6600.00"),
                confidence=0.95,
                evidence=["tx-1"],
                summary="Suscripción activa.",
                details={"category": "software"},
            )
        ],
    )
    r = client.get("/v2/apps/compare/cotizador")
    assert r.status_code == 200, r.text
    assert r.json()["saas"] == "Alegra Pro"
    assert r.json()["saas_annual"] == "6600.00"
    assert app_compare.compare("cotizaciones")["saas"] == "Alegra Pro"


def test_versions_and_diff_show_added_field(client):
    created = client.post("/v2/apps/from-template", json={"family": "inventario"}).json()
    app_id = created["id"]

    # Listado incluye la app creada
    listed = client.get("/v2/apps")
    assert listed.status_code == 200
    assert any(item["id"] == app_id and item["family"] == "inventario" for item in listed.json()["items"])

    # v1 inicial
    v1 = client.get(f"/v2/apps/{app_id}/versions")
    assert v1.status_code == 200
    assert len(v1.json()["items"]) == 1
    assert v1.json()["items"][0]["version"] == 1
    assert v1.json()["items"][0]["author"] == "builder"

    # Editar con lenguaje natural (v1) agrega un campo y sube a v2
    edit = client.post(f"/apps/{app_id}/edit", json={"instruction": "agrega campo proveedor a productos"})
    assert edit.status_code == 200, edit.text
    assert edit.json()["version"] == 2

    versions = client.get(f"/v2/apps/{app_id}/versions").json()["items"]
    assert [v["version"] for v in versions] == [1, 2]
    assert versions[1]["author"] == "user"
    assert "proveedor" in versions[1]["summary"]

    # Diff por defecto (últimas dos versiones) y explícito
    diff_default = client.get(f"/v2/apps/{app_id}/diff")
    assert diff_default.status_code == 200, diff_default.text
    body = diff_default.json()
    assert body["from"] == 1 and body["to"] == 2
    assert "+          \"name\": \"proveedor\"" in body["unified"] or "+      \"name\": \"proveedor\"" in body["unified"] or "proveedor" in body["unified"]
    assert any(line.startswith("+") and "proveedor" in line for line in body["unified"].splitlines())

    diff_explicit = client.get(f"/v2/apps/{app_id}/diff?from=1&to=2")
    assert diff_explicit.status_code == 200
    assert diff_explicit.json() == body

    # 404 para app o versión inexistente
    assert client.get("/v2/apps/no_existe/versions").status_code == 404
    assert client.get("/v2/apps/no_existe/diff").status_code == 404
    assert client.get(f"/v2/apps/{app_id}/diff?from=1&to=99").status_code == 404


def test_demo_run_alegra_produces_and_publishes_cotizador(client):
    r = client.post("/runs", json={"demo": True})
    assert r.status_code == 202, r.text
    run_id = r.json()["run_id"]

    deadline = time.monotonic() + 30
    while True:
        status = client.get(f"/runs/{run_id}").json()["status"]
        if status in {"done", "failed"}:
            break
        assert time.monotonic() < deadline
        time.sleep(0.1)
    assert status == "done"

    actions = client.get(f"/runs/{run_id}/actions").json()
    replace_action = next((a for a in actions if a["kind"] == "replace_with_miniapp"), None)
    assert replace_action is not None, f"faltó acción replace_with_miniapp en demo: {[a['kind'] for a in actions]}"

    propose = client.post("/apps/propose", json={"run_id": run_id, "leak_id": replace_action["leak_id"]})
    assert propose.status_code == 200, propose.text
    spec_id = propose.json()["spec_id"]

    pub = client.post(f"/apps/{spec_id}/publish", json={"run_id": run_id})
    assert pub.status_code == 200, pub.text
    assert pub.json()["mode"] == "local"
    assert pub.json()["url"].endswith(f"/a/{spec_id}")

    # El runtime local sirve el cotizador y /v2/apps lo lista
    runtime_spec = client.get(f"/a/{spec_id}/spec")
    assert runtime_spec.status_code == 200
    assert runtime_spec.json()["id"] == spec_id

    v2_apps = client.get("/v2/apps").json()["items"]
    card = next((item for item in v2_apps if item["id"] == spec_id), None)
    assert card is not None
    assert card["family"] == "cotizador"
    assert card["url"] == pub.json()["url"]
