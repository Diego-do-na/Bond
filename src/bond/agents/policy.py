"""Hard, model-free rules for choosing an action for each detected leak.

| Leak kind | Rule | Action |
| --- | --- | --- |
| duplicate_charge | Always dispute the duplicate charge. | claim_email |
| price_increase | Ignore an annual increase below 300 MXN; otherwise cancel. | ignore / cancel_email |
| ghost_subscription | Ignore confidence below 0.6; replace software only when feasible; otherwise cancel. | ignore / replace_with_miniapp / cancel_email |
| avoidable_fee | Dispute a one-off fee (occurrences == 1); ignore recurring fees. | claim_email / ignore |
| free_trial_converted | Cancel the converted trial. | cancel_email |
| fx_fee | Report only. | ignore |
| overlapping_service | Report only; the user chooses which to keep. | ignore |

The ghost-subscription category is read from ``leak.details["category"]``.
Every decision carries a human ``explain`` (short/detail/method/trace) built by
``bond.agents.narrate``; ``rationale_es`` is its ``short`` line.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from bond.agents import narrate
from bond.core.models import ActionKind, Leak, LeakKind

if TYPE_CHECKING:
    from bond.replace.evaluator import Feasibility


@dataclass(frozen=True)
class Decision:
    kind: ActionKind
    rationale_es: str
    confidence: float
    explain: dict | None = None


_PRICE_INCREASE_THRESHOLD = narrate.PRICE_INCREASE_THRESHOLD
_GHOST_CONFIDENCE_THRESHOLD = narrate.GHOST_CONFIDENCE_THRESHOLD


def _choose(leak: Leak, feasibility: Feasibility | None) -> tuple[ActionKind, float]:
    """Pick the action kind and its confidence. Pure rules, no LLM."""
    confidence = leak.confidence
    kind = leak.kind

    if kind == LeakKind.duplicate_charge:
        return ActionKind.claim_email, confidence
    if kind == LeakKind.price_increase:
        if leak.annual_amount < _PRICE_INCREASE_THRESHOLD:
            return ActionKind.ignore, confidence
        return ActionKind.cancel_email, confidence
    if kind == LeakKind.ghost_subscription:
        if confidence < _GHOST_CONFIDENCE_THRESHOLD:
            return ActionKind.ignore, confidence
        if (
            leak.details.get("category") == "software"
            and feasibility is not None
            and feasibility.replaceable
        ):
            return ActionKind.replace_with_miniapp, min(confidence, feasibility.confidence)
        return ActionKind.cancel_email, confidence
    if kind == LeakKind.avoidable_fee:
        if leak.details.get("occurrences") == 1:
            return ActionKind.claim_email, confidence
        return ActionKind.ignore, confidence
    if kind == LeakKind.free_trial_converted:
        return ActionKind.cancel_email, confidence
    if kind in (LeakKind.fx_fee, LeakKind.overlapping_service):
        return ActionKind.ignore, confidence
    raise ValueError(f"Unsupported leak kind: {leak.kind}")


def decide(leak: Leak, feasibility: Feasibility | None) -> Decision:
    """Apply the rules above without invoking an LLM."""
    kind, confidence = _choose(leak, feasibility)
    explain = narrate.explain_decision(leak, kind, feasibility)
    return Decision(
        kind=kind,
        rationale_es=explain["short"],
        confidence=confidence,
        explain=explain,
    )
