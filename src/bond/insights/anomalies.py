"""Robust outlier detection for charges (median / MAD).

Formulas
    median  m   = median(x_1..x_n)
    MAD         = median(|x_i - m|)
    robust z    = 0.6745 * (x - m) / MAD          (0.6745 = Phi^-1(0.75), so z
                                                    matches a normal z-score)
    A charge is anomalous when ``z > Z_THRESHOLD`` (3.5, Iglewicz-Hoaglin) and
    the group has at least ``MIN_OBSERVATIONS`` (4) charges.
    If MAD = 0 (most amounts identical) z is undefined, so the fallback is the
    relative deviation ``(x - m) / m > REL_THRESHOLD`` (0.5).
    ratio       = x / m   ("2.8x lo habitual").

Only charges (amount > 0) are analysed, so payroll and other income never
flag. Groups are ``merchant`` or ``category``; transactions without the key
are skipped. Nothing here logs descriptions.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from statistics import median
from typing import Iterable, Literal

from bond.core.models import Transaction

Z_THRESHOLD = 3.5
REL_THRESHOLD = 0.5
MIN_OBSERVATIONS = 4
_K = 0.6745


@dataclass(frozen=True)
class AnomalyResult:
    tx_id: str
    date: date
    merchant: str | None
    category: str | None
    amount: Decimal
    expected: Decimal
    z: float
    ratio: float
    explain: str


def robust_z(x: float, med: float, mad: float) -> float:
    """``0.6745 * (x - med) / mad``; ``+-inf`` (or 0 if equal) when ``mad`` is 0."""
    if mad == 0:
        return 0.0 if x == med else (float("inf") if x > med else float("-inf"))
    return _K * (x - med) / mad


def _fmt_ratio(r: float) -> str:
    return str(int(r)) if r == int(r) else f"{r:.1f}"


def anomalies(
    transactions: Iterable[Transaction],
    by: Literal["merchant", "category"] = "merchant",
) -> list[AnomalyResult]:
    """Charges whose robust z exceeds 3.5, ordered by date then id."""
    if by not in ("merchant", "category"):
        raise ValueError("by must be 'merchant' or 'category'")
    groups: dict[str, list[Transaction]] = {}
    for tx in transactions:
        key = getattr(tx, by)
        if key and tx.amount > 0:
            groups.setdefault(key, []).append(tx)

    found: list[AnomalyResult] = []
    for key, txs in groups.items():
        if len(txs) < MIN_OBSERVATIONS:
            continue
        values = [float(t.amount) for t in txs]
        med = median(values)
        if med <= 0:
            continue
        mad = median(abs(v - med) for v in values)
        for tx, v in zip(txs, values):
            z = robust_z(v, med, mad)
            if mad > 0:
                flagged = z > Z_THRESHOLD
            else:
                flagged = (v - med) / med > REL_THRESHOLD
            if not flagged:
                continue
            ratio = v / med
            label = "cargo de" if by == "merchant" else "cargo en"
            found.append(
                AnomalyResult(
                    tx_id=tx.id,
                    date=tx.date,
                    merchant=tx.merchant,
                    category=tx.category,
                    amount=tx.amount,
                    expected=Decimal(str(round(med, 2))).quantize(Decimal("0.01")),
                    z=z,
                    ratio=round(ratio, 2),
                    explain=f"Este {label} {key} es {_fmt_ratio(round(ratio, 1))}× lo habitual",
                )
            )
    found.sort(key=lambda a: (a.date, a.tx_id))
    return found
