"""Final local check that no fixed-format PII survives privacy redaction.

``verify`` rejects descriptions containing any configured ``regex_redact``
pattern, a run of 10 or more digits, or ``@``. It reports token names rather
than matched values. ``enforce`` replaces the whole description on any
violation; ``assert_clean`` applies that rule to transactions.
"""

from __future__ import annotations

import re

from bond.core.models import Transaction
from bond.privacy.regex_redact import PATTERNS

__all__ = ["assert_clean", "enforce", "verify"]

_LONG_DIGITS = re.compile(r"(?<!\d)\d{10,}(?!\d)")
_EMAIL_MARKER = "@"
_TACHADO = "[DESCRIPCION_TACHADA]"


def verify(text: str) -> tuple[bool, list[str]]:
    """Return whether ``text`` is clean and labels for any detected violations."""
    problems: list[str] = []
    for token, pattern in PATTERNS.items():
        if pattern.search(text):
            problems.append(token)
    if _LONG_DIGITS.search(text):
        problems.append("[10+ DIGITOS]")
    if _EMAIL_MARKER in text:
        problems.append("[AT]")
    return not problems, problems


def enforce(text: str) -> str:
    """Replace a whole description if ``verify`` finds any PII violation."""
    clean, _problems = verify(text)
    return text if clean else _TACHADO


def assert_clean(transactions: list[Transaction]) -> list[Transaction]:
    """Return transactions with every violating description fully replaced."""
    cleaned: list[Transaction] = []
    for transaction in transactions:
        description = enforce(transaction.description)
        if description == transaction.description:
            cleaned.append(transaction)
        else:
            cleaned.append(transaction.model_copy(update={"description": description}))
    return cleaned
