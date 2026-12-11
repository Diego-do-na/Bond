"""Tests for bond.ingest.pdf_parser: synthetic statement PDF vs its CSV."""
from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest

pytest.importorskip("pdfplumber")

from bond.ingest.csv_parser import parse_csv  # noqa: E402
from bond.ingest.pdf_parser import UnsupportedPDF, parse_pdf  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
SYNTH_DIR = ROOT / "data" / "synthetic"


def _gen_module():
    spec = importlib.util.spec_from_file_location("gen_synthetic_pdf", ROOT / "scripts" / "gen_synthetic_pdf.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def synthetic_pdf(tmp_path_factory) -> Path:
    pytest.importorskip("reportlab")
    gen = _gen_module()
    out = tmp_path_factory.mktemp("pdf") / "estado_2026-06.pdf"
    return gen.build_pdf(gen.read_statement(SYNTH_DIR / "2026-06.csv"), out)


def _text_only_pdf() -> bytes:
    """Minimal valid one-page PDF with a line of text and no tables (no deps)."""
    content = b"BT /F1 12 Tf 72 720 Td (Estado de cuenta sin movimientos) Tj ET"
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
        b"/Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
        b"<< /Length %d >>\nstream\n" % len(content) + content + b"\nendstream",
    ]
    out = bytearray(b"%PDF-1.4\n")
    offsets = []
    for number, body in enumerate(objects, start=1):
        offsets.append(len(out))
        out += b"%d 0 obj\n" % number + body + b"\nendobj\n"
    xref = len(out)
    out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objects) + 1)
    out += b"".join(b"%010d 00000 n \n" % off for off in offsets)
    out += b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(objects) + 1, xref)
    return bytes(out)


def test_synthetic_pdf_matches_csv(synthetic_pdf: Path):
    pdf_txs, pdf_stats = parse_pdf(synthetic_pdf, source="estado_2026-06.pdf")
    csv_txs, _ = parse_csv(SYNTH_DIR / "2026-06.csv", source="2026-06.csv")

    assert len(pdf_txs) == len(csv_txs)
    assert pdf_stats.rows_ok == len(csv_txs)
    assert pdf_stats.rows_skipped == 0
    assert [(t.date, t.amount, t.description) for t in pdf_txs] == [
        (t.date, t.amount, t.description) for t in csv_txs
    ]
    assert all(t.source == "estado_2026-06.pdf" for t in pdf_txs)
    assert len({t.raw_hash for t in pdf_txs}) == len(pdf_txs)


def test_synthetic_pdf_from_bytes(synthetic_pdf: Path):
    from_path, _ = parse_pdf(synthetic_pdf, source="x.pdf")
    from_bytes, _ = parse_pdf(synthetic_pdf.read_bytes(), source="x.pdf")
    assert [t.id for t in from_bytes] == [t.id for t in from_path]


def test_pdf_without_tables_raises():
    with pytest.raises(UnsupportedPDF) as excinfo:
        parse_pdf(_text_only_pdf(), source="vacio.pdf")
    assert "tabla de movimientos" in str(excinfo.value)
    assert "escaneado" in str(excinfo.value)


def test_not_a_pdf_raises():
    with pytest.raises(UnsupportedPDF):
        parse_pdf(b"esto no es un pdf", source="roto.pdf")


def test_pipeline_loads_pdf(synthetic_pdf: Path):
    from bond.ingest.pipeline import load_files

    result = load_files([synthetic_pdf])
    assert result.errors == []
    assert result.stats_by_file[synthetic_pdf.name].delimiter == "pdf"
    assert len(result.transactions) > 0
