"""`POST /v2/demo/reset` -> `DemoResetResult`, only with `BOND_DEMO=1` (docs/contratos-v2.md §3.12).

Without `BOND_DEMO=1` the implementation must answer `403 demo_disabled`.
"""
from __future__ import annotations

from fastapi import APIRouter

from bond.api.v2 import NOT_IMPLEMENTED, not_implemented
from bond.api.v2.schemas import DemoResetResult

router = APIRouter(prefix="/v2", tags=["v2"], responses=NOT_IMPLEMENTED)


@router.post("/demo/reset", response_model=DemoResetResult)
def demo_reset():
    return not_implemented()
