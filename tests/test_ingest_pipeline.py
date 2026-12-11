"""Tests for bond.ingest.pipeline."""
import json
from datetime import date
from pathlib import Path

import pytest

from bond.ingest.pipeline import IngestResult, load_files

SAMPLE_CSV = (
    "Fecha,Concepto,Cargo,Abono,Saldo\n"
    "05/06/2026,NETFLIX.COM,219.00,,10000.00\n"
    "06/06/2026,SPOTIFY PREMIUM,115.00,,9885.00\n"
)


@pytest.mark.skipif(not Path("data/synthetic/expected.json").exists(), reason="corpus sintético no generado")
def test_load_synthetic_corpus_matches_expected():
    expected = json.loads(Path("data/synthetic/expected.json").read_text())
    paths = sorted(Path("data/synthetic").glob("*.csv"))

    result = load_files(paths)

    assert isinstance(result, IngestResult)
    assert result.errors == []
    assert result.dropped_duplicates == 0
    assert len(result.transactions) == expected["total_transactions"]
    assert set(result.stats_by_file.keys()) == set(expected["transactions_per_file"].keys())
    dates = [t.date for t in result.transactions]
    assert dates == sorted(dates)
    assert result.period_start == dates[0]
    assert result.period_end == dates[-1]


def test_missing_file_recorded_in_errors_while_others_load(tmp_path: Path):
    valid = tmp_path / "jun.csv"
    valid.write_text(SAMPLE_CSV, encoding="utf-8")
    missing = tmp_path / "no_existe.csv"

    result = load_files([missing, valid])

    assert len(result.transactions) == 2
    assert "jun.csv" in result.stats_by_file
    assert len(result.errors) == 1
    err_file, err_msg = result.errors[0]
    assert err_file == "no_existe.csv"
    assert "No se encontró" in err_msg
    assert result.period_start == date(2026, 6, 5)
    assert result.period_end == date(2026, 6, 6)


def test_overlapping_csvs_deduplicated(tmp_path: Path):
    f1 = tmp_path / "a.csv"
    f2 = tmp_path / "b.csv"
    f1.write_text(SAMPLE_CSV, encoding="utf-8")
    f2.write_text(
        "Fecha,Concepto,Cargo,Abono,Saldo\n"
        "06/06/2026,SPOTIFY PREMIUM,115.00,,9885.00\n"
        "07/06/2026,OXXO,50.00,,9835.00\n",
        encoding="utf-8",
    )

    result = load_files([f1, f2])

    assert result.errors == []
    assert result.dropped_duplicates == 1
    assert len(result.transactions) == 3
    assert result.period_start == date(2026, 6, 5)
    assert result.period_end == date(2026, 6, 7)


def test_unsupported_extension_and_missing_pdf_parser_recorded_in_errors(tmp_path: Path):
    txt = tmp_path / "notas.txt"
    txt.write_text("hola", encoding="utf-8")
    pdf = tmp_path / "estado.pdf"
    pdf.write_bytes(b"%PDF-1.4")

    result = load_files([txt, pdf])

    assert result.transactions == []
    assert result.period_start is None
    assert result.period_end is None
    err_by_file = dict(result.errors)
    assert "notas.txt" in err_by_file
    assert "no soportado" in err_by_file["notas.txt"].lower()
    assert "estado.pdf" in err_by_file


def test_invalid_csv_does_not_abort_other_files(tmp_path: Path):
    bad = tmp_path / "basura.csv"
    bad.write_text("solo texto sin encabezados\n1,2,3\n", encoding="utf-8")
    good = tmp_path / "ok.csv"
    good.write_text(SAMPLE_CSV, encoding="utf-8")

    result = load_files([bad, good])

    assert len(result.transactions) == 2
    assert len(result.errors) == 1
    assert result.errors[0][0] == "basura.csv"
