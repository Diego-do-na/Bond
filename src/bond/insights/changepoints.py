"""Regime changes in monthly spending per category (binary segmentation).

Cost of a segment = sum of squared deviations from its mean (variance cost):
    C(seg) = sum (y_t - mean(seg))^2
Splitting a segment of n points at tau into left/right is accepted when the
BIC criterion favours it (two extra parameters: the break position and the
second mean):
    n * ln(C(whole) / (C(left) + C(right)))  >  2 * ln(n)
plus two guards against inventing changes on flat series: every segment has at
least ``MIN_SEGMENT`` (3) months, and the segment means differ by at least
``MIN_REL_CHANGE`` (20 %). The residual cost is floored at 1 % of the mean per
point so perfectly clean steps do not give infinite gain. The best tau
(minimum C(left)+C(right)) is chosen, then both halves are searched
recursively.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Mapping

MIN_SEGMENT = 3
MIN_REL_CHANGE = 0.20

_MONTHS = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio",
           "agosto", "septiembre", "octubre", "noviembre", "diciembre"]


@dataclass(frozen=True)
class Changepoint:
    category: str
    changed_at: str  # "YYYY-MM", first month of the new level
    before: float
    after: float
    pct: float  # percent change, positive = up
    direction: str  # "up" | "down"
    explain: str


def _cost(ys: list[float]) -> float:
    m = sum(ys) / len(ys)
    return sum((y - m) ** 2 for y in ys)


def _mean(ys: list[float]) -> float:
    return sum(ys) / len(ys)


def _split(ys: list[float], lo: int, hi: int, out: list[int]) -> None:
    n = hi - lo
    if n < 2 * MIN_SEGMENT:
        return
    seg = ys[lo:hi]
    whole = _cost(seg)
    best_t, best_c = None, math.inf
    for t in range(lo + MIN_SEGMENT, hi - MIN_SEGMENT + 1):
        c = _cost(ys[lo:t]) + _cost(ys[t:hi])
        if c < best_c:
            best_t, best_c = t, c
    if best_t is None:
        return
    floor = n * (0.01 * abs(_mean(seg))) ** 2
    if whole <= floor:
        return
    gain = n * math.log(whole / max(best_c, floor))
    ml, mr = _mean(ys[lo:best_t]), _mean(ys[best_t:hi])
    base = max(abs(ml), 1e-9)
    if gain > 2 * math.log(n) and abs(mr - ml) / base >= MIN_REL_CHANGE:
        out.append(best_t)
        _split(ys, lo, best_t, out)
        _split(ys, best_t, hi, out)


def _phrase(category: str, period: str, pct: float, up: bool) -> str:
    month = _MONTHS[int(period[5:7]) - 1]
    verb = "subió" if up else "bajó"
    return f"Tu gasto en {category} {verb} {abs(round(pct))} % desde {month}"


def changepoints(
    monthly_series: Mapping[str, Mapping[str, float]],
) -> list[Changepoint]:
    """``{category: {"YYYY-MM": amount}}`` -> level shifts, sorted by month."""
    result: list[Changepoint] = []
    for category, series in monthly_series.items():
        periods = sorted(series)
        ys = [float(series[p]) for p in periods]
        cuts: list[int] = []
        _split(ys, 0, len(ys), cuts)
        cuts.sort()
        bounds = [0, *cuts, len(ys)]
        for i, t in enumerate(cuts, start=1):
            before = _mean(ys[bounds[i - 1]:t])
            after = _mean(ys[t:bounds[i + 1]])
            pct = (after - before) / before * 100 if before else 0.0
            up = after > before
            result.append(Changepoint(
                category=category, changed_at=periods[t],
                before=round(before, 2), after=round(after, 2),
                pct=round(pct, 1), direction="up" if up else "down",
                explain=_phrase(category, periods[t], pct, up),
            ))
    result.sort(key=lambda c: (c.changed_at, c.category))
    return result
