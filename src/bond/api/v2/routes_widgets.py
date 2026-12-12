"""Pinned widgets: Consultor answers as live cards (docs/contratos-v2.md §3.6).

- `GET    /v2/widgets`             -> `WidgetList` (in board order)
- `POST   /v2/widgets`             -> `201 Widget` (body `WidgetCreate`)
- `PATCH  /v2/widgets/order`       -> `WidgetList` (body `{"ids": [...]}`; those first, in that order)
- `DELETE /v2/widgets/{id}`        -> `204` · `404 not_found`
- `GET    /v2/widgets/{id}/data`   -> `WidgetData` recomputed with current data · `404 not_found`

Examples:

    # pin the `pinnable` of an answer ("gasto en comida este mes")
    POST /v2/widgets
    {"title": "Comida este mes",
     "query": {"intent": "spend_total",
               "slots": {"metric": "spend", "category": "Comida", "merchant": null,
                         "period": {"kind": "month", "ref": "2026-11"}}}}
    -> 201 {"id": "wg-1a2b3c4d", "title": "Comida este mes", "query": {...}, "created_at": "..."}

    # the card pinned on the current period follows it: after uploading December,
    GET /v2/widgets/wg-1a2b3c4d/data
    -> {"widget_id": "wg-1a2b3c4d", "computed_at": "...", "blocks": [...December...], "explain": {...}}
    # (a widget pinned on an explicit past period, e.g. 2026-Q3, never moves)

    # reorder the board
    PATCH /v2/widgets/order   {"ids": ["wg-b", "wg-a"]}   -> {"items": [...wg-b, wg-a...]}
"""
from __future__ import annotations

from fastapi import APIRouter, Response
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from bond.api.errors import error_body
from bond.api.v2 import NOT_IMPLEMENTED
from bond.api.v2.schemas import Widget, WidgetCreate, WidgetData, WidgetList
from bond.product import widgets

router = APIRouter(prefix="/v2", tags=["v2"], responses=NOT_IMPLEMENTED)


class WidgetOrder(BaseModel):
    ids: list[str] = Field(max_length=100)


def _not_found() -> JSONResponse:
    return JSONResponse(status_code=404, content=error_body("not_found", "El widget no existe."))


@router.get("/widgets", response_model=WidgetList)
def list_widgets():
    return {"items": widgets.list_widgets()}


@router.post("/widgets", response_model=Widget, status_code=201)
def create_widget(body: WidgetCreate):
    return widgets.create(body)


@router.patch("/widgets/order", response_model=WidgetList)
def order_widgets(body: WidgetOrder):
    try:
        return {"items": widgets.reorder(body.ids)}
    except widgets.WidgetNotFound:
        return _not_found()


@router.delete("/widgets/{widget_id}", status_code=204)
def delete_widget(widget_id: str):
    try:
        widgets.delete(widget_id)
    except widgets.WidgetNotFound:
        return _not_found()
    return Response(status_code=204)


@router.get("/widgets/{widget_id}/data", response_model=WidgetData)
def widget_data(widget_id: str):
    try:
        return widgets.data(widget_id)
    except widgets.WidgetNotFound:
        return _not_found()
