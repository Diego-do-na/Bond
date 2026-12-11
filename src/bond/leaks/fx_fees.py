"""Foreign-exchange fees (``fx_fee``).

A conversion fee line is a charge whose description names a commission
(``COMISION``) together with a conversion (``CONVERSION``, ``DIVISA``,
``CAMBIO DE MONEDA``, ``EXTRANJERO`` or ``FX``). A foreign charge is a charge
in USD: ``currency == "USD"`` or the token ``USD`` in the description.

A fee line is attached to the foreign charge of the same day (each foreign
charge takes at most one fee). Fees are grouped by the merchant of that charge;
a fee line with no foreign charge that day goes to ``FALLBACK_MERCHANT``. A
foreign charge with no fee line is not a leak.

Amounts: ``monthly_amount`` is the sum of the fees divided by the months
observed in the statements (half up); ``annual_amount`` is ``monthly_amount *
12``. Confidence is always ``0.8``. ``evidence`` lists the fee lines and the
foreign charges they belong to. ``details`` is ``{"since", "fee_each",
"occurrences", "usd_amount", "dates", "category"}`` (``fee_each`` is the
latest fee and ``usd_amount`` the latest USD amount found in the description,
or ``None``; both strings).

Nothing here logs: transactions carry descriptions, which must never reach a log.
"""

from __future__ import annotations

import hashlib
import re
import unicodedata
from collections import defaultdict
from decimal import ROUND_HALF_UP, Decimal

from bond.core.models import Leak, LeakKind, Transaction

__all__ = ["CONFIDENCE", "FALLBACK_MERCHANT", "detect_fx_fees", "fx_fee_ids"]

CONFIDENCE = 0.8
FALLBACK_MERCHANT = "Comisión por conversión de divisas"

_CENT = Decimal("0.01")
_FEE = re.compile(r"\bCOMISION(?:ES)?\b")
_CONVERSION = re.compile(r"\bCONVERSION\b|\bDIVISAS?\b|\bCAMBIO\s+DE\s+MONEDA\b|\bEXTRANJER[OA]S?\b|\bFX\b")
_USD = re.compile(r"\bUSD\b")
_USD_AMOUNT = re.compile(r"\bUSD\s*\$?\s*(\d[\d,]*\.\d{2})\b|\b(\d[\d,]*\.\d{2})\s*USD\b")


def detect_fx_fees(transactions: list[Transaction]) -> list[Leak]:
    """Return one ``fx_fee`` leak per merchant with conversion fees, sorted by merchant."""
    observed_months = {f"{t.date:%Y-%m}" for t in transactions}
    if not observed_months:
        return []

    charges = [t for t in transactions if t.amount > 0]
    fees = sorted((t for t in charges if _is_fee_line(t)), key=lambda t: (t.date, t.id))
    foreign: dict = defaultdict(list)
    for t in sorted(charges, key=lambda t: (t.date, t.id)):
        if t.merchant is not None and _is_foreign(t) and not _is_fee_line(t):
            foreign[t.date].append(t)

    groups: dict[str, list[tuple[Transaction, Transaction | None]]] = defaultdict(list)
    for fee in fees:
        same_day = foreign.get(fee.date, [])
        charge = same_day.pop(0) if same_day else None
        merchant = charge.merchant if charge is not None and charge.merchant else FALLBACK_MERCHANT
        groups[merchant].append((fee, charge))

    month_count = Decimal(len(observed_months))
    return [_build_leak(merchant, groups[merchant], month_count) for merchant in sorted(groups)]


def fx_fee_ids(leaks: list[Leak]) -> set[str]:
    """Ids of the fee lines (not the foreign charges) covered by ``fx_fee`` leaks."""
    return {tx_id for leak in leaks if leak.kind == LeakKind.fx_fee for tx_id in leak.details.get("fee_ids", [])}


def _build_leak(
    merchant: str, pairs: list[tuple[Transaction, Transaction | None]], month_count: Decimal
) -> Leak:
    total = sum((Decimal(fee.amount) for fee, _ in pairs), Decimal("0.00"))
    monthly = (total / month_count).quantize(_CENT, rounding=ROUND_HALF_UP)
    annual = (monthly * 12).quantize(_CENT, rounding=ROUND_HALF_UP)
    last_fee, last_charge = pairs[-1]
    evidence: list[str] = []
    for fee, charge in pairs:
        evidence.append(fee.id)
        if charge is not None:
            evidence.append(charge.id)
    since = pairs[0][0].date.isoformat()
    return Leak(
        id=_leak_id(merchant, since),
        kind=LeakKind.fx_fee,
        merchant=merchant,
        monthly_amount=monthly,
        annual_amount=annual,
        confidence=CONFIDENCE,
        evidence=evidence,
        summary=(
            f"Pagas en promedio {_money(monthly)} al mes en comisiones por convertir dólares"
            + ("" if merchant == FALLBACK_MERCHANT else f" en {merchant}")
        ),
        details={
            "since": since,
            "fee_each": str(Decimal(last_fee.amount).quantize(_CENT)),
            "occurrences": len(pairs),
            "usd_amount": _usd_amount(last_charge),
            "dates": [fee.date.isoformat() for fee, _ in pairs],
            "fee_ids": [fee.id for fee, _ in pairs],
            "category": "bank_fee",
        },
    )


def _normalize(text: str) -> str:
    decomposed = unicodedata.normalize("NFD", text.upper())
    return "".join(c for c in decomposed if unicodedata.category(c) != "Mn")


def _is_fee_line(t: Transaction) -> bool:
    text = _normalize(t.description)
    return bool(_FEE.search(text) and _CONVERSION.search(text))


def _is_foreign(t: Transaction) -> bool:
    return t.currency.upper() == "USD" or bool(_USD.search(_normalize(t.description)))


def _usd_amount(t: Transaction | None) -> str | None:
    if t is None:
        return None
    match = _USD_AMOUNT.search(_normalize(t.description))
    if match is None:
        return None
    raw = (match.group(1) or match.group(2)).replace(",", "")
    return str(Decimal(raw).quantize(_CENT))


def _leak_id(merchant: str, since: str) -> str:
    """Same formula as ``bond.leaks.report``: ``sha1(kind|merchant|since)[:12]``."""
    key = f"{LeakKind.fx_fee.value}|{merchant}|{since}"
    return hashlib.sha1(key.encode("utf-8")).hexdigest()[:12]


def _money(amount: Decimal) -> str:
    return f"${amount:,.2f}"
