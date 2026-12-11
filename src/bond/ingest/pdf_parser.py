"""Bank statement PDF -> ``list[Transaction]`` using ``pdfplumber``.

Algorithm (``parse_pdf``):

1. **Open.** ``pdfplumber`` opens the file (path or bytes). A file that is not
   a readable PDF raises ``UnsupportedPDF``.
2. **Tables, page by page.** ``page.extract_tables()`` on every page. Cells are
   ``None``-safe strings; line breaks inside a cell (wrapped concepts) are
   collapsed later by ``normalize_description``.
3. **Header.** The first row of a table that has a date synonym *and* a
   description synonym (same rules and synonyms as ``csv_parser``) is the
   header; column roles come from ``csv_parser``'s column mapping. Rows above
   it (bank name, holder, address) are discarded and never stored.
4. **Repeated headers / continuation.** Statements repeat the header on each
   page; every header row is dropped. A table *without* a header that has the
   same number of columns as the last header seen is treated as a
   continuation of the movements table (banks that do not repeat headers).
5. **Rows.** Each data row goes through ``csv_parser``'s row conversion:
   same amount rule (``|cargo| - |abono|``, or inverted signed ``monto``;
   positive = charge), same skipping of rows without a valid date or amount
   (counted in ``rows_skipped``), same ``id``/``merchant``/``category``.
   ``raw_hash`` is the sha256 of the row's cells joined with ``|``; the row
   text itself is never kept.
6. **Nothing found.** If no page has a recognizable movements table,
   ``UnsupportedPDF`` is raised with a message in Spanish for the user.

Stats: ``ParseStats.delimiter`` is ``"pdf"``, ``encoding`` is ``"pdf"`` and
``header_row_index`` is the index of the first header row within its table.

Known limitations:

- **Scanned PDFs are not supported**: there is no OCR. A statement that is an
  image of paper has no text layer, so no table is found and
  ``UnsupportedPDF`` is raised.
- Tables must be detectable by ``pdfplumber``'s default (ruled lines)
  strategy. Statements laid out as free text without cell borders are not
  recognized.
- Password-protected PDFs are not supported.
- A movement row split across two pages (half on each) is parsed as two
  rows; the incomplete halves are usually skipped for lacking date or amount.
"""
from __future__ import annotations

import io
from pathlib import Path

from bond.core.models import Transaction
from bond.ingest.csv_parser import (
    DATE_SYNONYMS,
    DESCRIPTION_SYNONYMS,
    ParseStats,
    _Columns,
    _key,
    _map_columns,
    _to_transaction,
)

__all__ = ["UnsupportedPDF", "parse_pdf"]

_NO_TABLE_MESSAGE = (
    "No encontramos una tabla de movimientos en el PDF. Puede ser un PDF "
    "escaneado (imagen) o un formato que aún no reconocemos. Descarga el "
    "estado de cuenta en CSV desde tu banca en línea e inténtalo de nuevo."
)
_UNREADABLE_MESSAGE = (
    "No pudimos abrir el PDF. Revisa que no esté dañado ni protegido con "
    "contraseña, o descarga el estado de cuenta en CSV."
)


class UnsupportedPDF(ValueError):
    """The PDF has no recognizable movements table. ``str(exc)`` is user-facing Spanish."""


def parse_pdf(path_or_bytes: str | Path | bytes, source: str) -> tuple[list[Transaction], ParseStats]:
    """Parse a bank statement PDF into transactions (positive amount = charge).

    Same output contract as ``csv_parser.parse_csv``. Raises ``UnsupportedPDF``
    if the file cannot be opened or has no movements table. See module docstring.
    """
    import pdfplumber  # local import: keeps CSV-only runs free of the dependency

    stream = io.BytesIO(path_or_bytes) if isinstance(path_or_bytes, bytes) else str(Path(path_or_bytes))
    try:
        pdf = pdfplumber.open(stream)
    except Exception as exc:  # pdfminer raises several unrelated types
        raise UnsupportedPDF(_UNREADABLE_MESSAGE) from exc

    transactions: list[Transaction] = []
    rows_total = rows_skipped = 0
    columns: _Columns | None = None
    width: int | None = None
    first_header_index: int | None = None

    try:
        with pdf:
            for page in pdf.pages:
                for table in page.extract_tables():
                    rows = [[_text(cell) for cell in row] for row in table if row]
                    header_index = _find_header(rows)
                    if header_index is not None:
                        columns = _map_columns([_key(cell) for cell in rows[header_index]])
                        width = len(rows[header_index])
                        if first_header_index is None:
                            first_header_index = header_index
                        body = rows[header_index + 1:]
                    elif columns is not None and rows and len(rows[0]) == width:
                        body = rows  # continuation table without a repeated header
                    else:
                        continue

                    for row in body:
                        if not any(cell.strip() for cell in row) or _is_header(row):
                            continue
                        rows_total += 1
                        tx = _to_transaction(row, "|".join(row), columns, source)
                        if tx is None:
                            rows_skipped += 1
                        else:
                            transactions.append(tx)
    except UnsupportedPDF:
        raise
    except Exception as exc:
        raise UnsupportedPDF(_UNREADABLE_MESSAGE) from exc

    if columns is None or first_header_index is None:
        raise UnsupportedPDF(_NO_TABLE_MESSAGE)

    stats = ParseStats(
        rows_total=rows_total,
        rows_ok=len(transactions),
        rows_skipped=rows_skipped,
        header_row_index=first_header_index,
        delimiter="pdf",
        encoding="pdf",
    )
    return transactions, stats


def _text(cell: object) -> str:
    return "" if cell is None else str(cell)


def _is_header(row: list[str]) -> bool:
    keys = [_key(cell) for cell in row]
    return any(k in DATE_SYNONYMS for k in keys) and any(k in DESCRIPTION_SYNONYMS for k in keys)


def _find_header(rows: list[list[str]]) -> int | None:
    return next((i for i, row in enumerate(rows) if _is_header(row)), None)
