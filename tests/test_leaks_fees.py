from decimal import Decimal

from bond.leaks.fees import detect_fees
from tests.helpers import tx


def test_detects_anualidad_and_manejo_de_cuenta():
    transactions = [
        tx("2026-01-05", 1200, "ANUALIDAD TARJETA"),
        tx("2026-01-06", 50, "MANEJO DE CUENTA"),
    ]

    leaks = detect_fees(transactions)

    assert {leak.details["fee_type"] for leak in leaks} == {"anualidad", "manejo_de_cuenta"}
    by_type = {leak.details["fee_type"]: leak for leak in leaks}
    assert all(leak.kind.value == "avoidable_fee" and leak.confidence == 0.8 for leak in leaks)
    assert all(leak.details["avoidable"] for leak in leaks)
    assert by_type["manejo_de_cuenta"].summary == (
        "Tu banco cobra $50.00 de manejo de cuenta; muchas cuentas lo eliminan "
        "con saldo mínimo o nómina"
    )
    assert all(leak.details["category"] == "bank_fee" for leak in leaks)


def test_ignores_regular_purchase_and_annualizes_over_observed_months():
    transactions = [
        tx("2026-01-05", 80, "COMISION MANEJO DE CUENTA"),
        tx("2026-02-05", 100, "COMISION MANEJO DE CUENTA"),
        tx("2026-02-06", 25, "COMPRA OXXO"),
    ]

    leaks = detect_fees(transactions)

    assert len(leaks) == 1
    leak = leaks[0]
    assert leak.details == {
        "fee_type": "manejo_de_cuenta",
        "avoidable": True,
        "occurrences": 2,
        "category": "bank_fee",
    }
    assert leak.monthly_amount == Decimal("90.00")
    assert leak.annual_amount == Decimal("1080.00")
    assert leak.evidence == [transactions[0].id, transactions[1].id]


def test_detects_structural_fee_patterns_but_not_regular_oxxo_purchase():
    transactions = [
        tx("2026-01-05", 30, "CARGO POR DISPOSICION"),
        tx("2026-01-06", 40, "INTERESES MORATORIOS"),
        tx("2026-01-07", 50, "CARGO POR SOBREGIRO"),
        tx("2026-01-08", 25, "COMPRA OXXO", category="other"),
    ]

    leaks = detect_fees(transactions)

    by_type = {leak.details["fee_type"]: leak for leak in leaks}
    assert set(by_type) == {"cargo_por_disposicion", "intereses_moratorios", "sobregiro"}
    assert not by_type["cargo_por_disposicion"].details["avoidable"]
    assert by_type["intereses_moratorios"].details["avoidable"]
    assert by_type["sobregiro"].details["avoidable"]


def test_bank_fee_category_without_known_pattern_is_generic_commission():
    leak, = detect_fees([tx("2026-01-05", 15, "CARGO FINANCIERO", category="bank_fee")])

    assert leak.details["fee_type"] == "comision"
    assert not leak.details["avoidable"]


def test_ignores_credits_and_returns_empty_for_no_fees():
    transactions = [
        tx("2026-01-05", -50, "COMISION DEVUELTA", category="bank_fee"),
        tx("2026-01-06", 25, "COMPRA OXXO", category="other"),
    ]

    assert detect_fees(transactions) == []
