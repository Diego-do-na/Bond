from decimal import Decimal

import pytest

from bond.replace.formulas import FormulaError, evaluate, fields_referenced, parse


def ev(expr, row=None, children=None):
    return evaluate(parse(expr), row or {}, children or {})


def test_arithmetic_and_precedence():
    assert ev("2 + 3 * 4") == Decimal("14")
    assert ev("(2 + 3) * 4") == Decimal("20")
    assert ev("10 / 4") == Decimal("2.5")


def test_fields_and_round():
    assert ev("cantidad * precio_unitario", {"cantidad": 3, "precio_unitario": "199.99"}) == Decimal("599.97")
    assert ev("round(subtotal * 0.16, 2)", {"subtotal": "599.97"}) == Decimal("96.00")


def test_sum_over_children():
    children = {"partidas": [{"total": "100.00"}, {"total": "250.50"}]}
    assert ev("sum(partidas.total)", {}, children) == Decimal("350.50")
    assert ev("sum(partidas.total) * 1.16", {}, children) == Decimal("406.58")


def test_division_by_zero_is_zero_and_unknown_field_errors():
    assert ev("total / cantidad", {"total": 10, "cantidad": 0}) == Decimal("0")
    with pytest.raises(FormulaError) as e:
        ev("precio * 2", {})
    assert "precio" in str(e.value)


def test_fields_referenced_and_no_eval():
    assert fields_referenced("round(subtotal * 0.16, 2) + sum(partidas.total)") == {"subtotal", "partidas.total"}
    with pytest.raises(FormulaError):
        parse("__import__('os').system('x')")
