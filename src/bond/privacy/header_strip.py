"""Remove statement headers and header-like rows before privacy processing.

Recognized transaction lines begin with a valid date understood by
``bond.ingest.normalize.parse_date``. Transaction descriptions containing any
of these statement-header labels are discarded: TITULAR, DOMICILIO,
NO. DE CLIENTE, RFC DEL CLIENTE, PERIODO, SALDO ANTERIOR, SALDO FINAL.
"""

from __future__ import annotations

import re
import unicodedata

from bond.core.models import Transaction
from bond.ingest.normalize import parse_date

__all__ = ["strip_header_lines", "strip_transactions"]

_DATE_AT_START = re.compile(
    r'^\s*"?(\d{4}[-/]\d{1,2}[-/]\d{1,2}|\d{1,2}[-/. ]'
    r'(?:\d{1,2}|[A-Za-zÁÉÍÓÚÜÑáéíóúüñ]+)[-/. ]\d{2,4})'
)
_HEADER_LABELS = (
    "TITULAR",
    "DOMICILIO",
    "NO. DE CLIENTE",
    "RFC DEL CLIENTE",
    "PERIODO",
    "SALDO ANTERIOR",
    "SALDO FINAL",
)


def _fold(text: str) -> str:
    decomposed = unicodedata.normalize("NFD", text)
    return "".join(char for char in decomposed if not unicodedata.combining(char)).upper()


def _starts_with_valid_date(line: str) -> bool:
    match = _DATE_AT_START.match(line)
    return match is not None and parse_date(match.group(1)) is not None


def strip_header_lines(lines: list[str]) -> tuple[list[str], int]:
    """Keep lines from the first valid transaction date onward; count removed lines."""
    for index, line in enumerate(lines):
        if _starts_with_valid_date(line):
            return lines[index:], index
    return [], len(lines)


def strip_transactions(transactions: list[Transaction]) -> list[Transaction]:
    """Discard transactions whose descriptions contain statement-header labels."""
    labels = tuple(_fold(label) for label in _HEADER_LABELS)
    return [
        transaction
        for transaction in transactions
        if not any(label in _fold(transaction.description) for label in labels)
    ]
