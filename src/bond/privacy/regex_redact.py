"""Deterministic redaction of fixed-format PII in transaction descriptions.

First real step of the privacy chain (``header_strip`` -> ``regex_redact`` ->
``llm_redact`` -> ``verify`` -> ``audit``). Runs locally, never calls a model.

``redact(text)`` applies the patterns in this order and replaces each match
with its token:

1. ``[IBAN]``     2 letters + 2 check digits + 11-30 alphanumerics, or groups
                  of 4 split by spaces (only the first group may be all letters)
2. ``[CLABE]``    exactly 18 digits
3. ``[TARJETA]``  13-19 digits, contiguous or in groups of 4 split by space or
                  ``-``; replaced when it passes Luhn, or always when it has 16 digits
4. ``[CUENTA]``   10-11 digits after ``CTA``, ``CUENTA`` or ``NO.``; or 11 bare digits
5. ``[TEL]``      10-digit MX phone, optional ``+52``/``52``, separators `` .-``
6. ``[EMAIL]``    e-mail address
7. ``[RFC]``      RFC persona moral (12) or física (13), valid YYMMDD, homoclave
8. ``[CURP]``     CURP (18), valid YYMMDD and sex letter

Never touched: amounts (``$1,234.56``), dates (``05/06/2026``), references of
1-9 digits, short letter+digit folios (``AB1234``, ``P2A1B2C3``).

A bare 10-digit number is a phone, not an account: with no ``CTA``/``CUENTA``
prefix there is no way to tell them apart, and both are redacted anyway.

``PATTERNS`` maps each token to its compiled regex so ``privacy.verify`` can
re-check the output. When a regex has a group named ``v`` only that group is
the PII (the keyword before it, like ``CTA``, is kept).

Logging rule: nothing here logs; ``redact`` returns counts per token, never
the values.
"""

from __future__ import annotations

import re

__all__ = ["PATTERNS", "luhn_ok", "redact"]

_I = re.IGNORECASE

# Shared pieces.
_YYMMDD = r"\d{2}(?:0[1-9]|1[0-2])(?:0[1-9]|[12]\d|3[01])"
_NOT_ALNUM_BEFORE = r"(?<![A-Z0-9Ñ&])"
_NOT_ALNUM_AFTER = r"(?![A-Z0-9Ñ])"
_SPACED_GROUP = r" (?=[A-Z]*\d)[A-Z0-9]{4}"  # a 4-char IBAN group with at least one digit

PATTERNS: dict[str, re.Pattern[str]] = {
    "[IBAN]": re.compile(
        _NOT_ALNUM_BEFORE
        # First spaced group may be all letters (bank code, e.g. GB29 NWBK ...).
        + r"[A-Z]{2}\d{2}(?:[A-Z0-9]{11,30}|(?: [A-Z0-9]{4})(?:" + _SPACED_GROUP + r"){2,6}(?: \d{1,3})?)"
        + _NOT_ALNUM_AFTER,
        _I,
    ),
    "[CLABE]": re.compile(r"(?<!\d)\d{18}(?!\d)"),
    "[TARJETA]": re.compile(
        r"(?<![\d-])(?:\d{13,19}|\d{4}(?:([ -])\d{4}){2,3}(?:\1\d{1,3})?)(?![\d-])"
    ),
    "[CUENTA]": re.compile(
        r"(?:\b(?:CTA|CUENTA|NO)\.?\s*(?:#|:)?\s*(?P<v>\d{10,11})(?!\d))|(?<![\d.,$])(?P<bare>\d{11})(?![\d])",
        _I,
    ),
    "[TEL]": re.compile(
        r"(?<![\w@.+/$,])(?:\+?52[ .-]?)?(?:\d{2}[ .-]?\d{4}[ .-]?\d{4}|\d{3}[ .-]?\d{3}[ .-]?\d{4})(?![\w@/,]|\.\d)"
    ),
    "[EMAIL]": re.compile(r"[A-Z0-9._%+-]+@[A-Z0-9-]+(?:\.[A-Z0-9-]+)*\.[A-Z]{2,}", _I),
    "[RFC]": re.compile(_NOT_ALNUM_BEFORE + r"[A-ZÑ&]{3,4}" + _YYMMDD + r"[A-Z0-9]{3}" + _NOT_ALNUM_AFTER, _I),
    "[CURP]": re.compile(
        _NOT_ALNUM_BEFORE + r"[A-Z]{4}" + _YYMMDD + r"[HMX][A-Z]{5}[A-Z0-9]\d" + _NOT_ALNUM_AFTER, _I
    ),
}


def luhn_ok(digits: str) -> bool:
    """True when ``digits`` (only digits) passes the Luhn checksum."""
    if not digits.isdigit():
        return False
    total = 0
    for i, ch in enumerate(reversed(digits)):
        n = int(ch)
        if i % 2 == 1:
            n *= 2
            if n > 9:
                n -= 9
        total += n
    return total % 10 == 0


def _is_card(match: re.Match[str]) -> bool:
    digits = re.sub(r"\D", "", match.group(0))
    return luhn_ok(digits) or len(digits) == 16


def redact(text: str) -> tuple[str, dict[str, int]]:
    """Replace fixed-format PII with tokens; return the text and counts per token.

    Counts only include tokens that matched at least once. Never raises: a
    non-string input gives ``("", {})``.
    """
    if not isinstance(text, str):
        return "", {}
    counts: dict[str, int] = {}
    out = text
    for token, pattern in PATTERNS.items():
        out, n = _apply(out, token, pattern)
        if n:
            counts[token] = n
    return out, counts


def _apply(text: str, token: str, pattern: re.Pattern[str]) -> tuple[str, int]:
    pieces: list[str] = []
    last = 0
    n = 0
    for match in pattern.finditer(text):
        if token == "[TARJETA]" and not _is_card(match):
            continue
        start, end = match.span()
        if "v" in pattern.groupindex and match.group("v") is not None:
            start, end = match.span("v")
        elif "bare" in pattern.groupindex and match.group("bare") is not None:
            start, end = match.span("bare")
        pieces.append(text[last:start])
        pieces.append(token)
        last = end
        n += 1
    if not n:
        return text, 0
    pieces.append(text[last:])
    return "".join(pieces), n
