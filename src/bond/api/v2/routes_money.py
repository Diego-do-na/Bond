"""Money screen (docs/contratos-v2.md §3.3). Every route takes `period` and `ref`.

- `GET /v2/money/summary`   -> `MoneySummary`
- `GET /v2/money/trend`     -> `MoneyTrend`
- `GET /v2/money/upcoming`  -> `MoneyUpcoming` (`days`, default 30)
- `GET /v2/money/forecast`  -> `MoneyForecast` (`metric`, `category`)
- `GET /v2/money/anomalies` -> `AnomalyList`
- `GET /v2/money/habits`    -> `HabitList`
- `GET /v2/money/sources`   -> `SourceList`
"""
from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Query

from bond.api.v2 import NOT_IMPLEMENTED, not_implemented
from bond.api.v2.schemas import (
    AnomalyList,
    Category,
    HabitList,
    MoneyForecast,
    MoneySummary,
    MoneyTrend,
    MoneyUpcoming,
    PeriodKind,
    SourceList,
)

router = APIRouter(prefix="/v2/money", tags=["v2"], responses=NOT_IMPLEMENTED)


@router.get("/summary", response_model=MoneySummary)
def money_summary(period: PeriodKind | None = None, ref: str | None = None):
    return not_implemented()


@router.get("/trend", response_model=MoneyTrend)
def money_trend(period: PeriodKind | None = None, ref: str | None = None):
    return not_implemented()


@router.get("/upcoming", response_model=MoneyUpcoming)
def money_upcoming(days: int = Query(30, ge=1, le=120)):
    return not_implemented()


@router.get("/forecast", response_model=MoneyForecast)
def money_forecast(
    metric: Literal["expenses", "income", "balance"] = "expenses",
    category: Category | None = None,
):
    return not_implemented()


@router.get("/anomalies", response_model=AnomalyList)
def money_anomalies(period: PeriodKind | None = None, ref: str | None = None):
    return not_implemented()


@router.get("/habits", response_model=HabitList)
def money_habits():
    return not_implemented()


@router.get("/sources", response_model=SourceList)
def money_sources():
    return not_implemented()
