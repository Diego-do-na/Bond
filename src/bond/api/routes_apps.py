"""Mini-app routes of the Bond API: propose, publish and edit; local runtime at /a/{id}.

Endpoints
    ``POST /apps/propose`` ``{run_id, leak_id, business_context?}``
        Runs the ``Builder`` agent in propose mode on that leak of the run
        (events go to the run's bus). ``200 {spec_id, spec, family, reason_es}``.
        A leak that is not replaceable is ``422 not_replaceable`` with the
        evaluator's reason; an unknown run or leak is ``404``.
    ``POST /apps/{spec_id}/publish`` ``{run_id?}``
        ``replace.publish.publish`` (or ``publish_and_announce`` on the run's bus
        when ``run_id`` is given). ``200 {url, app_id, version, mode}``.
    ``POST /apps/{spec_id}/edit`` ``{instruction}``
        ``200 {spec, url, version, reason_es}``. An instruction that is not
        understood is ``422 not_understood``.

Local mode vs host
    * **Host** (``BOND_HOST_URL`` set and the app's saved URL is not local):
      ``/edit`` calls ``replace.publish.edit_remote``; bond-host proposes the
      diff, migrates its own database and answers the new spec, which is saved
      here with ``storage.save_spec``.
    * **Local** (no host, the host failed at publish time, or the app was never
      published): ``nl_edit.propose_diff`` -> ``apply_diff`` and, if the app was
      published locally, ``migrate.apply_migration`` on Bond's own database.
      The new version is saved with ``storage.save_spec`` (same URL).

Local runtime (``http://localhost:8000/a/{id}``, the URL ``publish`` returns in
local mode)
    ``/a/{id}/...`` is served by bond-host's own app (``host.app.create_app``,
    imported, not copied) pointed at Bond's database (``BOND_DB_URL``). The
    path is rewritten to the host's ``/apps/{id}/...``, so the local API is the
    host API with ``/a/{id}`` as its base: ``GET /a/{id}/spec``, ``/nav``,
    ``/views/{view}``, ``GET|POST /a/{id}/{table}``,
    ``GET|PUT|DELETE /a/{id}/{table}/{row_id}``. ``POST /a/{id}/edit`` is the
    local edit above (so ``storage`` stays the source of truth).

    Before each request the app's latest spec in ``storage`` is registered in
    the host's ``host_apps`` table if it is newer, so apps published by the
    builder agent appear without extra steps.

    ``GET /a/{id}`` (exact) returns ``host/web/dist/index.html`` when the
    runtime is built, else a short Spanish page that says how to build it;
    ``GET /assets/{file}`` serves ``host/web/dist/assets``. The runtime must
    keep its own navigation in the hash (``/a/{id}#/...``): deeper paths under
    ``/a/{id}/`` are API calls.

    Needs a shared database: with ``BOND_DB_URL`` pointing to SQLite in memory
    the host app would open a different, empty database.
"""

from __future__ import annotations

import asyncio
import logging
from pathlib import Path
from typing import Annotated, Any

from fastapi import APIRouter, Body, Request
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse
from starlette.responses import Response

from bond.agents.base import AgentError
from bond.agents.builder import Builder
from bond.core import storage
from bond.core.config import get_settings
from bond.core.events import get_bus
from bond.core.models import MiniAppSpec
from bond.replace import publish as publisher
from bond.replace.engine import materialize
from bond.replace.migrate import apply_migration
from bond.replace.nl_edit import apply_diff, propose_diff
from bond.replace.validator import SpecValidationError

logger = logging.getLogger(__name__)
router = APIRouter()

WEB_DIST = Path(__file__).resolve().parents[3] / "host" / "web" / "dist"
_local_hosts: dict[str, Any] = {}


def _error(status: int, code: str, message: str) -> JSONResponse:
    return JSONResponse(status_code=status, content={"error": {"code": code, "message": message}})


def _spec_or_404(spec_id: str) -> MiniAppSpec | JSONResponse:
    spec = storage.load_spec(spec_id)
    if spec is None:
        return _error(404, "not_found", "La mini-app no existe.")
    return spec


def _is_local(url: str | None) -> bool:
    return bool(url) and url.startswith(publisher.LOCAL_BASE_URL)


# --- propose / publish / edit ------------------------------------------------------------


@router.post("/apps/propose")
async def propose(body: Annotated[dict, Body()]) -> Any:
    run_id, leak_id = body.get("run_id"), body.get("leak_id")
    if not isinstance(run_id, str) or not isinstance(leak_id, str):
        return _error(422, "validation_error", "run_id y leak_id son obligatorios.")
    leak = next((item for item in storage.load_leaks(run_id) if item.id == leak_id), None)
    if leak is None:
        return _error(404, "not_found", "No encontramos esa fuga en la corrida.")
    try:
        output = await Builder(get_bus(), run_id).run(
            {"leak": leak, "business_context": body.get("business_context")})
    except AgentError:
        return _error(502, "builder_failed", "No pudimos diseñar la mini-app. Inténtalo de nuevo.")
    if not output.get("replaceable") or not output.get("spec_id"):
        return _error(422, "not_replaceable", output.get("reason_es") or "No conviene reemplazar este servicio.")
    spec = storage.load_spec(output["spec_id"])
    return {"spec_id": spec.id, "spec": spec.model_dump(mode="json"),
            "family": output.get("family"), "reason_es": output.get("reason_es")}


@router.post("/apps/{spec_id}/publish")
async def publish(spec_id: str, body: Annotated[dict | None, Body()] = None) -> Any:
    spec = _spec_or_404(spec_id)
    if isinstance(spec, JSONResponse):
        return spec
    run_id = (body or {}).get("run_id")
    try:
        if isinstance(run_id, str) and run_id:
            result = await publisher.publish_and_announce(spec, run_id=run_id, bus=get_bus())
        else:
            result = await asyncio.to_thread(publisher.publish, spec, run_id=None)
    except publisher.PublishError:
        return _error(502, "publish_failed", "No pudimos publicar la mini-app.")
    return {"url": result.url, "app_id": result.app_id, "version": result.version, "mode": result.mode}


@router.post("/apps/{spec_id}/edit")
async def edit(spec_id: str, body: Annotated[dict, Body()]) -> Any:
    return await asyncio.to_thread(_edit, spec_id, body)


def _edit(spec_id: str, body: dict) -> Any:
    instruction = body.get("instruction") if isinstance(body, dict) else None
    if not isinstance(instruction, str) or not instruction.strip():
        return _error(422, "validation_error", "La instrucción es obligatoria.")
    spec = _spec_or_404(spec_id)
    if isinstance(spec, JSONResponse):
        return spec
    url = storage.load_spec_url(spec_id)

    if url and not _is_local(url) and get_settings().bond_host_url:
        try:
            result = publisher.edit_remote(spec_id, instruction)
        except publisher.PublishError:
            return _error(502, "edit_failed", "bond-host no pudo aplicar el cambio. Inténtalo de nuevo.")
        new = storage.load_spec(spec_id, result.version)
        return {"spec": new.model_dump(mode="json"), "url": result.url, "version": result.version,
                "reason_es": ""}

    diff = propose_diff(spec, instruction)
    if not (diff.add_fields or diff.remove_fields or diff.rename or diff.add_tables or diff.change_views):
        return _error(422, "not_understood", diff.reason_es or "No entendimos el cambio.")
    try:
        new = apply_diff(spec, diff)
        if _is_local(url):
            apply_migration(materialize(spec, storage.init_db()), spec, new)
    except SpecValidationError as exc:
        return _error(422, "invalid_spec", str(exc))
    storage.save_spec(new, url=url)
    return {"spec": new.model_dump(mode="json"), "url": url, "version": new.version, "reason_es": diff.reason_es}


# --- local runtime -------------------------------------------------------------------------


@router.get("/a/{app_id}", include_in_schema=False)
def runtime_page(app_id: str) -> Response:
    index = WEB_DIST / "index.html"
    if index.is_file():
        return FileResponse(index)
    return HTMLResponse(
        "<!doctype html><meta charset='utf-8'><title>Bond</title>"
        "<p>El runtime de mini-apps no está compilado. Corre "
        "<code>npm --prefix host/web run build</code> y recarga.</p>"
    )


@router.get("/assets/{name:path}", include_in_schema=False)
def runtime_asset(name: str) -> Response:
    base = (WEB_DIST / "assets").resolve()
    path = (base / name).resolve()
    if not path.is_file() or base not in path.parents:
        return _error(404, "not_found", "El recurso solicitado no existe.")
    return FileResponse(path)


@router.post("/a/{app_id}/edit", include_in_schema=False)
async def runtime_edit(app_id: str, body: Annotated[dict, Body()]) -> Any:
    return await edit(app_id, body)


@router.api_route("/a/{app_id}/{rest:path}", methods=["GET", "POST", "PUT", "DELETE"], include_in_schema=False)
async def runtime_api(app_id: str, rest: str, request: Request) -> Response:
    try:
        host_app = await asyncio.to_thread(_local_host, app_id)
    except ImportError:
        return _error(503, "runtime_unavailable", "El runtime local no está disponible.")
    return _Forward(host_app, f"/apps/{app_id}/{rest}")


class _Forward(Response):
    """Hand the untouched request to bond-host's ASGI app under another path."""

    def __init__(self, app: Any, path: str) -> None:
        super().__init__()
        self._app, self._path = app, path

    async def __call__(self, scope, receive, send) -> None:
        scope = dict(scope, path=self._path, raw_path=self._path.encode(), root_path="")
        await self._app(scope, receive, send)


def _local_host(app_id: str) -> Any:
    """bond-host's app on Bond's database, with ``app_id``'s latest spec registered."""
    from host.app import create_app  # repo-root package; imported lazily

    url = get_settings().bond_db_url
    host_app = _local_hosts.get(url)
    if host_app is None:
        storage.init_db()
        host_app = create_app(database_url=url, token="", public_url=publisher.LOCAL_BASE_URL,
                              web_dist=Path("__no_runtime_here__"))
        _local_hosts[url] = host_app
    spec = storage.load_spec(app_id)
    if spec is not None:
        registry = host_app.state.db
        latest = registry.latest_version(app_id)
        if latest is None or latest < spec.version:
            registry.save(spec)
    return host_app
