"""insights/categorize.py and /v2/categories. No network."""
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from bond.api.app import create_app
from bond.api.v2.schemas import CATEGORIES
from bond.core import storage
from bond.ingest.pipeline import load_files
from bond.insights import categorize as cat
from tests.helpers import tx

SYNTHETIC = Path(__file__).resolve().parents[1] / "data" / "synthetic"

# Expected labels, written by hand and independent of the classifier code.
EXPECTED_BY_MERCHANT = {
    "Domino's": "Comida", "Starbucks": "Comida",
    "AWS": "Suscripciones", "Alegra": "Suscripciones", "Apple Music": "Suscripciones",
    "Canva": "Suscripciones", "Disney+": "Suscripciones", "HBO Max": "Suscripciones",
    "Microsoft 365": "Suscripciones", "Netflix": "Suscripciones", "Spotify": "Suscripciones",
    "Duolingo": "Educación",
    "CFE": "Servicios", "Telcel": "Servicios",
    "Chedraui": "Súper", "La Comer": "Súper", "OXXO": "Súper", "Soriana": "Súper", "Walmart": "Súper",
    "Comisión bancaria": "Comisiones",
    "Farmacia": "Salud", "Sports World": "Salud",
    "Nómina": "Ingresos", "SPEI recibido": "Ingresos",
    "Pemex": "Transporte", "Uber": "Transporte",
}
EXPECTED_BY_DESCRIPTION = {  # lines without merchant
    "SPEI A MARIA GOMEZ RUIZ CLABE 012180001234567897": "Transferencias",
    "TRANSF DE JUAN PEREZ LOPEZ": "Transferencias",
    "DEPOSITO ANA LUISA TORRES": "Ingresos",
    "PAGO TDC 4152313412345678": "Otros",
    "REF MARIA.GOMEZ@EXAMPLE.COM": "Otros",
    "TEL 3312345678": "Otros",
    "RFC GORM900101AB3": "Otros",
}


@pytest.fixture(autouse=True)
def memory_db():
    storage.init_db("sqlite:///:memory:")
    cat.reset()
    yield
    storage.init_db("sqlite:///:memory:")
    cat.reset()


@pytest.fixture(scope="module")
def corpus():
    return load_files(sorted(SYNTHETIC.glob("2026-*.csv"))).transactions


def expected(t):
    return EXPECTED_BY_MERCHANT[t.merchant] if t.merchant else EXPECTED_BY_DESCRIPTION[t.description]


def save(txs, run_id="r1"):
    storage.save_run(run_id, status="done")
    storage.save_transactions(run_id, txs)


def test_accuracy_on_synthetic(corpus):
    model = cat.Categorizer(training=corpus)
    hits = sum(model.categorize(t)["category"] == expected(t) for t in corpus)
    assert hits / len(corpus) >= 0.85
    for t in corpus:
        assert model.categorize(t)["category"] in CATEGORIES


def test_result_shape_and_explain(corpus):
    model = cat.Categorizer(training=corpus)
    by_source = {}
    for t in corpus:
        r = model.categorize(t)
        assert set(r) == {"category", "source", "confidence", "explain"}
        assert 0 <= r["confidence"] <= 1
        assert r["explain"]["method"] and "\n" not in r["explain"]["method"]
        assert r["explain"]["short"] and r["explain"]["detail"]
        by_source.setdefault(r["source"], r)
    assert {"rule", "model"} <= set(by_source)
    # the trace never carries free text from the description
    for r in by_source.values():
        assert all("description" not in step["input"] for step in r["explain"]["trace"])


def test_negative_amounts_are_income_or_transfer():
    model = cat.Categorizer()
    assert model.categorize(tx("2026-11-01", "-9000.00", "NOMINA EMPRESA SA"))["category"] == "Ingresos"
    assert model.categorize(tx("2026-11-02", "-500.00", "SPEI ENVIADO DEVUELTO"))["category"] in ("Ingresos", "Transferencias")
    assert model.categorize(tx("2026-11-03", "-100.00", "TRANSF DE PEDRO"))["category"] == "Transferencias"
    assert model.categorize(tx("2026-11-04", "-100.00", "COSA RARA"))["category"] == "Ingresos"


def test_low_confidence_goes_to_otros(corpus):
    r = cat.Categorizer(training=corpus).categorize(tx("2026-11-05", "55.00", "### 998 ///"))
    assert r["category"] == "Otros" and r["source"] == "model" and r["confidence"] < 0.45


def test_naive_bayes_learns_from_override_without_merchant():
    first = tx("2026-11-01", "120.00", "TAQUERIA EL GUERO CENTRO")
    second = tx("2026-11-09", "95.00", "TAQUERIA EL GUERO SUR")
    base = [first, second, tx("2026-11-02", "300.00", "SORIANA SUC 5"), tx("2026-11-03", "50.00", "UBER TRIP")]
    before = cat.Categorizer(training=base).categorize(second)
    assert before["category"] != "Comida"
    after = cat.Categorizer(
        training=base, overrides=[cat.Override(first.id, "Comida")]
    ).categorize(second)
    assert after["category"] == "Comida" and after["source"] == "model"
    assert "Naive Bayes" in after["explain"]["method"]


def test_set_override_changes_similar_transactions():
    lines = [tx(f"2026-11-{d:02d}", "80.00", f"TAQUERIA EL GUERO SUC {d}") for d in (1, 8, 15)]
    other = tx("2026-11-20", "10.00", "UBER TRIP")
    save(lines + [other])
    previous = cat.categorize(lines[0])["category"]
    assert previous != "Comida"
    assert all(cat.categorize(t)["category"] == previous for t in lines)
    outcome = cat.set_override(lines[0], "Comida", apply_to_merchant=True)
    assert outcome == {"previous_category": previous, "similar_updated": 2}
    assert cat.categorize(lines[0])["source"] == "override"
    assert [cat.categorize(t)["category"] for t in lines] == ["Comida"] * 3
    assert cat.categorize(other)["category"] == "Transporte"
    assert "Corrección" in cat.categorize(lines[0])["explain"]["method"]


def test_override_single_transaction_only():
    a = tx("2026-11-01", "80.00", "PAPELERIA LA ESTRELLA")
    b = tx("2026-11-02", "90.00", "OXXO CENTRO")
    save([a, b])
    cat.set_override(b, "Comida", apply_to_merchant=False)
    assert cat.categorize(b)["category"] == "Comida"
    assert cat.categorize(a)["source"] != "override"


def test_set_override_rejects_unknown_category():
    t = tx("2026-11-01", "80.00", "OXXO")
    save([t])
    with pytest.raises(ValueError):
        cat.set_override(t, "Mascotas")


def test_api_categories_and_patch(corpus):
    save(corpus)
    client = TestClient(create_app())
    body = client.get("/v2/categories", params={"period": "month", "ref": "2026-11"}).json()
    names = [i["name"] for i in body["items"]]
    assert names == list(CATEGORIES)  # all 13, in taxonomy order
    assert sum(i["tx_count"] for i in body["items"]) > 0

    target = next(t for t in corpus if t.merchant == "Starbucks")
    res = client.patch(f"/v2/transactions/{target.id}/category", json={"category": "Entretenimiento"})
    assert res.status_code == 200
    out = res.json()
    assert out["category"] == "Entretenimiento" and out["previous_category"] == "Comida"
    assert out["learned"] is True and out["similar_updated"] == 11
    year = client.get("/v2/categories", params={"period": "year", "ref": "2026"}).json()["items"]
    assert next(i for i in year if i["name"] == "Entretenimiento")["tx_count"] >= 12

    single = next(t for t in corpus if t.merchant == "Walmart")
    res = client.patch(f"/v2/transactions/{single.id}/category",
                       json={"category": "Compras", "apply_to_merchant": False})
    assert res.json()["similar_updated"] == 0


def test_api_errors(corpus):
    client = TestClient(create_app())
    assert client.get("/v2/categories").status_code == 404
    save(corpus)
    assert client.get("/v2/categories", params={"period": "month", "ref": "2026-13"}).status_code == 422
    assert client.patch("/v2/transactions/nope/category", json={"category": "Comida"}).status_code == 404
    assert client.patch("/v2/transactions/nope/category", json={"category": "Mascotas"}).status_code == 422
