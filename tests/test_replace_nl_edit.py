import pytest
from sqlalchemy import create_engine, inspect
from sqlalchemy.pool import StaticPool

from bond.core import config, llm, storage
from bond.core.models import (
    AddField,
    Field,
    FieldType,
    MiniAppSpec,
    RemoveField,
    SpecDiff,
)
from bond.replace import crud
from bond.replace.engine import load_seed, materialize
from bond.replace.examples.cotizador import get_example
from bond.replace.migrate import apply_migration, plan_migration
from bond.replace.nl_edit import ProposedDiff, apply_diff, is_hidden, propose_diff
from bond.replace.validator import SpecValidationError


@pytest.fixture
def dry(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    config.reset_settings()
    yield monkeypatch
    config.reset_settings()


@pytest.fixture
def spec():
    return get_example("cotizaciones")


def field(spec, table, name):
    return next(f for t in spec.tables if t.name == table for f in t.fields if f.name == name)


def test_add_descuento_gives_version_2_and_money_field(dry, spec):
    diff = propose_diff(spec, "agrega campo descuento a cotizaciones")
    new = apply_diff(spec, diff)
    assert new.version == 2 and spec.version == 1
    descuento = field(new, "cotizaciones", "descuento")
    assert descuento.type == FieldType.money and descuento.label == "Descuento"
    assert not any(f.name == "descuento" for f in spec.tables[2].fields)  # original untouched


def test_remove_notas_hides_it(dry, spec):
    new = apply_diff(spec, propose_diff(spec, "quita campo notas"))
    notas = field(new, "cotizaciones", "notas")
    assert is_hidden(notas) and not notas.required
    assert all("notas" not in (v.columns or []) for v in new.views if v.table == "cotizaciones")
    # hidden survives JSON round trips (storage)
    again = MiniAppSpec.model_validate_json(new.model_dump_json())
    assert is_hidden(field(again, "cotizaciones", "notas"))
    assert not is_hidden(field(spec, "cotizaciones", "notas"))


def test_hidden_survives_storage(dry, spec):
    storage.init_db("sqlite:///:memory:")
    new = apply_diff(spec, propose_diff(spec, "quita campo notas"))
    storage.save_spec(new)
    assert is_hidden(field(storage.load_spec(spec.id), "cotizaciones", "notas"))


def test_invalid_spec_after_diff_raises_and_keeps_original(dry, spec):
    before = spec.model_dump_json()
    bad = SpecDiff(add_fields=[AddField(table="cotizaciones",
                                        field=Field(name="Mal Nombre", label="X", type=FieldType.text))])
    with pytest.raises(SpecValidationError) as info:
        apply_diff(spec, bad)
    assert "snake_case" in str(info.value)
    assert spec.model_dump_json() == before and spec.version == 1


@pytest.mark.parametrize("diff", [
    SpecDiff(add_fields=[AddField(table="facturas", field=Field(name="x", label="X", type=FieldType.text))]),
    SpecDiff(add_fields=[AddField(table="cotizaciones", field=Field(name="fecha", label="F", type=FieldType.date))]),
    SpecDiff(remove_fields=[RemoveField(table="clientes", field_name="no_existe")]),
])
def test_diff_naming_missing_or_duplicate_things_is_rejected(spec, diff):
    with pytest.raises(SpecValidationError):
        apply_diff(spec, diff)


def test_rename_changes_label_only(dry, spec):
    new = apply_diff(spec, propose_diff(spec, "renombra notas a Comentarios"))
    notas = field(new, "cotizaciones", "notas")
    assert notas.label == "Comentarios" and notas.name == "notas"


def test_readding_a_hidden_field_shows_it_again(dry, spec):
    hidden = apply_diff(spec, propose_diff(spec, "quita campo notas"))
    shown = apply_diff(hidden, propose_diff(hidden, "agrega campo notas a cotizaciones"))
    assert shown.version == 3 and not is_hidden(field(shown, "cotizaciones", "notas"))


@pytest.mark.parametrize("instruction,table,name,kind", [
    ("agrega el campo fecha de entrega a cotizaciones", "cotizaciones", "fecha_de_entrega", FieldType.date),
    ("añade campo anticipo tipo dinero en cotizaciones", "cotizaciones", "anticipo", FieldType.money),
    ("agrega campo urgente de tipo sí/no a cotizaciones", "cotizaciones", "urgente", FieldType.bool),
    ("agrega campo piezas número a partidas", "partidas", "piezas", FieldType.number),
    ("Agrega campo Comentario", "clientes", "comentario", FieldType.text),
])
def test_dry_add_variants(dry, spec, instruction, table, name, kind):
    diff = propose_diff(spec, instruction)
    (add,) = diff.add_fields
    assert (add.table, add.field.name, add.field.type) == (table, name, kind)
    apply_diff(spec, diff)


def test_dry_not_understood_gives_empty_diff_with_reason(dry, spec):
    for text in ("haz que se vea bonito", "", "agrega campo color a facturas"):
        diff = propose_diff(spec, text)
        assert isinstance(diff, ProposedDiff) and isinstance(diff, SpecDiff)
        assert not (diff.add_fields or diff.remove_fields or diff.rename or diff.add_tables or diff.change_views)
        assert diff.reason_es


def test_live_sends_spec_and_parses_answer(dry, spec):
    dry.setenv("ANTHROPIC_API_KEY", "test-key-not-real")
    config.reset_settings()
    calls = []

    def complete(prompt, **kwargs):
        calls.append((prompt, kwargs))
        return llm.LLMResult(json={"add_fields": [{"table": "cotizaciones", "field": {
            "name": "vigencia_dias", "label": "Vigencia (días)", "type": "number"}}],
            "reason_es": "Agrego la vigencia."})

    dry.setattr(llm, "complete", complete)
    diff = propose_diff(spec, "ponle una vigencia en días a las cotizaciones", run_id="r1")
    prompt, kwargs = calls[0]
    assert '"name": "cotizaciones"' in prompt and "vigencia en días" in prompt
    assert "laesquina" not in prompt  # no seed
    assert kwargs["tier"] == "standard" and kwargs["already_redacted"] is True and kwargs["run_id"] == "r1"
    assert diff.add_fields[0].field.name == "vigencia_dias" and diff.reason_es == "Agrego la vigencia."


def test_live_api_error_gives_empty_diff(dry, spec):
    dry.setenv("ANTHROPIC_API_KEY", "test-key-not-real")
    config.reset_settings()

    def fail(*args, **kwargs):
        raise llm.LLMError("boom")

    dry.setattr(llm, "complete", fail)
    diff = propose_diff(spec, "agrega campo descuento a cotizaciones")
    assert not diff.add_fields and diff.reason_es


def test_migration_adds_columns_and_keeps_data(dry, spec):
    engine = create_engine("sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False})
    appdb = materialize(spec, engine)
    load_seed(appdb)
    new = apply_diff(spec, propose_diff(spec, "agrega campo descuento a cotizaciones"))
    new = apply_diff(new, propose_diff(new, "quita campo notas"))

    plan = plan_migration(spec, new)
    assert plan == ["ALTER TABLE app_cotizador_cotizaciones ADD COLUMN descuento NUMERIC(18, 2)"]

    migrated = apply_migration(appdb, spec, new)
    columns = {c["name"] for c in inspect(engine).get_columns("app_cotizador_cotizaciones")}
    assert {"descuento", "notas"} <= columns  # hidden field keeps its column
    row = crud.get_row(migrated, "cotizaciones", 1)
    assert row["notas"] == "Entrega en 10 días hábiles." and row["descuento"] is None
    assert row["total"] == "6729.74"


def test_plan_for_new_table_and_bad_migrations(dry, spec):
    diff = ProposedDiff.model_validate({"add_tables": [{"name": "pagos", "label": "Pagos", "fields": [
        {"name": "cotizacion", "label": "Cotización", "type": "ref", "ref_table": "cotizaciones"},
        {"name": "monto", "label": "Monto", "type": "money"}]}]})
    new = apply_diff(spec, diff)
    plan = plan_migration(spec, new)
    assert len(plan) == 1 and plan[0].startswith("CREATE TABLE app_cotizador_pagos")

    engine = create_engine("sqlite://")
    appdb = materialize(spec, engine)
    with pytest.raises(SpecValidationError):
        apply_migration(appdb, spec, spec)  # same version
    with pytest.raises(SpecValidationError):
        apply_migration(appdb, spec, new.model_copy(update={"id": "otra"}))
