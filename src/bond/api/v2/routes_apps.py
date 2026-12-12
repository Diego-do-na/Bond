"""Apps (docs/contratos-v2.md §3.9).

- `GET  /v2/apps`                        -> `AppList`
- `GET  /v2/apps/templates`              -> `AppTemplateList`
- `POST /v2/apps/from-template`          -> `201 AppCard` (body `FromTemplateRequest`)
- `GET  /v2/apps/compare/{family}`       -> `Compare`
- `GET  /v2/apps/{app_id}/versions`      -> `AppVersionList`
- `GET  /v2/apps/{app_id}/diff?from=&to=` -> `SpecDiffText`

Editing still goes through v1 `POST /apps/{spec_id}/edit`.
"""
from __future__ import annotations

from fastapi import APIRouter, Query
from fastapi.responses import JSONResponse

from bond.api.errors import error_body
from bond.api.v2 import NOT_IMPLEMENTED
from bond.api.v2.schemas import (
    AppCard,
    AppFamily,
    AppList,
    AppTemplate,
    AppTemplateList,
    AppVersion,
    AppVersionList,
    Compare,
    FromTemplateRequest,
    SpecDiffText,
)
from bond.product import app_versions as versions_svc
from bond.replace import compare as app_compare
from bond.replace import publish as publisher
from bond.replace import templates as app_templates
from bond.replace.validator import assert_valid

router = APIRouter(prefix="/v2/apps", tags=["v2"], responses=NOT_IMPLEMENTED)


@router.get("", response_model=AppList)
def list_apps():
    return AppList(items=[AppCard(**item) for item in versions_svc.list_apps()])


@router.get("/templates", response_model=AppTemplateList)
def list_templates():
    return AppTemplateList(items=[AppTemplate(**item) for item in app_templates.list_templates()])


@router.post("/from-template", response_model=AppCard, status_code=201)
def app_from_template(body: FromTemplateRequest):
    spec = app_templates.build_template(body.family, name=body.name)
    assert_valid(spec)
    try:
        publisher.publish(spec, run_id=None)
    except publisher.PublishError:
        return JSONResponse(
            status_code=502,
            content=error_body("publish_failed", "No pudimos crear la mini-app desde la plantilla."),
        )
    return AppCard(**versions_svc.app_card(spec.id))


@router.get("/compare/{family}", response_model=Compare)
def compare_app(family: AppFamily):
    return Compare(**app_compare.compare(family))


@router.get("/{app_id}/versions", response_model=AppVersionList)
def app_versions(app_id: str):
    try:
        items = versions_svc.list_versions(app_id)
    except LookupError:
        return JSONResponse(status_code=404, content=error_body("not_found", "La mini-app no existe."))
    return AppVersionList(items=[AppVersion(**item) for item in items])


@router.get("/{app_id}/diff", response_model=SpecDiffText)
def app_diff(
    app_id: str,
    from_: int | None = Query(None, alias="from", ge=1),
    to: int | None = Query(None, ge=1),
):
    try:
        diff = versions_svc.app_diff(app_id, from_version=from_, to_version=to)
    except LookupError:
        return JSONResponse(
            status_code=404,
            content=error_body("not_found", "No encontramos esa mini-app o la versión solicitada."),
        )
    return SpecDiffText.model_validate(diff)
