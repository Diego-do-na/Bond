"""Parsing helpers for Mexican bank statements: amounts, dates and descriptions.

None of these functions raise: anything they cannot understand comes back as
``None`` (or ``""`` for descriptions), so a single odd cell never stops an
import. Amounts keep the sign written in the cell; mapping to Bond's
convention (positive = charge) is the caller's job, because it depends on the
column (one signed column vs. separate charge/credit columns).

Supported amount formats (``parse_amount``):

====================  ===========  =========================================
Input                 Result       Notes
====================  ===========  =========================================
``$1,234.56``         ``1234.56``  ``$`` and ``,`` thousands separator
``1234.56``           ``1234.56``  plain
``1.234,56``          ``1234.56``  European style: ``.`` thousands, ``,`` decimal
``45,5``              ``45.50``    a lone ``,`` followed by 1-2 digits is decimal
``1,234``             ``1234.00``  a ``,`` followed by groups of 3 is thousands
``(120.00)``          ``-120.00``  accounting negative
``-120`` / ``120-``   ``-120.00``  leading or trailing minus
``−45.5``             ``-45.50``   unicode minus and dashes count as minus
``120.00 MXN``        ``120.00``   ``MXN``, ``M.N.``, ``MN``, ``USD`` are ignored
``" 219 "``           ``219.00``   surrounding / non-breaking spaces
``""``, ``abc``, ``--``  ``None``  nothing numeric
====================  ===========  =========================================

The result is a ``Decimal`` quantized to 2 places (half up).

Supported date formats (``parse_date``), day first, never month first:

=================  ==============  =========================================
Pattern            Example         Notes
=================  ==============  =========================================
``dd/mm/yyyy``     ``05/06/2026``  also ``-`` or ``.`` as separator
``dd/mm/yy``       ``05/06/26``    ``yy`` < 70 -> 20yy, else 19yy
``yyyy-mm-dd``     ``2026-06-05``  ISO; also ``/`` as separator
``dd-MMM-yy``      ``05-jun-26``   months in Spanish or English, any case
``dd-MMM-yyyy``    ``05-DIC-2026`` also ``/``, ``.`` or space as separator
=================  ==============  =========================================

Month names: Spanish ``ene feb mar abr may jun jul ago sep oct nov dic``
(``set``/``sept`` too) and English ``jan feb mar apr may jun jul aug sep oct
nov dec``; full names (``diciembre``, ``December``) and a trailing ``.``
(``dic.``) are accepted. A trailing time (``2026-06-05 13:45:00`` or
``2026-06-05T13:45``) is ignored. Impossible dates (``32/13/2026``) -> ``None``.

``normalize_description``: upper case, accents removed (``Teléfono`` ->
``TELEFONO``, ``ñ`` -> ``N``), control characters (tabs, NUL, ...) turned into
spaces, runs of whitespace collapsed, ends trimmed. This is the form used for
``Transaction.make_id``, so every ingest path must use it.
"""

from __future__ import annotations

import re
import unicodedata
from datetime import date
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

__all__ = ["normalize_description", "parse_amount", "parse_date"]

_CENT = Decimal("0.01")

# Unicode characters that statements use as a minus sign.
_MINUS_CHARS = "−‐‑‒–—―﹘﹣－"
_MINUS_TABLE = str.maketrans({c: "-" for c in _MINUS_CHARS})

_CURRENCY_RE = re.compile(r"\b(?:MXN|MXP|USD|M\.?\s?N\.?)(?=$|[\s\d$.,()+-])", re.IGNORECASE)
_NUMBER_RE = re.compile(r"\d[\d.,]*")
_THOUSANDS_COMMA_RE = re.compile(r"\d{1,3}(?:,\d{3})+")
_THOUSANDS_DOT_RE = re.compile(r"\d{1,3}(?:\.\d{3})+")

_MONTHS: dict[str, int] = {
    # Spanish
    "ene": 1, "feb": 2, "mar": 3, "abr": 4, "may": 5, "jun": 6,
    "jul": 7, "ago": 8, "sep": 9, "set": 9, "oct": 10, "nov": 11, "dic": 12,
    # English (only the ones that differ)
    "jan": 1, "apr": 4, "aug": 8, "dec": 12,
}

_TIME_SUFFIX = r"(?:[ T]\d{1,2}:\d{2}(?::\d{2}(?:\.\d+)?)?)?"
_DMY_RE = re.compile(r"(\d{1,2})([/.-])(\d{1,2})\2(\d{2}|\d{4})" + _TIME_SUFFIX)
_YMD_RE = re.compile(r"(\d{4})([/-])(\d{1,2})\2(\d{1,2})" + _TIME_SUFFIX)
_D_MON_Y_RE = re.compile(r"(\d{1,2})[\s/.-]+([A-Za-z]{3,10})\.?[\s/.-]+(\d{2}|\d{4})" + _TIME_SUFFIX)


def _strip_accents(text: str) -> str:
    decomposed = unicodedata.normalize("NFKD", text)
    return "".join(c for c in decomposed if not unicodedata.combining(c))


def parse_amount(s: str | None) -> Decimal | None:
    """Parse a money cell into a ``Decimal`` with 2 places, or ``None``.

    Keeps the sign as written; see the module docstring for the formats.
    """
    if s is None:
        return None
    try:
        text = str(s).translate(_MINUS_TABLE)
        text = text.replace(" ", " ").replace(" ", " ").strip()
        text = _CURRENCY_RE.sub(" ", text)
        text = text.replace("$", " ")
        text = "".join(text.split())
        if not text:
            return None

        negative = False
        if text.startswith("(") and text.endswith(")"):
            negative, text = True, text[1:-1]
        if text.startswith(("-", "+")):
            negative ^= text[0] == "-"
            text = text[1:]
        elif text.endswith("-"):
            negative, text = not negative, text[:-1]
        elif text.endswith("+"):
            text = text[:-1]

        if not _NUMBER_RE.fullmatch(text):
            return None
        number = _to_plain_number(text)
        if number is None:
            return None
        value = Decimal(number).quantize(_CENT, rounding=ROUND_HALF_UP)
        return -value if negative else value
    except (InvalidOperation, ValueError, TypeError, ArithmeticError):
        return None


def _to_plain_number(text: str) -> str | None:
    """Turn ``1,234.56`` / ``1.234,56`` / ``45,5`` into ``1234.56`` style."""
    if text.endswith((".", ",")):
        text = text[:-1]
    has_dot, has_comma = "." in text, "," in text
    if has_dot and has_comma:
        decimal_sep = "." if text.rfind(".") > text.rfind(",") else ","
        thousands_sep = "," if decimal_sep == "." else "."
        integer, _, fraction = text.rpartition(decimal_sep)
        grouping = _THOUSANDS_COMMA_RE if thousands_sep == "," else _THOUSANDS_DOT_RE
        if decimal_sep in integer or not fraction.isdigit() or not grouping.fullmatch(integer):
            return None
        return integer.replace(thousands_sep, "") + "." + fraction
    if has_comma:
        if _THOUSANDS_COMMA_RE.fullmatch(text):
            return text.replace(",", "")
        integer, _, fraction = text.partition(",")
        if "," in fraction or not integer.isdigit() or not fraction.isdigit():
            return None
        return integer + "." + fraction
    if has_dot:
        if text.count(".") > 1:
            return text.replace(".", "") if _THOUSANDS_DOT_RE.fullmatch(text) else None
        return text
    return text


def parse_date(s: str | None) -> date | None:
    """Parse a statement date (day first), or ``None`` if not understood."""
    if s is None:
        return None
    try:
        text = str(s).strip()
        if not text:
            return None
        match = _YMD_RE.fullmatch(text)
        if match:
            return _safe_date(int(match.group(1)), int(match.group(3)), int(match.group(4)))
        match = _DMY_RE.fullmatch(text)
        if match:
            return _safe_date(_full_year(match.group(4)), int(match.group(3)), int(match.group(1)))
        match = _D_MON_Y_RE.fullmatch(text)
        if match:
            month = _month_number(match.group(2))
            if month is None:
                return None
            return _safe_date(_full_year(match.group(3)), month, int(match.group(1)))
        return None
    except (ValueError, TypeError, OverflowError):
        return None


def _full_year(raw: str) -> int:
    year = int(raw)
    if len(raw) == 2:
        year += 2000 if year < 70 else 1900
    return year


def _month_number(token: str) -> int | None:
    name = _strip_accents(token).lower()
    if name in ("sept", "septiembre", "september"):
        return 9
    month = _MONTHS.get(name[:3])
    if month is None:
        return None
    # Accept the abbreviation or a word that spells a real month name.
    if len(name) == 3 or name in _FULL_MONTH_NAMES:
        return month
    return None


_FULL_MONTH_NAMES = frozenset({
    "enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto",
    "setiembre", "octubre", "noviembre", "diciembre",
    "january", "february", "march", "april", "june", "july", "august",
    "october", "november", "december",
})


def _safe_date(year: int, month: int, day: int) -> date | None:
    try:
        return date(year, month, day)
    except ValueError:
        return None


def normalize_description(s: str | None) -> str:
    """Upper case, no accents, no control characters, single spaces."""
    if s is None:
        return ""
    try:
        text = _strip_accents(str(s))
        text = "".join(" " if unicodedata.category(c) in ("Cc", "Cf", "Zl", "Zp") else c for c in text)
        return " ".join(text.upper().split())
    except (TypeError, ValueError):
        return ""
