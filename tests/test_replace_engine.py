from datetime import date
from decimal import Decimal

import pytest
from sqlalchemy import create_engine, inspect, select, text
from sqlalchemy.pool import StaticPool

from bond.core.models import Field, FieldType, Table
from bond.replace.engine import drop_app, load_seed, materialize, table_name
from bond.replace.examples.cotizador import get_example

TABLES = ["app_cotizador_clientes", "app_cotizador_productos",
          "app_cotizador_cotizaciones", "app_cotizador_partidas"]


@pytest.fixture
def engine():
    eng = create_engine("sqlite://", poolclass=StaticPool,
                        connect_args={"check_same_thread": False})
    yield eng
    eng.dispose()


def _columns(engine, name):
    return {c["name"] for c in inspect(engine).get_columns(name)}


def test_materialize_cotizador_creates_four_tables(engine):
    spec = get_example("cotizaciones")
    appdb = materialize(spec, engine)
    assert sorted(inspect(engine).get_table_names()) == sorted(TABLES)
    assert set(appdb.tables) == {"clientes", "productos", "cotizaciones", "partidas"}
    assert table_name("cotizador", "partidas") == "app_cotizador_partidas"


def test_column_mapping_and_computed_not_persisted(engine):
    appdb = materialize(get_example("cotizaciones"), engine)
    cot = _columns(engine, "app_cotizador_cotizaciones")
    assert {"id", "created_at", "updated_at", "cliente", "fecha", "notas", "estado"} <= cot
    assert not {"subtotal", "iva", "total"} & cot
    assert "total" not in _columns(engine, "app_cotizador_partidas")
    precio = appdb.tables["productos"].c.precio.type
    assert (precio.precision, precio.scale) == (18, 2)
    cantidad = appdb.tables["partidas"].c.cantidad.type
    assert (cantidad.precision, cantidad.scale) == (18, 4)
    fks = inspect(engine).get_foreign_keys("app_cotizador_partidas")
    assert {fk["referred_table"] for fk in fks} == {"app_cotizador_cotizaciones",
                                                     "app_cotizador_productos"}


def test_load_seed_inserts_rows(engine):
    spec = get_example("cotizaciones")
    appdb = materialize(spec, engine)
    counts = load_seed(appdb)
    assert counts == {"clientes": 3, "productos": 5, "cotizaciones": 2, "partidas": 5}
    with engine.connect() as conn:
        partidas = appdb.tables["partidas"]
        rows = conn.execute(select(partidas).order_by(partidas.c.id)).mappings().all()
        assert len(rows) == 5
        assert rows[4]["cantidad"] == Decimal("2.5")
        assert rows[4]["precio_unitario"] == Decimal("320.50")
        assert rows[0]["cotizacion"] == 1 and rows[0]["created_at"] is not None
        cot = conn.execute(select(appdb.tables["cotizaciones"]).where(
            appdb.tables["cotizaciones"].c.id == 2)).mappings().one()
        assert cot["fecha"] == date(2026, 12, 5) and cot["cliente"] == 2


def test_load_seed_respects_ref_order_regardless_of_dict_order(engine):
    spec = get_example("cotizaciones")
    reversed_seed = dict(reversed(list(spec.seed.items())))
    appdb = materialize(spec, engine)
    with engine.connect() as conn:
        conn.execute(text("PRAGMA foreign_keys=ON"))
    load_seed(appdb, reversed_seed)
    with engine.connect() as conn:
        assert conn.execute(text("SELECT count(*) FROM app_cotizador_partidas")).scalar() == 5


def test_load_seed_rejects_unknown_field(engine):
    appdb = materialize(get_example("cotizaciones"), engine)
    with pytest.raises(ValueError):
        load_seed(appdb, {"clientes": [{"id": 1, "nombre": "X", "fax": "1"}]})


def test_materialize_is_idempotent_and_adds_new_column(engine):
    spec = get_example("cotizaciones")
    appdb = materialize(spec, engine)
    load_seed(appdb)

    again = materialize(spec, engine)
    assert sorted(inspect(engine).get_table_names()) == sorted(TABLES)

    v2 = spec.model_copy(deep=True)
    v2.version = 2
    cot = next(t for t in v2.tables if t.name == "cotizaciones")
    cot.fields.append(Field(name="descuento", label="Descuento", type=FieldType.money))
    v2.tables.append(Table(name="notas_internas", label="Notas internas", fields=[
        Field(name="cotizacion", label="Cotización", type=FieldType.ref, ref_table="cotizaciones"),
        Field(name="urgente", label="Urgente", type=FieldType.bool),
    ]))
    migrated = materialize(v2, engine)

    assert "descuento" in _columns(engine, "app_cotizador_cotizaciones")
    assert "app_cotizador_notas_internas" in inspect(engine).get_table_names()
    with engine.begin() as conn:
        t = migrated.tables["cotizaciones"]
        rows = conn.execute(select(t.c.id, t.c.descuento).order_by(t.c.id)).all()
        assert rows == [(1, None), (2, None)]  # existing data kept
        conn.execute(t.update().where(t.c.id == 1).values(descuento=Decimal("100.00")))
        assert conn.execute(select(t.c.descuento).where(t.c.id == 1)).scalar() == Decimal("100.00")
    assert again.tables.keys() == appdb.tables.keys()


def test_reserved_field_name_and_unknown_ref_raise(engine):
    spec = get_example("crm")
    bad = spec.model_copy(deep=True)
    bad.tables[0].fields.append(Field(name="id", label="Id", type=FieldType.text))
    with pytest.raises(ValueError):
        materialize(bad, engine)
    bad = spec.model_copy(deep=True)
    bad.tables[0].fields.append(Field(name="x", label="X", type=FieldType.ref, ref_table="nope"))
    with pytest.raises(ValueError):
        materialize(bad, engine)


def test_drop_app_removes_tables(engine):
    appdb = materialize(get_example("cotizaciones"), engine)
    drop_app(appdb)
    assert inspect(engine).get_table_names() == []
