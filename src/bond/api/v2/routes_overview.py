"""`GET /v2/overview?period=&ref=` -> `Overview` (docs/contratos-v2.md §3.1).

Figures are defined in `bond.product.workspace`. Errors: 422 `invalid_period`,
404 `no_data` (no `ref` and the workspace has no transactions).
"""
from __future__ import annotations

from fastapi import APIRouter
from fastapi.responses import JSONResponse

from bond.api.errors import error_body
from bond.api.v2 import NOT_IMPLEMENTED
from bond.api.v2.schemas import Overview, PeriodKind
from bond.product import workspace

router = APIRouter(prefix="/v2", tags=["v2"], responses=NOT_IMPLEMENTED)


@router.get("/overview", response_model=Overview)
def get_overview(period: PeriodKind | None = None, ref: str | None = None):
    try:
        selected = workspace.parse_period(period, ref)
    except workspace.NoData:
        return JSONResponse(
            status_code=404, content=error_body("no_data", "Todavía no hay estados de cuenta analizados.")
        )
    except ValueError:
        return JSONResponse(status_code=422, content=error_body("invalid_period", "El periodo no es válido."))
    return Overview(**workspace.overview(selected))
