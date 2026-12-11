"""Pinned widgets (docs/contratos-v2.md §3.6).

- `GET    /v2/widgets`             -> `WidgetList`
- `POST   /v2/widgets`             -> `201 Widget` (body `WidgetCreate`)
- `DELETE /v2/widgets/{id}`        -> `204`
- `GET    /v2/widgets/{id}/data`   -> `WidgetData` (recomputed with current data)
"""
from __future__ import annotations

from fastapi import APIRouter

from bond.api.v2 import NOT_IMPLEMENTED, not_implemented
from bond.api.v2.schemas import Widget, WidgetCreate, WidgetData, WidgetList

router = APIRouter(prefix="/v2", tags=["v2"], responses=NOT_IMPLEMENTED)


@router.get("/widgets", response_model=WidgetList)
def list_widgets():
    return not_implemented()


@router.post("/widgets", response_model=Widget, status_code=201)
def create_widget(body: WidgetCreate):
    return not_implemented()


@router.delete("/widgets/{widget_id}", status_code=204)
def delete_widget(widget_id: str):
    return not_implemented()


@router.get("/widgets/{widget_id}/data", response_model=WidgetData)
def widget_data(widget_id: str):
    return not_implemented()
