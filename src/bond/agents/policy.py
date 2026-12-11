"""Hard, model-free rules for choosing an action for each detected leak.

| Leak kind | Rule | Action |
| --- | --- | --- |
| duplicate_charge | Always dispute the duplicate charge. | claim_email |
| price_increase | Ignore an annual increase below 300 MXN; otherwise cancel. | ignore / cancel_email |
| ghost_subscription | Ignore confidence below 0.6; replace software only when feasible; otherwise cancel. | ignore / replace_with_miniapp / cancel_email |
| avoidable_fee | Dispute a one-off fee (occurrences == 1); ignore recurring fees. | claim_email / ignore |

The ghost-subscription category is read from ``leak.details["category"]``.
Every rationale states the rule and its relevant amount, confidence,
category, feasibility, or occurrence count for the decision panel.
"""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from typing import TYPE_CHECKING

from bond.core.models import ActionKind, Leak, LeakKind

if TYPE_CHECKING:
    from bond.replace.evaluator import Feasibility


@dataclass(frozen=True)
class Decision:
    kind: ActionKind
    rationale_es: str
    confidence: float


_PRICE_INCREASE_THRESHOLD = Decimal("300")
_GHOST_CONFIDENCE_THRESHOLD = 0.6


def decide(leak: Leak, feasibility: Feasibility | None) -> Decision:
    """Apply SPEC 5.8 rules without invoking an LLM."""
    confidence = leak.confidence

    if leak.kind == LeakKind.duplicate_charge:
        return Decision(
            kind=ActionKind.claim_email,
            rationale_es=(
                f"El cargo duplicado suma {leak.annual_amount:.2f} MXN al año; "
                "la regla indica reclamarlo."
            ),
            confidence=confidence,
        )

    if leak.kind == LeakKind.price_increase:
        amount = leak.annual_amount
        if amount < _PRICE_INCREASE_THRESHOLD:
            return Decision(
                kind=ActionKind.ignore,
                rationale_es=(
                    f"El aumento anual es de {amount:.2f} MXN, menor a "
                    f"{_PRICE_INCREASE_THRESHOLD:.2f} MXN; se ignora."
                ),
                confidence=confidence,
            )
        return Decision(
            kind=ActionKind.cancel_email,
            rationale_es=(
                f"El aumento anual es de {amount:.2f} MXN, igual o mayor a "
                f"{_PRICE_INCREASE_THRESHOLD:.2f} MXN; se propone cancelar."
            ),
            confidence=confidence,
        )

    if leak.kind == LeakKind.ghost_subscription:
        category = leak.details.get("category")
        if confidence < _GHOST_CONFIDENCE_THRESHOLD:
            return Decision(
                kind=ActionKind.ignore,
                rationale_es=(
                    f"La confianza es {confidence:.2f}, menor a "
                    f"{_GHOST_CONFIDENCE_THRESHOLD:.1f}; se ignora la fuga."
                ),
                confidence=confidence,
            )
        if category == "software" and feasibility is not None and feasibility.replaceable:
            return Decision(
                kind=ActionKind.replace_with_miniapp,
                rationale_es=(
                    f"La categoría es software, el servicio es reemplazable y "
                    f"el gasto anual es {leak.annual_amount:.2f} MXN; se propone "
                    "una mini-app en lugar de la suscripción."
                ),
                confidence=min(confidence, feasibility.confidence),
            )
        if feasibility is None:
            replaceability = "sin evaluación de reemplazo"
        elif feasibility.replaceable:
            replaceability = "reemplazable"
        else:
            replaceability = "no reemplazable"
        replacement_rule = (
            f"el servicio es {replaceability}"
            if category == "software"
            else f"la categoría no es software y el servicio es {replaceability}"
        )
        return Decision(
            kind=ActionKind.cancel_email,
            rationale_es=(
                f"La categoría es {category or 'no especificada'}, la confianza "
                f"es {confidence:.2f} y {replacement_rule}; se "
                f"propone cancelar el gasto anual de {leak.annual_amount:.2f} MXN."
            ),
            confidence=confidence,
        )

    if leak.kind == LeakKind.avoidable_fee:
        occurrences = leak.details.get("occurrences")
        if occurrences == 1:
            return Decision(
                kind=ActionKind.claim_email,
                rationale_es=(
                    f"La comisión ocurrió {occurrences} vez y suma "
                    f"{leak.annual_amount:.2f} MXN; al ser un cargo puntual, "
                    "se propone reclamarla."
                ),
                confidence=confidence,
            )
        if occurrences is None:
            rationale = (
                f"No hay un número de ocurrencias confirmado ({leak.annual_amount:.2f} "
                "MXN al año); como no se confirmó que sea un cargo puntual, se ignora."
            )
        else:
            rationale = (
                f"La comisión tiene {occurrences} ocurrencias y suma "
                f"{leak.annual_amount:.2f} MXN; al ser recurrente, se ignora y se reporta."
            )
        return Decision(
            kind=ActionKind.ignore,
            rationale_es=rationale,
            confidence=confidence,
        )

    raise ValueError(f"Unsupported leak kind: {leak.kind}")
