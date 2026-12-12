"""Dinero (docs/contratos-v2.md §3.3). Figures are built in `bond.product.money`.

Query: `period` (`month|quarter|year`, default `month`) and `ref` (`2026-11`,
`2026-Q4`, `2026`; default the period that holds the latest transaction).
Errors: 422 `invalid_period`, 404 `no_data` (no `ref` and no transactions).
Amounts are 2-decimal strings; income is `expenses`' opposite (income = minus the
sum of credits). Every response adds `tx_refs` (ids of the transactions behind
the numbers, for "¿De dónde sale?") and `explain` (short / detail / method / trace).
Statements carry no running balance, so projected balances start at "0.00" and
the `explain` says so.

- `GET /v2/money/summary`   -> `MoneySummary` (income, expenses, balance, categories with
  share and change vs the previous period, top 5 normalized merchants)
- `GET /v2/money/trend`     -> `MoneyTrend` (last 6 months up to the period) + `forecast`
  (next month with an 80 % interval)
- `GET /v2/money/upcoming`  -> `MoneyUpcoming` (`days` 1-120, default 30; expected income has a
  negative amount)
- `GET /v2/money/forecast`  -> `MoneyForecast` (`metric=expenses|income`: monthly actuals + 3 months
  of forecast; `metric=balance`: 30 daily points and `lowest`, the day with the least margin)
- `GET /v2/money/anomalies` -> `AnomalyList` (charges of the period far from their usual amount)
- `GET /v2/money/habits`    -> `HabitList` (regime changes in monthly spending per category)
- `GET /v2/money/sources`   -> `SourceList` (statement runs, period, movements, load date,
  watch-folder state)

Examples
    GET /v2/money/summary?period=quarter&ref=2026-Q4
        {"period": {"kind": "quarter", "ref": "2026-Q4"}, "income": "92000.00",
         "expenses": "61234.50", "balance": "30765.50", "savings_rate": 0.3344,
         "by_category": [{"category": "Súper", "amount": "9800.00", "share": 0.16,
                          "tx_count": 12, "delta_pct": 4.2}], "top_merchants": [...],
         "explain": {...}, "tx_refs": ["a1b2c3d4e5f60718", ...]}
    GET /v2/money/trend?period=year&ref=2026
        {"points": [{"period": "2026-06", "income": "62000.00", ...}, ...],
         "forecast": {"period": "2026-12", "forecast": "20100.00", "low": "17500.00",
                      "high": "22700.00", "actual": null}, ...}
    GET /v2/money/forecast?metric=balance
        {"metric": "balance", "points": [{"period": "2026-12-01", "forecast": "-499.00"}, ...],
         "lowest": {"date": "2026-12-06", "balance": "-1198.00"}, ...}
    GET /v2/money/upcoming?days=45
"""
from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Query
from fastapi.responses import JSONResponse

from bond.api.errors import error_body
from bond.api.v2 import NOT_IMPLEMENTED
from bond.api.v2.schemas import (
    AnomalyList,
    BalancePoint,
    Category,
    Explain,
    ForecastPoint,
    HabitList,
    MoneyForecast,
    MoneySummary,
    MoneyTrend,
    MoneyUpcoming,
    Period,
    PeriodKind,
    SourceList,
)
from bond.product import money, workspace

router = APIRouter(prefix="/v2/money", tags=["v2"], responses=NOT_IMPLEMENTED)


class MoneySummaryOut(MoneySummary):
    tx_refs: list[str]


class MoneyTrendOut(MoneyTrend):
    forecast: ForecastPoint | None = None
    tx_refs: list[str]


class MoneyUpcomingOut(MoneyUpcoming):
    tx_refs: list[str]


class MoneyForecastOut(MoneyForecast):
    lowest: BalancePoint | None = None
    tx_refs: list[str]


class AnomalyListOut(AnomalyList):
    explain: Explain
    tx_refs: list[str]


class HabitListOut(HabitList):
    explain: Explain
    tx_refs: list[str]


class SourceListOut(SourceList):
    explain: Explain
    tx_refs: list[str]


def _no_data() -> JSONResponse:
    return JSONResponse(status_code=404, content=error_body("no_data", "Todavía no hay estados de cuenta analizados."))


def _period(period: str | None, ref: str | None) -> Period | JSONResponse:
    try:
        return workspace.parse_period(period, ref)
    except workspace.NoData:
        return _no_data()
    except ValueError:
        return JSONResponse(status_code=422, content=error_body("invalid_period", "El periodo no es válido."))


@router.get("/summary", response_model=MoneySummaryOut)
def money_summary(period: PeriodKind | None = None, ref: str | None = None):
    selected = _period(period, ref)
    if isinstance(selected, JSONResponse):
        return selected
    return MoneySummaryOut(**money.summary(selected))


@router.get("/trend", response_model=MoneyTrendOut)
def money_trend(period: PeriodKind | None = None, ref: str | None = None):
    selected = _period(period, ref)
    if isinstance(selected, JSONResponse):
        return selected
    try:
        return MoneyTrendOut(**money.trend(selected))
    except workspace.NoData:
        return _no_data()


@router.get("/upcoming", response_model=MoneyUpcomingOut)
def money_upcoming(days: int = Query(30, ge=1, le=120)):
    try:
        return MoneyUpcomingOut(**money.upcoming(days))
    except workspace.NoData:
        return _no_data()


@router.get("/forecast", response_model=MoneyForecastOut)
def money_forecast(
    metric: Literal["expenses", "income", "balance"] = "expenses",
    category: Category | None = None,
):
    try:
        return MoneyForecastOut(**money.forecast(metric, category))
    except workspace.NoData:
        return _no_data()


@router.get("/anomalies", response_model=AnomalyListOut)
def money_anomalies(period: PeriodKind | None = None, ref: str | None = None):
    selected = _period(period, ref)
    if isinstance(selected, JSONResponse):
        return selected
    return AnomalyListOut(**money.anomalies(selected))


@router.get("/habits", response_model=HabitListOut)
def money_habits():
    return HabitListOut(**money.habits())


@router.get("/sources", response_model=SourceListOut)
def money_sources():
    return SourceListOut(**money.sources())
