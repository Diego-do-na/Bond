"""Contrato de ingest/csv_parser.py. Usa CSV en memoria y el corpus sintético si existe."""
import json
from decimal import Decimal
from pathlib import Path

import pytest

from bond.ingest.csv_parser import parse_csv

TWO_COLUMNS = (
    "BANCO FICTICIO S.A.\n"
    "Titular: JUAN PEREZ LOPEZ\n"
    "Domicilio: AV. VALLARTA 1234, GUADALAJARA\n"
    "No. de cliente: 0012345678\n"
    "\n"
    "Fecha,Concepto,Cargo,Abono,Saldo\n"
    "05/06/2026,NETFLIX.COM,219.00,,\"10,000.00\"\n"
    "06/06/2026,NOMINA QUINCENAL,,\"8,500.00\",\"18,500.00\"\n"
    "07/06/2026,COMISION MANEJO DE CUENTA,120.00,,\"18,380.00\"\n"
    "esto no es una fila,,,\n"
)

SIGNED = "fecha;descripción;monto\n2026-06-05;SPOTIFY;-115,00\n2026-06-06;DEPOSITO;2.000,00\n"


def test_two_column_schema_and_header_detection():
    txs, stats = parse_csv(TWO_COLUMNS.encode("utf-8"), source="jun.csv")
    assert stats.header_row_index == 5
    assert stats.rows_ok == 3 and stats.rows_skipped == 1
    by_desc = {t.description: t for t in txs}
    assert by_desc["NETFLIX.COM"].amount == Decimal("219.00")          # cargo positivo
    assert by_desc["NOMINA QUINCENAL"].amount == Decimal("-8500.00")   # abono negativo
    assert by_desc["NETFLIX.COM"].merchant == "Netflix"
    assert by_desc["COMISION MANEJO DE CUENTA"].category == "bank_fee"
    assert all(t.source == "jun.csv" for t in txs)
    # nunca se conserva la línea cruda ni el encabezado del banco
    assert not any("PEREZ" in t.description for t in txs)


def test_signed_single_column_semicolon_latin():
    txs, stats = parse_csv(SIGNED.encode("latin-1"), source="s.csv")
    assert stats.delimiter == ";"
    amounts = {t.description: t.amount for t in txs}
    assert amounts["SPOTIFY"] == Decimal("115.00")      # negativo en banco ⇒ cargo positivo en Bond
    assert amounts["DEPOSITO"] == Decimal("-2000.00")


def test_ids_are_stable_and_unique():
    txs, _ = parse_csv(TWO_COLUMNS.encode(), source="jun.csv")
    again, _ = parse_csv(TWO_COLUMNS.encode(), source="jun.csv")
    assert [t.id for t in txs] == [t.id for t in again]
    assert len({t.id for t in txs}) == len(txs)


@pytest.mark.skipif(not Path("data/synthetic/expected.json").exists(), reason="corpus sintético no generado")
def test_synthetic_corpus_totals():
    expected = json.loads(Path("data/synthetic/expected.json").read_text())
    per_file = expected["transactions_per_file"]
    for name, n in per_file.items():
        txs, _ = parse_csv(Path("data/synthetic") / name, source=name)
        assert len(txs) == n, name


@pytest.mark.parametrize(
    "name, encoding, delimiter, n, charges, charge_total",
    [
        ("bbva", "utf-8-sig", ",", 10, 9, "3847.10"),
        ("banorte", "latin-1", ",", 10, 8, "3791.15"),
        ("santander", "latin-1", ";", 10, 8, "2995.14"),
        ("nu", "utf-8", ",", 10, 8, "1579.50"),
    ],
)
def test_bank_samples(name, encoding, delimiter, n, charges, charge_total):
    path = Path("data/samples") / f"{name}.csv"
    if not path.exists():
        pytest.skip("muestras no disponibles")
    txs, stats = parse_csv(path, source=name)
    assert (stats.encoding, stats.delimiter, stats.rows_skipped) == (encoding, delimiter, 0)
    debits = [t.amount for t in txs if t.amount > 0]
    assert len(txs) == n and len(debits) == charges
    assert sum(debits) == Decimal(charge_total)
