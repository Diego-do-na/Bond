"""Categories (docs/contratos-v2.md §3.4).

- `GET   /v2/categories?period=&ref=`        -> `CategoryList`
- `PATCH /v2/transactions/{tx_id}/category`  -> `CategoryPatchResult` (body `CategoryPatch`)
"""
from __future__ import annotations

from fastapi import APIRouter

from bond.api.v2 import NOT_IMPLEMENTED, not_implemented
from bond.api.v2.schemas import CategoryList, CategoryPatch, CategoryPatchResult, PeriodKind

router = APIRouter(prefix="/v2", tags=["v2"], responses=NOT_IMPLEMENTED)


@router.get("/categories", response_model=CategoryList)
def list_categories(period: PeriodKind | None = None, ref: str | None = None):
    return not_implemented()


@router.patch("/transactions/{tx_id}/category", response_model=CategoryPatchResult)
def patch_category(tx_id: str, body: CategoryPatch):
    return not_implemented()
