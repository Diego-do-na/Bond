"""Privacy (docs/contratos-v2.md §3.10).

- `GET    /v2/privacy/summary`        -> `PrivacySummary`
- `GET    /v2/privacy/outbound`       -> `OutboundList` (`limit`)
- `POST   /v2/privacy/airplane`       -> `AirplaneState` (body `AirplaneRequest`)
- `DELETE /v2/data?confirm=BORRAR`    -> `DataDeleted`
"""
from __future__ import annotations

from fastapi import APIRouter, Query

from bond.api.v2 import NOT_IMPLEMENTED, not_implemented
from bond.api.v2.schemas import AirplaneRequest, AirplaneState, DataDeleted, OutboundList, PrivacySummary

router = APIRouter(prefix="/v2", tags=["v2"], responses=NOT_IMPLEMENTED)


@router.get("/privacy/summary", response_model=PrivacySummary)
def privacy_summary():
    return not_implemented()


@router.get("/privacy/outbound", response_model=OutboundList)
def privacy_outbound(limit: int = Query(100, ge=1, le=1000)):
    return not_implemented()


@router.post("/privacy/airplane", response_model=AirplaneState)
def set_airplane(body: AirplaneRequest):
    return not_implemented()


@router.delete("/data", response_model=DataDeleted)
def delete_all_data(confirm: str | None = None):
    return not_implemented()
