"""Bank statement CSV -> ``list[Transaction]``.

Detection algorithm (``parse_csv``):

1. **Encoding.** Try ``utf-8-sig`` (reported as ``utf-8-sig`` when the file
   starts with a BOM, ``utf-8`` otherwise); if decoding fails, use ``latin-1``,
   which never fails.
2. **Delimiter.** ``csv.Sniffer`` restricted to ``,`` ``;`` and tab, run over
   the first lines; the sniffed value is tried first, then ``,``, ``;``, ``\\t``.
   The first delimiter that yields a header row (step 3) wins.
3. **Header row.** The first row with a cell that is a date synonym *and* a
   cell that is a description synonym (SPEC 5.2, compared upper case, without
   accents and with collapsed spaces). Everything before it (bank name,
   account holder, address, client number) is discarded and never stored.
4. **Columns.** Map cells to roles by synonyms: date, description, charge
   (``cargo``/``retiro``/``debito``), credit (``abono``/``deposito``/
   ``credito``) and signed amount (``monto``/``importe``/``amount``). Balance
   and reference columns are ignored.
5. **Amount.** With a charge column: ``amount = |cargo| - |abono|``. With only
   a signed column, the bank writes money going out as negative, so the sign
   is inverted to follow Bond's convention (positive = charge).
6. **Rows.** Blank rows are ignored. A row without a valid date or without an
   amount is skipped and counted. Each kept row gets ``description`` from
   ``normalize_description``, ``merchant``/``category`` from
   ``merchants.classify``, ``id`` from ``Transaction.make_id`` and
   ``raw_hash`` from ``Transaction.hash_raw`` of the original line. The raw
   line itself is never kept.

Returns ``(transactions, ParseStats)``. Raises ``ValueError`` if no header row
is found.
"""
from __future__ import annotations

import csv
import io
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path
from typing import Iterator

from bond.core.models import Transaction
from bond.ingest.merchants import classify
from bond.ingest.normalize import normalize_description, parse_amount, parse_date

DATE_SYNONYMS = {"FECHA", "DATE", "FECHA OPERACION", "FECHA DE OPERACION"}
DESCRIPTION_SYNONYMS = {"DESCRIPCION", "CONCEPTO", "DETALLE"}
CHARGE_SYNONYMS = {"CARGO", "CARGOS", "RETIRO", "RETIROS", "DEBITO"}
CREDIT_SYNONYMS = {"ABONO", "ABONOS", "DEPOSITO", "DEPOSITOS", "CREDITO"}
SIGNED_SYNONYMS = {"MONTO", "IMPORTE", "AMOUNT"}

_CANDIDATE_DELIMITERS = [",", ";", "\t"]
_SNIFF_LINES = 30


@dataclass(frozen=True)
class ParseStats:
    rows_total: int
    rows_ok: int
    rows_skipped: int
    header_row_index: int
    delimiter: str
    encoding: str


@dataclass(frozen=True)
class _Columns:
    date: int
    description: int
    charge: int | None
    credit: int | None
    signed: int | None


def parse_csv(path_or_bytes: str | Path | bytes, source: str) -> tuple[list[Transaction], ParseStats]:
    """Parse a bank CSV into transactions (positive amount = charge). See module docstring."""
    data = path_or_bytes if isinstance(path_or_bytes, bytes) else Path(path_or_bytes).read_bytes()
    text, encoding = _decode(data)

    for delimiter in _delimiter_candidates(text):
        header = _find_header(text, delimiter)
        if header is not None:
            break
    else:
        raise ValueError("no header row with date and description columns")

    header_index, columns = header
    transactions: list[Transaction] = []
    rows_total = rows_skipped = 0
    for index, row, raw in _rows_with_raw(text, delimiter):
        if index <= header_index or not any(cell.strip() for cell in row):
            continue
        rows_total += 1
        tx = _to_transaction(row, raw, columns, source)
        if tx is None:
            rows_skipped += 1
        else:
            transactions.append(tx)

    stats = ParseStats(
        rows_total=rows_total,
        rows_ok=len(transactions),
        rows_skipped=rows_skipped,
        header_row_index=header_index,
        delimiter=delimiter,
        encoding=encoding,
    )
    return transactions, stats


def _decode(data: bytes) -> tuple[str, str]:
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        return data.decode("latin-1"), "latin-1"
    return text, "utf-8-sig" if data.startswith(b"\xef\xbb\xbf") else "utf-8"


def _delimiter_candidates(text: str) -> list[str]:
    sample = "\n".join(text.splitlines()[:_SNIFF_LINES])
    candidates: list[str] = []
    try:
        candidates.append(csv.Sniffer().sniff(sample, delimiters="".join(_CANDIDATE_DELIMITERS)).delimiter)
    except csv.Error:
        pass
    candidates += [d for d in _CANDIDATE_DELIMITERS if d not in candidates]
    return candidates


def _key(cell: str) -> str:
    return normalize_description(cell)


def _find_header(text: str, delimiter: str) -> tuple[int, _Columns] | None:
    for index, row, _ in _rows_with_raw(text, delimiter):
        keys = [_key(cell) for cell in row]
        if any(k in DATE_SYNONYMS for k in keys) and any(k in DESCRIPTION_SYNONYMS for k in keys):
            return index, _map_columns(keys)
    return None


def _map_columns(keys: list[str]) -> _Columns:
    def first(synonyms: set[str]) -> int | None:
        return next((i for i, k in enumerate(keys) if k in synonyms), None)

    date_col, desc_col = first(DATE_SYNONYMS), first(DESCRIPTION_SYNONYMS)
    assert date_col is not None and desc_col is not None
    return _Columns(
        date=date_col,
        description=desc_col,
        charge=first(CHARGE_SYNONYMS),
        credit=first(CREDIT_SYNONYMS),
        signed=first(SIGNED_SYNONYMS),
    )


def _rows_with_raw(text: str, delimiter: str) -> Iterator[tuple[int, list[str], str]]:
    """Yield (row index, cells, original line(s)) so the raw text can be hashed."""
    consumed: list[str] = []

    def lines() -> Iterator[str]:
        for line in io.StringIO(text, newline=""):
            consumed.append(line)
            yield line

    for index, row in enumerate(csv.reader(lines(), delimiter=delimiter)):
        raw = "".join(consumed).rstrip("\r\n")
        consumed.clear()
        yield index, row, raw


def _cell(row: list[str], col: int | None) -> str | None:
    if col is None or col >= len(row):
        return None
    return row[col]


def _amount(row: list[str], columns: _Columns) -> Decimal | None:
    if columns.charge is not None or (columns.credit is not None and columns.signed is None):
        charge = parse_amount(_cell(row, columns.charge))
        credit = parse_amount(_cell(row, columns.credit))
        if charge is None and credit is None:
            return None
        return abs(charge or Decimal("0")) - abs(credit or Decimal("0"))
    signed = parse_amount(_cell(row, columns.signed))
    return None if signed is None else -signed


def _to_transaction(row: list[str], raw: str, columns: _Columns, source: str) -> Transaction | None:
    when = parse_date(_cell(row, columns.date))
    amount = _amount(row, columns)
    if when is None or amount is None:
        return None
    description = normalize_description(_cell(row, columns.description))
    merchant, category = classify(description)
    return Transaction(
        id=Transaction.make_id(when, amount, description, source),
        date=when,
        amount=amount,
        description=description,
        merchant=merchant,
        category=category,
        source=source,
        raw_hash=Transaction.hash_raw(raw),
    )
