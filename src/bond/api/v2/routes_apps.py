"""Apps (docs/contratos-v2.md §3.9).

- `GET  /v2/apps`                      -> `AppList`
- `GET  /v2/apps/templates`            -> `AppTemplateList`
- `POST /v2/apps/from-template`        -> `201 AppCard` (body `FromTemplateRequest`)
- `GET  /v2/apps/compare/{family}`     -> `Compare`
- `GET  /v2/apps/{app_id}/versions`    -> `AppVersionList`
- `GET  /v2/apps/{app_id}/diff?from=&to=` -> `SpecDiffText`

Editing still goes through v1 `POST /apps/{spec_id}/edit`.
"""
from __future__ import annotations

from fastapi import APIRouter, Query

from bond.api.v2 import NOT_IMPLEMENTED, not_implemented
from bond.api.v2.schemas import (
    AppFamily,
    AppList,
    AppTemplateList,
    AppVersionList,
    AppCard,
    Compare,
    FromTemplateRequest,
    SpecDiffText,
)

router = APIRouter(prefix="/v2/apps", tags=["v2"], responses=NOT_IMPLEMENTED)


@router.get("", response_model=AppList)
def list_apps():
    return not_implemented()


@router.get("/templates", response_model=AppTemplateList)
def list_templates():
    return not_implemented()


@router.post("/from-template", response_model=AppCard, status_code=201)
def app_from_template(body: FromTemplateRequest):
    return not_implemented()


@router.get("/compare/{family}", response_model=Compare)
def compare_app(family: AppFamily):
    return not_implemented()


@router.get("/{app_id}/versions", response_model=AppVersionList)
def app_versions(app_id: str):
    return not_implemented()


@router.get("/{app_id}/diff", response_model=SpecDiffText)
def app_diff(
    app_id: str,
    from_: int | None = Query(None, alias="from", ge=1),
    to: int | None = Query(None, ge=1),
):
    return not_implemented()
