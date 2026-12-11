"""Detect bank fees and classify avoidable charges.

Fee classification:

| fee_type | avoidable |
| --- | --- |
| ``anualidad`` | yes |
| ``manejo_de_cuenta`` | yes |
| ``intereses_moratorios`` | yes |
| ``sobregiro`` | yes |
| ``cargo_por_disposicion`` | no |
| ``comision`` | no |

Amounts are averaged over the distinct statement months in ``transactions``;
the annual estimate is that monthly average multiplied by 12. Only positive
charges are included. Nothing here logs transaction descriptions.
"""

from __future__ import annotations

import hashlib
import re
import unicodedata
from collections import defaultdict
from decimal import ROUND_HALF_UP, Decimal

from bond.core.models import Leak, LeakKind, Transaction

__all__ = ["detect_fees"]

_CENT = Decimal("0.01")
_AVOIDABLE = {
    "anualidad",
    "manejo_de_cuenta",
    "intereses_moratorios",
    "sobregiro",
}
_FEE_PATTERNS = (
    (re.compile(r"\bANUALIDAD\b"), "anualidad"),
    (re.compile(r"\bMANEJO\s+DE\s+CUENTA\b"), "manejo_de_cuenta"),
    (re.compile(r"\bINTERESES?\s+MORATORIOS?\b"), "intereses_moratorios"),
    (re.compile(r"\bCARGO\s+POR\s+DISPOSICION\b"), "cargo_por_disposicion"),
    (re.compile(r"\bSOBREGIRO\b"), "sobregiro"),
    (re.compile(r"\bCOMISION(?:ES)?\b"), "comision"),
)
_FEE_LABELS = {
    "anualidad": "Anualidad",
    "manejo_de_cuenta": "Manejo de cuenta",
    "intereses_moratorios": "Intereses moratorios",
    "cargo_por_disposicion": "Cargo por disposición",
    "sobregiro": "Sobregiro",
    "comision": "Comisión bancaria",
}


def detect_fees(transactions: list[Transaction]) -> list[Leak]:
    """Return one ``avoidable_fee`` leak per fee type found.

    A ``bank_fee`` transaction is included even when its description has no
    recognized fee phrase; it is classified as a generic ``comision``.
    """
    fee_groups: dict[str, dict[str, Transaction]] = defaultdict(dict)
    observed_months = {t.date.strftime("%Y-%m") for t in transactions}
    if not observed_months:
        return []

    for transaction in transactions:
        if transaction.amount <= 0:
            continue
        fee_type = _fee_type(transaction)
        if fee_type is not None:
            fee_groups[fee_type][transaction.id] = transaction

    month_count = Decimal(len(observed_months))
    leaks = []
    for fee_type in sorted(fee_groups):
        charges = sorted(fee_groups[fee_type].values(), key=lambda t: (t.date, t.id))
        observed_total = sum((t.amount for t in charges), Decimal("0.00"))
        monthly = (observed_total / month_count).quantize(_CENT, rounding=ROUND_HALF_UP)
        annual = (monthly * 12).quantize(_CENT, rounding=ROUND_HALF_UP)
        evidence = [t.id for t in charges]
        avoidable = fee_type in _AVOIDABLE
        label = _FEE_LABELS[fee_type]
        leaks.append(
            Leak(
                id=_leak_id(fee_type, evidence),
                kind=LeakKind.avoidable_fee,
                merchant=f"Comisión bancaria: {label}",
                monthly_amount=monthly,
                annual_amount=annual,
                confidence=0.8,
                evidence=evidence,
                summary=_summary(fee_type, monthly),
                details={
                    "fee_type": fee_type,
                    "avoidable": avoidable,
                    "occurrences": len(charges),
                    "category": "bank_fee",
                },
            )
        )
    return leaks


def _fee_type(transaction: Transaction) -> str | None:
    description = _normalize(transaction.description)
    for pattern, fee_type in _FEE_PATTERNS:
        if pattern.search(description):
            return fee_type
    if transaction.category == "bank_fee":
        return "comision"
    return None


def _normalize(value: str) -> str:
    decomposed = unicodedata.normalize("NFKD", value.upper())
    without_accents = "".join(char for char in decomposed if not unicodedata.combining(char))
    return re.sub(r"\s+", " ", without_accents)


def _summary(fee_type: str, monthly: Decimal) -> str:
    amount = f"${monthly:,.2f}"
    if fee_type == "manejo_de_cuenta":
        return (
            f"Tu banco cobra {amount} de manejo de cuenta; muchas cuentas lo "
            "eliminan con saldo mínimo o nómina"
        )
    if fee_type == "anualidad":
        return f"Tu banco cobra {amount} al mes en anualidad; pregunta si puedes eliminarla o cambiar de tarjeta"
    if fee_type == "intereses_moratorios":
        return f"Tu banco cobra {amount} al mes en intereses moratorios; revisa cómo evitar estos cargos"
    if fee_type == "sobregiro":
        return f"Tu banco cobra {amount} al mes por sobregiro; pregunta cómo evitar este cargo"
    if fee_type == "cargo_por_disposicion":
        return f"Tu banco cobra {amount} al mes por disposiciones de efectivo; compara opciones sin comisión"
    return f"Tu banco cobra {amount} al mes en comisiones; revisa si puedes eliminar este cargo"


def _leak_id(fee_type: str, evidence: list[str]) -> str:
    key = "|".join([LeakKind.avoidable_fee.value, fee_type, *evidence])
    return hashlib.sha1(key.encode("utf-8")).hexdigest()[:16]
