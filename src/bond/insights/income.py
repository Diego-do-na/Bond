"""Recurring income sources (payroll, freelance deposits).

Method
    Credits are the transactions with ``amount < 0`` (positive = charge). They
    are grouped by normalized description (digits and extra spaces removed),
    because several payrolls share the merchant "Nómina". A group needs at
    least ``MIN_OCCURRENCES`` (2) deposits to be reported. Gaps between
    consecutive deposits (days) decide the cadence from their median:

    * ``quincenal``: median gap 12 to 17 days and at least 3 deposits.
    * ``mensual``: median gap 26 to 35 days and at least 3 deposits.
    * ``irregular``: anything else with 2 or more deposits (freelance work).

    Typical amount = median of the absolute amounts. Next date (regular
    cadences only) is the first date after the last deposit that matches the
    observed "anchor" days of the month (``end`` = last day of the month, so
    "15 and last day" works in February too). Irregular sources have no next
    date.

Assumptions
    A single deposit is not a source. Gaps are measured in calendar days. The
    next date is a statistical estimate, not a promise. Descriptions are never
    logged.
"""

from __future__ import annotations

import calendar
import re
from collections import Counter
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal
from statistics import median
from typing import Iterable, Literal, Sequence

from bond.core.models import Transaction

MIN_OCCURRENCES = 2
MIN_REGULAR = 3
QUINCENAL_GAP = (12, 17)
MENSUAL_GAP = (26, 35)
_TWO = Decimal("0.01")

Cadence = Literal["quincenal", "mensual", "irregular"]


@dataclass(frozen=True)
class IncomeSource:
    label: str
    cadence: Cadence
    typical_amount: Decimal  # positive, 2 decimals
    next_date: date | None
    last_date: date
    occurrences: int
    tx_ids: list[str]
    explain: str
    anchors: tuple[int, ...] = ()  # days of month (0 = last day); empty if irregular


def detect(transactions: Iterable[Transaction]) -> list[IncomeSource]:
    """Recurring income sources sorted by typical amount (desc), then label."""
    groups: dict[str, list[Transaction]] = {}
    for t in transactions:
        if t.amount < 0:
            groups.setdefault(_key(t), []).append(t)

    out: list[IncomeSource] = []
    for key, txs in groups.items():
        if len(txs) < MIN_OCCURRENCES:
            continue
        txs.sort(key=lambda t: (t.date, t.id))
        out.append(_build(key, txs))
    out.sort(key=lambda s: (-s.typical_amount, s.label))
    return out


def _key(t: Transaction) -> str:
    text = re.sub(r"\d+", " ", t.description.upper())
    return re.sub(r"\s+", " ", text).strip() or (t.merchant or "INGRESO")


def _anchor(d: date) -> int:
    """Day of month, with 0 meaning 'last day of the month'."""
    return 0 if d.day == calendar.monthrange(d.year, d.month)[1] else d.day


def _matches(d: date, anchors: Sequence[int]) -> bool:
    return _anchor(d) in anchors or d.day in anchors


def next_date(last: date, anchors: Sequence[int]) -> date:
    """First date after ``last`` whose day matches an anchor (0 = last day of month)."""
    d = last + timedelta(days=1)
    for _ in range(62):
        if _matches(d, anchors):
            return d
        d += timedelta(days=1)
    return last + timedelta(days=30)  # unreachable with sane anchors


def _build(key: str, txs: list[Transaction]) -> IncomeSource:
    dates = [t.date for t in txs]
    gaps = [(b - a).days for a, b in zip(dates, dates[1:])]
    gap = median(gaps)
    typical = Decimal(str(median(-t.amount for t in txs))).quantize(_TWO)

    cadence: Cadence = "irregular"
    if len(txs) >= MIN_REGULAR:
        if QUINCENAL_GAP[0] <= gap <= QUINCENAL_GAP[1]:
            cadence = "quincenal"
        elif MENSUAL_GAP[0] <= gap <= MENSUAL_GAP[1]:
            cadence = "mensual"

    nxt: date | None = None
    anchors: list[int] = []
    if cadence != "irregular":
        count = 2 if cadence == "quincenal" else 1
        anchors = [a for a, _ in Counter(_anchor(d) for d in dates).most_common(count)]
        nxt = next_date(dates[-1], anchors)

    label = key.title()
    explain = (
        f"{label}: {len(txs)} abonos, separación mediana de {gap:g} días, "
        f"monto típico ${typical:,.2f} (mediana)."
    )
    if nxt:
        explain += f" Próximo abono estimado: {nxt.isoformat()}."
    else:
        explain += " Sin patrón regular: no se estima la próxima fecha."
    return IncomeSource(label, cadence, typical, nxt, dates[-1], len(txs), [t.id for t in txs], explain, tuple(anchors))
