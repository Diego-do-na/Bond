"""Monthly forecast (Holt linear trend) and projected daily balance.

``monthly(series, horizon=3)``
    Holt's linear exponential smoothing::

        l_t = a * y_t + (1 - a) * (l_{t-1} + b_{t-1})
        b_t = B * (l_t - l_{t-1}) + (1 - B) * b_{t-1}
        yhat_{t+h} = l_t + h * b_t

    Start: ``l_0 = y_0``, ``b_0 = y_1 - y_0``. ``a`` (alpha) and ``B`` (beta)
    are chosen by grid search over 0.05..0.95 (step 0.05) minimizing the SSE of
    the one-step-ahead errors ``y_t - (l_{t-1} + b_{t-1})`` for t >= 1. Ties
    keep the smaller alpha, then beta (deterministic).

    80 % interval from residuals: ``sigma = sqrt(SSE / max(n - 3, 1))`` (two
    smoothing parameters plus the initial state are estimated) and
    ``yhat_h +- 1.2816 * sigma * sqrt(h)``. The sqrt(h) widening is a simple
    random-walk approximation, not the exact Holt variance.

    Assumptions: evenly spaced periods, at least 3 points, errors roughly
    normal and independent. Amounts are not clipped (a forecast may go below
    zero; the caller decides).

``balance(start_balance, days, transactions)``
    Day-by-day balance. Each day adds the expected income of the recurring
    sources of ``income.detect`` and subtracts the recurring charges of
    ``upcoming`` (monthly ones repeat inside the horizon). Day 1 is the day
    after ``today`` (default: last transaction date). Variable spending (food,
    transport...) is NOT included, so the result is an optimistic floor of
    commitments: the "lowest margin" day is where the balance is lowest.
"""

from __future__ import annotations

import calendar
import math
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal
from typing import Iterable, Sequence

from bond.core.models import Leak, Transaction
from bond.insights import income, upcoming

Z80 = 1.2815515655446004
_GRID = [round(0.05 * i, 2) for i in range(1, 20)]
_TWO = Decimal("0.01")


@dataclass(frozen=True)
class ForecastPoint:
    step: int  # 1 = next period
    forecast: Decimal
    low: Decimal
    high: Decimal


@dataclass(frozen=True)
class HoltForecast:
    alpha: float
    beta: float
    level: float
    trend: float
    sse: float
    sigma: float
    points: list[ForecastPoint]
    explain: str


def _run(y: Sequence[float], a: float, b: float) -> tuple[float, float, float]:
    level, trend = y[0], y[1] - y[0]
    sse = 0.0
    for v in y[1:]:
        pred = level + trend
        sse += (v - pred) ** 2
        new_level = a * v + (1 - a) * pred
        trend = b * (new_level - level) + (1 - b) * trend
        level = new_level
    return sse, level, trend


def _money(x: float) -> Decimal:
    return Decimal(repr(round(x, 2))).quantize(_TWO)


def monthly(series: Sequence[Decimal | float | int], horizon: int = 3) -> HoltForecast:
    """Holt forecast of the next ``horizon`` periods with an 80 % interval."""
    y = [float(v) for v in series]
    if len(y) < 3:
        raise ValueError("at least 3 periods are needed")
    if horizon < 1:
        raise ValueError("horizon must be >= 1")

    best = None
    for a in _GRID:
        for b in _GRID:
            sse, level, trend = _run(y, a, b)
            if best is None or sse < best[0] - 1e-9:
                best = (sse, a, b, level, trend)
    assert best is not None
    sse, a, b, level, trend = best
    sigma = math.sqrt(sse / max(len(y) - 3, 1))

    points = []
    for h in range(1, horizon + 1):
        mid = level + h * trend
        half = Z80 * sigma * math.sqrt(h)
        points.append(ForecastPoint(h, _money(mid), _money(mid - half), _money(mid + half)))
    explain = (
        f"Holt lineal con {len(y)} periodos (alpha {a:.2f}, beta {b:.2f}, elegidos minimizando el error). "
        f"Tendencia de ${trend:,.2f} por periodo; intervalo de 80 % con desviación de ${sigma:,.2f}."
    )
    return HoltForecast(a, b, level, trend, sse, sigma, points, explain)


@dataclass(frozen=True)
class BalanceDay:
    date: date
    income: Decimal
    charges: Decimal
    balance: Decimal


@dataclass(frozen=True)
class BalanceForecast:
    start_balance: Decimal
    days: list[BalanceDay]
    lowest: BalanceDay
    explain: str


def _month_dates(first: date, until: date, day: int):
    d = first
    while d <= until:
        yield d
        index = d.year * 12 + d.month  # next month (0-based month = d.month - 1, plus 1)
        year, month = divmod(index, 12)
        month += 1
        d = date(year, month, min(day, calendar.monthrange(year, month)[1]))


def balance(
    start_balance: Decimal | float | int,
    days: int = 30,
    transactions: Sequence[Transaction] = (),
    today: date | None = None,
    leaks: Iterable[Leak] | None = None,
) -> BalanceForecast:
    """Projected balance for the ``days`` days after ``today``."""
    if days < 1:
        raise ValueError("days must be >= 1")
    start = Decimal(str(start_balance)).quantize(_TWO)
    txs = list(transactions)
    today = today or (max(t.date for t in txs) if txs else date.today())
    end = today + timedelta(days=days)

    inflow: dict[date, Decimal] = {}
    outflow: dict[date, Decimal] = {}

    for src in income.detect(txs):
        if src.next_date is None:
            continue
        d = src.next_date
        while d <= end:
            if d > today:
                inflow[d] = inflow.get(d, Decimal(0)) + src.typical_amount
            d = income.next_date(d, src.anchors)

    for ch in upcoming.charges(txs, days=days, today=today, leaks=leaks):
        dates = [ch.date] if ch.cadence != "monthly" else _month_dates(ch.date, end, ch.date.day)
        for d in dates:
            if today < d <= end:
                outflow[d] = outflow.get(d, Decimal(0)) + ch.amount

    rows: list[BalanceDay] = []
    running = start
    for i in range(1, days + 1):
        d = today + timedelta(days=i)
        inc, out = inflow.get(d, Decimal("0.00")), outflow.get(d, Decimal("0.00"))
        running += inc - out
        rows.append(BalanceDay(d, inc.quantize(_TWO), out.quantize(_TWO), running.quantize(_TWO)))

    lowest = min(rows, key=lambda r: (r.balance, r.date))
    explain = (
        f"Saldo de ${start:,.2f} más abonos recurrentes menos cargos recurrentes esperados en {days} días. "
        f"No incluye gastos variables. El día con menor margen es {lowest.date.isoformat()} "
        f"con ${lowest.balance:,.2f}."
    )
    return BalanceForecast(start, rows, lowest, explain)
