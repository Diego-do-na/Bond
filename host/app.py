"""bond-host: the cloud API that hosts published mini-apps (SPEC 5.7).

Run locally::

    uvicorn host.app:app --port 8001

``create_app(database_url=None, token=None, public_url=None, web_dist=None)``
builds the app; ``app`` is the one built from the environment
(``DATABASE_URL``, ``BOND_HOST_TOKEN``, ``PUBLIC_URL``). Endpoints, variables
and the JSON shapes are documented in ``docs/host.md``.

Only ``POST /apps`` needs the service token (``X-Bond-Token``); the rest is what
the mini-app runtime calls from the user's phone. Without a configured token,
publishing is always refused.

Errors are ``{"error": {"code", "message"}}`` (plus ``fields`` for row
validation errors). Messages never echo submitted values.
"""

from __future__ import annotations

import hmac
import logging
import os
import re
from pathlib import Path
from typing import Annotated, Any

from fastapi import Body, FastAPI, Header, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import ValidationError as PydanticValidationError
from sqlalchemy import func, select
from starlette.exceptions import HTTPException as StarletteHTTPException

from bond.core.models import MiniAppSpec
from bond.replace import crud, views
from bond.replace.engine import load_seed
from bond.replace.migrate import apply_migration
from bond.replace.nl_edit import apply_diff, propose_diff  # also enables Field.hidden
from bond.replace.validator import SpecValidationError, assert_valid
from host.db import HostDB

logger = logging.getLogger(__name__)

DEFAULT_DATABASE_URL = "sqlite:///./bond_host.db"
DEFAULT_PUBLIC_URL = "http://localhost:8001"
DEFAULT_WEB_DIST = Path(__file__).parent / "web" / "dist"
_APP_ID = re.compile(r"^[a-z][a-z0-9_]{0,59}$")
_RESERVED_SEGMENTS = {"spec", "views", "nav", "edit"}


class ApiError(Exception):
    def __init__(self, status: int, code: str, message: str, **extra: Any) -> None:
        super().__init__(message)
        self.status, self.code, self.message, self.extra = status, code, message, extra


def _error(status: int, code: str, message: str, **extra: Any) -> JSONResponse:
    return JSONResponse(status_code=status, content={"error": {"code": code, "message": message, **extra}})


def create_app(
    database_url: str | None = None,
    token: str | None = None,
    public_url: str | None = None,
    web_dist: str | Path | None = None,
) -> FastAPI:
    """Build bond-host; arguments default to the environment (see module docstring)."""
    db = HostDB(database_url or os.environ.get("DATABASE_URL") or DEFAULT_DATABASE_URL)
    service_token = token if token is not None else os.environ.get("BOND_HOST_TOKEN", "")
    base_url = (public_url or os.environ.get("PUBLIC_URL") or DEFAULT_PUBLIC_URL).rstrip("/")
    dist = Path(web_dist) if web_dist is not None else DEFAULT_WEB_DIST

    app = FastAPI(title="bond-host")
    app.state.db = db
    app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["GET"], allow_headers=["*"])

    # --- errors -------------------------------------------------------------------

    @app.exception_handler(ApiError)
    async def _api_error(request: Request, exc: ApiError) -> JSONResponse:
        return _error(exc.status, exc.code, exc.message, **exc.extra)

    @app.exception_handler(StarletteHTTPException)
    async def _http_error(request: Request, exc: StarletteHTTPException) -> JSONResponse:
        known = {404: ("not_found", "El recurso solicitado no existe."),
                 405: ("method_not_allowed", "Este método no está permitido.")}
        code, message = known.get(exc.status_code, ("http_error", "No fue posible completar la solicitud."))
        return _error(exc.status_code, code, message)

    @app.exception_handler(RequestValidationError)
    async def _request_error(request: Request, exc: RequestValidationError) -> JSONResponse:
        return _error(422, "validation_error", "Los datos enviados no son válidos.")

    @app.exception_handler(Exception)
    async def _internal_error(request: Request, exc: Exception) -> JSONResponse:
        logger.error("Unhandled bond-host exception: %s", type(exc).__name__)
        return _error(500, "internal_server_error", "Ocurrió un error interno. Inténtalo de nuevo.")

    # --- helpers ------------------------------------------------------------------

    def live_spec(app_id: str) -> MiniAppSpec:
        spec = db.latest(app_id) if _APP_ID.fullmatch(app_id) else None
        if spec is None:
            raise ApiError(404, "not_found", "La mini-app no existe.")
        return spec

    def app_url(app_id: str) -> str:
        return f"{base_url}/a/{app_id}"

    def row_call(fn, *args):
        try:
            return fn(*args)
        except crud.ValidationError as exc:
            raise ApiError(422, "validation_error", str(exc), fields=exc.errors) from None
        except crud.NotFoundError as exc:
            raise ApiError(404, "not_found", str(exc)) from None

    # --- service ------------------------------------------------------------------

    @app.get("/health")
    def health() -> dict:
        return {"status": "ok"}

    @app.post("/apps", status_code=201)
    def publish(body: Annotated[dict, Body()], x_bond_token: Annotated[str | None, Header()] = None) -> dict:
        if not service_token or not x_bond_token or not hmac.compare_digest(x_bond_token, service_token):
            raise ApiError(401, "unauthorized", "Se requiere un token de servicio válido.")
        try:
            spec = MiniAppSpec.model_validate(body.get("spec"))
        except PydanticValidationError:
            raise ApiError(422, "invalid_spec", "La especificación de la mini-app no es válida.") from None
        if not _APP_ID.fullmatch(spec.id):
            raise ApiError(422, "invalid_spec", "El id de la mini-app debe ser snake_case (máx. 60).")
        seed = body.get("seed")
        if seed is None:
            seed = spec.seed
        if not isinstance(seed, dict):
            raise ApiError(422, "invalid_seed", "seed debe ser un objeto {tabla: [filas]}.")

        latest = db.latest_version(spec.id)
        if latest is not None and spec.version <= latest:
            spec = spec.model_copy(update={"version": latest + 1})
        try:
            assert_valid(spec)
        except SpecValidationError as exc:
            raise ApiError(422, "invalid_spec", str(exc)) from None

        appdb = db.appdb(spec)
        if seed and not _has_rows(appdb):
            try:
                load_seed(appdb, seed)
            except (ValueError, ArithmeticError):
                raise ApiError(422, "invalid_seed", "Los datos de ejemplo no coinciden con las tablas.") from None
        db.save(spec)
        return {"id": spec.id, "app_id": spec.id, "version": spec.version, "url": app_url(spec.id)}

    # --- app metadata ---------------------------------------------------------------

    @app.get("/apps/{app_id}/spec")
    def get_spec(app_id: str) -> dict:
        return live_spec(app_id).model_dump(mode="json")

    @app.get("/apps/{app_id}/nav")
    def get_nav(app_id: str) -> list[dict]:
        return views.nav(live_spec(app_id))

    @app.get("/apps/{app_id}/views/{view_name}")
    def get_view(app_id: str, view_name: str) -> dict:
        try:
            return views.resolve_view(live_spec(app_id), view_name)
        except LookupError as exc:
            raise ApiError(404, "not_found", str(exc)) from None

    @app.post("/apps/{app_id}/edit")
    def edit(app_id: str, body: Annotated[dict, Body()]) -> dict:
        instruction = body.get("instruction")
        if not isinstance(instruction, str) or not instruction.strip():
            raise ApiError(422, "validation_error", "La instrucción es obligatoria.")
        spec = live_spec(app_id)
        diff = propose_diff(spec, instruction)
        if not (diff.add_fields or diff.remove_fields or diff.rename or diff.add_tables or diff.change_views):
            raise ApiError(422, "not_understood", diff.reason_es or "No entendimos el cambio.")
        try:
            new = apply_diff(spec, diff)
            apply_migration(db.appdb(spec), spec, new)
        except SpecValidationError as exc:
            raise ApiError(422, "invalid_spec", str(exc)) from None
        db.save(new)
        db.appdb(new)
        return {"spec": new.model_dump(mode="json"), "url": app_url(app_id), "version": new.version,
                "reason_es": diff.reason_es}

    # --- rows -----------------------------------------------------------------------

    @app.get("/apps/{app_id}/{table}")
    def list_rows(app_id: str, table: str, q: str | None = None, limit: int = 100, offset: int = 0) -> dict:
        appdb = db.appdb(live_spec(app_id))
        rows = row_call(lambda: crud.list_rows(appdb, table, q=q, limit=limit, offset=offset))
        total = row_call(lambda: crud.count_rows(appdb, table, q=q))
        return {"rows": rows, "total": total, "limit": max(1, min(limit, crud.MAX_LIMIT)), "offset": max(0, offset)}

    @app.post("/apps/{app_id}/{table}", status_code=201)
    def create_row(app_id: str, table: str, body: Annotated[dict, Body()]) -> dict:
        _reject_reserved(table)
        return row_call(crud.create_row, db.appdb(live_spec(app_id)), table, body)

    @app.get("/apps/{app_id}/{table}/{row_id}")
    def get_row(app_id: str, table: str, row_id: str) -> dict:
        return row_call(crud.get_row, db.appdb(live_spec(app_id)), table, row_id)

    @app.put("/apps/{app_id}/{table}/{row_id}")
    def update_row(app_id: str, table: str, row_id: str, body: Annotated[dict, Body()]) -> dict:
        return row_call(crud.update_row, db.appdb(live_spec(app_id)), table, row_id, body)

    @app.delete("/apps/{app_id}/{table}/{row_id}", status_code=204)
    def delete_row(app_id: str, table: str, row_id: str) -> None:
        row_call(crud.delete_row, db.appdb(live_spec(app_id)), table, row_id)

    # --- runtime (host/web/dist) ------------------------------------------------------

    index = dist / "index.html"
    if index.is_file():
        assets = dist / "assets"
        if assets.is_dir():
            app.mount("/assets", StaticFiles(directory=assets), name="assets")

        @app.get("/", include_in_schema=False)
        def runtime_root() -> FileResponse:
            return FileResponse(index)

        @app.get("/a/{rest:path}", include_in_schema=False)
        def runtime_app(rest: str) -> FileResponse:
            return FileResponse(index)

        @app.get("/{name}", include_in_schema=False)
        def runtime_file(name: str) -> FileResponse:
            path = (dist / name).resolve()
            if path.parent != dist.resolve() or not path.is_file():
                raise ApiError(404, "not_found", "El recurso solicitado no existe.")
            return FileResponse(path)

    return app


def _reject_reserved(table: str) -> None:
    if table in _RESERVED_SEGMENTS:
        raise ApiError(405, "method_not_allowed", "Este método no está permitido.")


def _has_rows(appdb) -> bool:
    with appdb.engine.connect() as conn:
        return any(conn.execute(select(func.count()).select_from(t)).scalar() for t in appdb.tables.values())


app = create_app()
