from bond.core.models import Field, FieldType, MiniAppSpec, Table, View, ViewKind
from bond.replace.validator import validate


def spec(tables, views=None, seed=None):
    views = views if views is not None else [
        View(name=f"{tables[0].name}_list", kind=ViewKind.list, table=tables[0].name, columns=None, title="L"),
        View(name=f"{tables[0].name}_form", kind=ViewKind.form, table=tables[0].name, columns=None, title="F")]
    return MiniAppSpec(id="t", name="T", description="", version=1, tables=tables, views=views, seed=seed or {})


def F(name, type=FieldType.text, **kw):
    return Field(name=name, label=name, type=type, **kw)


def test_valid_spec_has_no_errors():
    s = spec([Table(name="items", label="Items", fields=[F("nombre", required=True), F("precio", FieldType.money),
                                                        F("doble", FieldType.computed, formula="precio * 2")])])
    assert validate(s) == []


def test_bad_names_and_duplicates():
    s = spec([Table(name="Items", label="I", fields=[F("Nombre"), F("nombre"), F("nombre")])])
    msgs = " ".join(e.message for e in validate(s)).lower()
    assert "snake_case" in msgs or "nombre" in msgs
    assert len(validate(s)) >= 2


def test_ref_to_missing_table():
    s = spec([Table(name="items", label="I", fields=[F("cliente", FieldType.ref, ref_table="clientes")])])
    assert any("clientes" in e.message for e in validate(s))


def test_formula_cycle_and_unparseable():
    s = spec([Table(name="items", label="I", fields=[F("a", FieldType.computed, formula="b + 1"),
                                                    F("b", FieldType.computed, formula="a + 1"),
                                                    F("c", FieldType.computed, formula="(((")])])
    errs = validate(s)
    assert any("ciclo" in e.message.lower() for e in errs)
    assert any(e.path.endswith("c") or "c" in e.path for e in errs)


def test_select_needs_options_and_limits():
    s = spec([Table(name="items", label="I", fields=[F("estado", FieldType.select, options=[])])])
    assert validate(s)
    many = spec([Table(name="items", label="I", fields=[F(f"f{i}") for i in range(31)])])
    assert validate(many)
    tables = [Table(name=f"t{i}", label="t", fields=[F("x")]) for i in range(9)]
    assert validate(spec(tables))


def test_first_table_needs_list_and_form_views():
    s = spec([Table(name="items", label="I", fields=[F("x")])], views=[])
    assert validate(s)


def test_seed_must_match_schema():
    s = spec([Table(name="items", label="I", fields=[F("x")])], seed={"otra": [{"x": 1}], "items": [{"y": 2}]})
    errs = validate(s)
    assert len(errs) >= 2
