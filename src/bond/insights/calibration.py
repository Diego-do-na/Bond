"""Confidence calibration from the user's decisions.

Confidence is split in 5 equal intervals (0-0.2, ..., 0.8-1.0). Each decision
is a leak the user resolved (accepted) or ignored (rejected). Per interval the
calibrated confidence is a smoothed acceptance rate with a prior pulling it
toward the original confidence::

    calibrated = (PRIOR_WEIGHT * confidence + accepted) / (PRIOR_WEIGHT + decisions)

With no decisions in the interval the original confidence is kept.
"""
from __future__ import annotations

from dataclasses import dataclass

BINS = 5
PRIOR_WEIGHT = 4.0

Decision = tuple[float, bool]  # (original confidence, accepted)


def bin_of(confidence: float) -> int:
    return min(BINS - 1, max(0, int(confidence * BINS)))


@dataclass(frozen=True)
class Calibrated:
    confidence: float
    decisions: int  # decisions in the leak's interval used to calibrate


def calibrate(confidence: float, decisions: list[Decision]) -> Calibrated:
    b = bin_of(confidence)
    inside = [ok for conf, ok in decisions if bin_of(conf) == b]
    n = len(inside)
    if n == 0:
        return Calibrated(round(confidence, 4), 0)
    value = (PRIOR_WEIGHT * confidence + sum(inside)) / (PRIOR_WEIGHT + n)
    return Calibrated(round(min(1.0, max(0.0, value)), 4), n)


def explain(result: Calibrated, original: float) -> str:
    """Spanish sentence saying how many decisions the calibration used."""
    if result.decisions == 0:
        return (
            f"Confianza {original:.0%}: todavía no hay decisiones tuyas en este rango, "
            "así que se usa la confianza original."
        )
    word = "decisión" if result.decisions == 1 else "decisiones"
    return (
        f"Confianza original {original:.0%}, calibrada a {result.confidence:.0%} "
        f"con {result.decisions} {word} tuyas en este rango."
    )
