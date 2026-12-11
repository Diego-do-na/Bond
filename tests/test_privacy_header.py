import pytest

from bond.privacy.header_strip import strip_header_lines, strip_transactions
from tests.helpers import tx


def test_strip_header_lines_keeps_rows_from_first_valid_movement():
    lines = [
        "BANCO FICTICIO",
        "Titular: JUAN PEREZ",
        "Domicilio: AV. VALLARTA 1234",
        "No. de cliente: 0012345678",
        "05/06/2026,NETFLIX.COM,219.00",
        "06/06/2026,NOMINA,8500.00",
        "07/06/2026,COMISION,120.00",
    ]

    kept, discarded = strip_header_lines(lines)

    assert kept == lines[4:]
    assert discarded == 4


def test_strip_header_lines_requires_a_valid_date():
    assert strip_header_lines(["encabezado", "32/13/2026,no es movimiento"]) == ([], 2)


@pytest.mark.parametrize(
    "label",
    [
        "TITULAR",
        "DOMICILIO",
        "NO. DE CLIENTE",
        "RFC DEL CLIENTE",
        "PERIODO",
        "SALDO ANTERIOR",
        "SALDO FINAL",
    ],
)
def test_strip_transactions_discards_header_labels(label):
    transactions = [
        tx("2026-06-05", 10, "NETFLIX.COM"),
        tx("2026-06-06", 20, f"{label}: DATO SINTETICO"),
    ]

    assert [item.description for item in strip_transactions(transactions)] == ["NETFLIX.COM"]


def test_strip_transactions_matches_accents_without_case_sensitivity():
    transactions = [
        tx("2026-06-05", 10, "PERÍODO: JUNIO"),
        tx("2026-06-06", 20, "NETFLIX.COM"),
    ]

    assert [item.description for item in strip_transactions(transactions)] == ["NETFLIX.COM"]
