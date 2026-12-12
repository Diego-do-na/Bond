"""Categories (docs/contratos-v2.md §3.4).

- `GET   /v2/categories?period=&ref=`        -> `CategoryList`
- `PATCH /v2/transactions/{tx_id}/category`  -> `CategoryPatchResult` (body `CategoryPatch`
  plus the optional `apply_to_merchant`, default true)

Amounts per category are the signed sum of the period (positive = charges);
`Ingresos` is therefore negative. Errors: 422 `invalid_period`, 404 `no_data`
(no `ref` and no transactions) and 404 `not_found` (unknown transaction).
"""
from __future__ import annotations

from decimal import Decimal

from fastapi import APIRouter
from fastapi.responses import JSONResponse

from bond.api.errors import error_body
from bond.api.v2 import NOT_IMPLEMENTED
from bond.api.v2.schemas import (
    CATEGORIES,
    CategoryInfo,
    CategoryList,
    CategoryPatch,
    CategoryPatchResult,
    PeriodKind,
)
from bond.insights import categorize as cat
from bond.product import workspace

router = APIRouter(prefix="/v2", tags=["v2"], responses=NOT_IMPLEMENTED)


class CategoryPatchBody(CategoryPatch):
    """`CategoryPatch` plus whether the correction covers the whole merchant."""

    apply_to_merchant: bool = True


@router.get("/categories", response_model=CategoryList)
def list_categories(period: PeriodKind | None = None, ref: str | None = None):
    try:
        selected = workspace.parse_period(period, ref)
    except workspace.NoData:
        return JSONResponse(
            status_code=404, content=error_body("no_data", "Todavía no hay estados de cuenta analizados.")
        )
    except ValueError:
        return JSONResponse(status_code=422, content=error_body("invalid_period", "El periodo no es válido."))
    txs = workspace.transactions(selected)
    totals = {name: [0, Decimal("0.00")] for name in CATEGORIES}
    for tx, result in zip(txs, cat.categorize_many(txs)):
        entry = totals[result["category"]]
        entry[0] += 1
        entry[1] += tx.amount
    return CategoryList(
        items=[
            CategoryInfo(name=name, tx_count=count, amount=amount.quantize(Decimal("0.01")))
            for name, (count, amount) in totals.items()
        ]
    )


@router.patch("/transactions/{tx_id}/category", response_model=CategoryPatchResult)
def patch_category(tx_id: str, body: CategoryPatchBody):
    tx = next((t for t in workspace.transactions() if t.id == tx_id), None)
    if tx is None:
        return JSONResponse(status_code=404, content=error_body("not_found", "El movimiento no existe."))
    outcome = cat.set_override(tx, body.category, body.apply_to_merchant)
    return CategoryPatchResult(
        tx_id=tx_id,
        category=body.category,
        previous_category=outcome["previous_category"],
        learned=True,
        similar_updated=outcome["similar_updated"],
    )
