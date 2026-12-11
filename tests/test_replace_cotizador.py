from decimal import Decimal

from bond.replace.examples.cotizador import COTIZADOR, get_example
from bond.replace.formulas import evaluate, parse
from bond.replace.validator import validate


def test_cotizador_is_valid_and_has_4_tables():
    assert validate(COTIZADOR) == []
    assert [t.name for t in COTIZADOR.tables] == ["clientes", "productos", "cotizaciones", "partidas"]
    assert len(COTIZADOR.seed["clientes"]) == 3 and len(COTIZADOR.seed["productos"]) == 5
    assert len(COTIZADOR.seed["cotizaciones"]) == 2


def _field(table, name):
    t = next(t for t in COTIZADOR.tables if t.name == table)
    return next(f for f in t.fields if f.name == name)


def test_seed_totals_follow_formulas():
    partidas = COTIZADOR.seed["partidas"]
    total_f = parse(_field("partidas", "total").formula)
    for cot_idx in (1, 2):
        rows = [p for p in partidas if p["cotizacion"] == cot_idx]
        assert 2 <= len(rows) <= 3
        children = {"partidas": [{"total": evaluate(total_f, r)} for r in rows]}
        subtotal = evaluate(parse(_field("cotizaciones", "subtotal").formula), {}, children)
        iva = evaluate(parse(_field("cotizaciones", "iva").formula), {"subtotal": subtotal})
        total = evaluate(parse(_field("cotizaciones", "total").formula), {"subtotal": subtotal, "iva": iva})
        assert iva == (subtotal * Decimal("0.16")).quantize(Decimal("0.01"))
        assert total == subtotal + iva


def test_get_example_families():
    assert get_example("cotizaciones").id == "cotizador"
    for fam in ("agenda", "inventario", "crm", "formularios"):
        s = get_example(fam)
        assert validate(s) == [] and len(s.tables) >= 1
