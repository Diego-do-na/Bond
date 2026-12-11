"""`GET /v2/overview?period=&ref=` -> `Overview` (docs/contratos-v2.md §3.1)."""
from __future__ import annotations

from fastapi import APIRouter

from bond.api.v2 import NOT_IMPLEMENTED, not_implemented
from bond.api.v2.schemas import Overview, PeriodKind

router = APIRouter(prefix="/v2", tags=["v2"], responses=NOT_IMPLEMENTED)


@router.get("/overview", response_model=Overview)
def get_overview(period: PeriodKind | None = None, ref: str | None = None):
    return not_implemented()
