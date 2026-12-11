from datetime import date
from decimal import Decimal

import pytest

from bond.ingest.normalize import normalize_description, parse_amount, parse_date


@pytest.mark.parametrize("raw,expected", [
    ("$1,234.56", "1234.56"), ("1234.56", "1234.56"), ("1.234,56", "1234.56"), ("(120.00)", "-120.00"),
    ("-120", "-120.00"), ("120.00 MXN", "120.00"), (" 219 ", "219.00"), ("−45.5", "-45.50"), ("$0.00", "0.00"),
])
def test_parse_amount(raw, expected):
    assert parse_amount(raw) == Decimal(expected)


@pytest.mark.parametrize("raw", ["", "abc", None, "--"])
def test_parse_amount_none(raw):
    assert parse_amount(raw) is None


@pytest.mark.parametrize("raw,expected", [
    ("05/06/2026", date(2026, 6, 5)), ("05/06/26", date(2026, 6, 5)), ("2026-06-05", date(2026, 6, 5)),
    ("05-jun-26", date(2026, 6, 5)), ("05-JUN-2026", date(2026, 6, 5)), ("05-dic-2026", date(2026, 12, 5)),
    ("05-Dec-2026", date(2026, 12, 5)),
])
def test_parse_date(raw, expected):
    assert parse_date(raw) == expected


@pytest.mark.parametrize("raw", ["", "Concepto", "32/13/2026", None])
def test_parse_date_none(raw):
    assert parse_date(raw) is None


def test_normalize_description():
    assert normalize_description("  Pago   Teléfono\tTelcel ") == "PAGO TELEFONO TELCEL"
    assert normalize_description("Comisión\x00 Anualidad") == "COMISION ANUALIDAD"
