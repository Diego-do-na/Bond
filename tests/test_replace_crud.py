import json

import pytest
from sqlalchemy import create_engine
from sqlalchemy.pool import StaticPool

from bond.replace import crud
from bond.replace.crud import NotFoundError, ValidationError
from bond.replace.engine import load_seed, materialize
from bond.replace.examples.cotizador import COTIZADOR


@pytest.fixture
def appdb():
    engine = create_engine("sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False})
    db = materialize(COTIZADOR, engine)
    yield db
    engine.dispose()


@pytest.fixture
def seeded(appdb):
    load_seed(appdb)
    return appdb


def basics(db):
    cliente = crud.create_row(db, "clientes", {"nombre": "Taller Uno", "correo": "a@taller.example.com"})
    logo = crud.create_row(db, "productos", {"nombre": "Logo", "precio": "3500.00", "unidad": "srv"})
    hora = crud.create_row(db, "productos", {"nombre": "Hora", "precio": "650", "unidad": "hr"})
    return cliente, logo, hora


def test_quote_with_two_lines_has_exact_totals(appdb):
    cliente, logo, hora = basics(appdb)
    quote = crud.create_row(appdb, "cotizaciones",
                            {"cliente": cliente["id"], "fecha": "2026-12-10", "estado": "borrador"})
    assert quote["subtotal"] == "0.00" and quote["total"] == "0.00"

    crud.create_row(appdb, "partidas", {"cotizacion": quote["id"], "producto": logo["id"],
                                        "cantidad": 1, "precio_unitario": "3500.00"})
    line = crud.create_row(appdb, "partidas", {"cotizacion": quote["id"], "producto": hora["id"],
                                               "cantidad": "2.5", "precio_unitario": "650.10"})
    assert line["total"] == "1625.25" and line["cantidad"] == "2.50"

    quote = crud.get_row(appdb, "cotizaciones", quote["id"])
    assert quote["subtotal"] == "5125.25"
    assert quote["iva"] == "820.04"  # round(5125.25 * 0.16, 2) = 820.04
    assert quote["total"] == "5945.29"
    assert quote["fecha"] == "2026-12-10" and quote["cliente"] == cliente["id"]
    json.dumps(quote)  # JSON-ready


def test_seeded_quote_totals(seeded):
    quote = crud.get_row(seeded, "cotizaciones", 1)
    # 3500.00 + 5 * 280.00 + 2 * 450.75 = 5801.50; IVA 928.24
    assert (quote["subtotal"], quote["iva"], quote["total"]) == ("5801.50", "928.24", "6729.74")
    rows = crud.list_rows(seeded, "cotizaciones")
    assert [r["id"] for r in rows] == [1, 2]
    assert rows[1]["subtotal"] == "6001.25"  # 8 * 650.00 + 2.5 * 320.50


def test_missing_required_field(appdb):
    with pytest.raises(ValidationError) as info:
        crud.create_row(appdb, "productos", {"nombre": "Sin precio", "unidad": "pza"})
    assert info.value.errors == [{"field": "precio", "message": "Es obligatorio."}]
    assert str(info.value) == "Precio: Es obligatorio."


def test_missing_ref_target(appdb):
    with pytest.raises(ValidationError) as info:
        crud.create_row(appdb, "cotizaciones", {"cliente": 99, "fecha": "2026-12-10", "estado": "borrador"})
    assert info.value.errors[0]["field"] == "cliente"
    assert "Clientes" in info.value.errors[0]["message"]


def test_all_errors_reported_together_and_in_spanish(appdb):
    with pytest.raises(ValidationError) as info:
        crud.create_row(appdb, "productos", {"nombre": 5, "precio": "abc", "unidad": "litro", "color": "x"})
    fields = {e["field"]: e["message"] for e in info.value.errors}
    assert fields == {
        "color": "Campo desconocido.",
        "nombre": "Debe ser texto.",
        "precio": "Debe ser un número.",
        "unidad": "Debe ser una de estas opciones: pza, hr, kg, srv.",
    }
    assert "abc" not in str(info.value) and "litro" not in str(info.value)  # values never echoed


def test_money_and_date_rules(appdb):
    with pytest.raises(ValidationError, match="2 decimales"):
        crud.create_row(appdb, "productos", {"nombre": "X", "precio": "1.005", "unidad": "pza"})
    with pytest.raises(ValidationError, match="AAAA-MM-DD"):
        crud.create_row(appdb, "cotizaciones", {"cliente": basics(appdb)[0]["id"], "fecha": "10/12/2026",
                                                "estado": "borrador"})


def test_computed_values_are_ignored_on_write(seeded):
    line = crud.update_row(seeded, "partidas", 1, {"total": "1.00", "cantidad": 2})
    assert line["total"] == "7000.00"


def test_update_is_partial_and_cannot_empty_required(seeded):
    row = crud.update_row(seeded, "clientes", 1, {"telefono": "55 1111 2222"})
    assert row["nombre"] == "Cafetería La Esquina" and row["telefono"] == "55 1111 2222"
    with pytest.raises(ValidationError):
        crud.update_row(seeded, "clientes", 1, {"nombre": "  "})
    with pytest.raises(NotFoundError):
        crud.update_row(seeded, "clientes", 999, {"telefono": "1"})


def test_delete_refuses_referenced_rows(seeded):
    with pytest.raises(ValidationError, match="Partidas"):
        crud.delete_row(seeded, "productos", 1)
    crud.delete_row(seeded, "partidas", 1)
    crud.delete_row(seeded, "partidas", 2)
    quote = crud.get_row(seeded, "cotizaciones", 1)
    assert quote["subtotal"] == "901.50"
    crud.delete_row(seeded, "clientes", 3)  # nobody uses it
    with pytest.raises(NotFoundError):
        crud.get_row(seeded, "clientes", 3)


def test_search_paging_and_count(seeded):
    assert [r["nombre"] for r in crud.list_rows(seeded, "clientes", q="ESTUDIO")] == ["Estudio Nopal"]
    assert crud.count_rows(seeded, "clientes", q="ería") == 2
    assert crud.list_rows(seeded, "clientes", q="100%") == []  # % is literal
    page = crud.list_rows(seeded, "productos", limit=2, offset=2)
    assert [r["id"] for r in page] == [3, 4]
    assert crud.count_rows(seeded, "productos") == 5


def test_unknown_table_and_bad_ids(seeded):
    with pytest.raises(NotFoundError):
        crud.list_rows(seeded, "facturas")
    with pytest.raises(NotFoundError):
        crud.get_row(seeded, "clientes", "abc")
