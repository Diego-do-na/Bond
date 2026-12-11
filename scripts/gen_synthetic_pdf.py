"""Genera estados de cuenta PDF sintéticos a partir de los CSV de data/synthetic/.

Todo es ficticio. Determinista: el mismo CSV produce el mismo PDF byte a byte
(invariant=1 evita fechas y IDs aleatorios de reportlab).

Uso:
    python scripts/gen_synthetic_pdf.py                        # 2026-06
    python scripts/gen_synthetic_pdf.py --months 2026-06 2026-07
    python scripts/gen_synthetic_pdf.py --all
    python scripts/gen_synthetic_pdf.py --verify               # pdfplumber vs CSV
"""

from __future__ import annotations

import argparse
import csv
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path
from typing import Optional, Sequence
from xml.sax.saxutils import escape

ROOT = Path(__file__).resolve().parent.parent
SYNTH_DIR = ROOT / "data" / "synthetic"
PDF_DIR = SYNTH_DIR / "pdf"
DEFAULT_MONTHS = ["2026-06"]
HEADER_ROWS = 4  # titular, domicilio, número de cliente, línea vacía
COLUMNS = ["Fecha", "Concepto", "Cargo", "Abono", "Saldo"]
CENT = Decimal("0.01")


@dataclass(frozen=True)
class Movement:
    date: str
    concept: str
    charge: Optional[Decimal]
    credit: Optional[Decimal]
    balance: Optional[Decimal]


@dataclass(frozen=True)
class Statement:
    month: str
    holder_lines: list[str]
    movements: list[Movement]


def _amount(text: str) -> Optional[Decimal]:
    """'1,039.07' -> Decimal('1039.07'); '' -> None."""
    text = text.strip().replace(",", "")
    return Decimal(text).quantize(CENT) if text else None


def _money(value: Optional[Decimal]) -> str:
    return "" if value is None else f"{value:,.2f}"


def read_statement(csv_path: Path) -> Statement:
    """Lee un CSV de data/synthetic/ con su encabezado bancario de 4 filas."""
    with csv_path.open(encoding="utf-8-sig", newline="") as fh:
        rows = list(csv.reader(fh))
    holder_lines = [row[0] for row in rows[:HEADER_ROWS - 1]]
    if rows[HEADER_ROWS] != COLUMNS:
        raise ValueError(f"{csv_path.name}: encabezado inesperado {rows[HEADER_ROWS]}")
    movements = [
        Movement(
            date=row[0],
            concept=row[1],
            charge=_amount(row[2]),
            credit=_amount(row[3]),
            balance=_amount(row[4]),
        )
        for row in rows[HEADER_ROWS + 1:]
        if any(cell.strip() for cell in row)
    ]
    return Statement(month=csv_path.stem, holder_lines=holder_lines, movements=movements)


def totals(statement: Statement) -> dict[str, Decimal]:
    """Saldo inicial, cargos, abonos y saldo final. Falla si el saldo no cuadra."""
    moves = statement.movements
    first, last = moves[0], moves[-1]
    opening = first.balance + (first.charge or 0) - (first.credit or 0)
    charges = sum((m.charge or Decimal(0) for m in moves), Decimal(0))
    credits = sum((m.credit or Decimal(0) for m in moves), Decimal(0))
    closing = last.balance
    if opening - charges + credits != closing:
        raise ValueError(f"{statement.month}: el saldo no cuadra con los movimientos")
    return {
        "opening": opening,
        "charges": charges,
        "credits": credits,
        "closing": closing,
    }


def build_pdf(statement: Statement, out: Path) -> Path:
    """Escribe el estado de cuenta en `out` con reportlab."""
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import letter
    from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
    from reportlab.lib.units import inch
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    styles = getSampleStyleSheet()
    cell_style = ParagraphStyle("cell", parent=styles["BodyText"], fontSize=8, leading=10)
    money_cols = {2, 3, 4}
    t = totals(statement)
    moves = statement.movements

    story = [Paragraph("Estado de cuenta (datos ficticios)", styles["Title"])]
    for line in statement.holder_lines:
        story.append(Paragraph(escape(line), styles["Normal"]))
    story.append(Paragraph(
        f"Periodo: {moves[0].date} al {moves[-1].date}", styles["Normal"]
    ))
    story.append(Spacer(1, 14))

    table_data = [COLUMNS]
    for m in moves:
        table_data.append([
            m.date,
            Paragraph(escape(m.concept), cell_style),
            _money(m.charge),
            _money(m.credit),
            _money(m.balance),
        ])
    table = Table(
        table_data,
        colWidths=[0.95 * inch, 3.0 * inch, 1.0 * inch, 1.0 * inch, 1.1 * inch],
        repeatRows=1,
    )
    style = [
        ("GRID", (0, 0), (-1, -1), 0.4, colors.grey),
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#DDDDDD")),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 8),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
    ]
    for col in money_cols:
        style.append(("ALIGN", (col, 0), (col, -1), "RIGHT"))
    table.setStyle(TableStyle(style))
    story.append(table)
    story.append(Spacer(1, 14))

    footer = [
        ("Saldo inicial", t["opening"]),
        (f"Total de cargos ({sum(1 for m in moves if m.charge)} movimientos)", t["charges"]),
        (f"Total de abonos ({sum(1 for m in moves if m.credit)} movimientos)", t["credits"]),
        ("Saldo final", t["closing"]),
    ]
    for label, value in footer:
        story.append(Paragraph(f"<b>{escape(label)}:</b> ${value:,.2f}", styles["Normal"]))

    out.parent.mkdir(parents=True, exist_ok=True)
    doc = SimpleDocTemplate(
        str(out),
        pagesize=letter,
        leftMargin=0.6 * inch,
        rightMargin=0.6 * inch,
        topMargin=0.6 * inch,
        bottomMargin=0.6 * inch,
        title=f"Estado de cuenta ficticio {statement.month}",
        author="Bond (datos sintéticos)",
        invariant=1,
    )
    doc.build(story)
    return out


def verify_pdf(pdf_path: Path, statement: Statement) -> int:
    """Extrae la tabla de movimientos con pdfplumber y compara filas con el CSV.

    Devuelve el número de filas de movimientos extraídas (sin encabezado).
    Lanza ValueError si no coincide con el CSV.
    """
    import pdfplumber

    extracted = 0
    with pdfplumber.open(pdf_path) as pdf:
        for page in pdf.pages:
            for table in page.extract_tables():
                if table and table[0] == COLUMNS:
                    extracted += len(table) - 1
    expected = len(statement.movements)
    if extracted != expected:
        raise ValueError(f"{pdf_path.name}: {extracted} filas extraídas, CSV tiene {expected}")
    return extracted


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--months", nargs="+", default=DEFAULT_MONTHS, metavar="YYYY-MM")
    group.add_argument("--all", action="store_true", help="todos los CSV de data/synthetic/")
    parser.add_argument("--out-dir", type=Path, default=PDF_DIR)
    parser.add_argument("--verify", action="store_true", help="comprueba con pdfplumber")
    args = parser.parse_args(argv)

    if args.all:
        months = sorted(p.stem for p in SYNTH_DIR.glob("????-??.csv"))
    else:
        months = args.months

    for month in months:
        statement = read_statement(SYNTH_DIR / f"{month}.csv")
        out = args.out_dir / f"estado_{month}.pdf"
        build_pdf(statement, out)
        msg = f"{out}: {len(statement.movements)} movimientos"
        if args.verify:
            verify_pdf(out, statement)
            msg += " (verificado con pdfplumber)"
        print(msg)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
