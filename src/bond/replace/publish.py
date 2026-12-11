"""Publish a mini-app (spec + seed) and return the URL where it runs.

Two modes, chosen per call:

**Remote** (``BOND_HOST_URL`` is set)
    ``POST {BOND_HOST_URL}/apps`` with header ``X-Bond-Token: {BOND_HOST_TOKEN}``
    (omitted if the token is empty) and body::

        {"spec": <MiniAppSpec as JSON>, "seed": {table: [rows...]}}

    bond-host answers ``{"url": "https://...", "app_id": "...", "version": 1}``;
    ``url`` is required, ``app_id`` and ``version`` default to the spec's. Any
    failure (network, timeout, non-2xx, bad JSON, missing or non-http ``url``)
    falls back to local mode, and the reason (exception type or HTTP status, no
    body) goes into the event's ``data["remote_error"]``.

**Local** (no ``BOND_HOST_URL``, or the host failed)
    The spec is materialized in Bond's own database (``storage.init_db()``
    engine, tables ``app_{spec.id}_{table}``). The seed is loaded only the first
    time: if any seeded table already has rows, nothing is inserted, so
    republishing a new version keeps the user's data. The URL is
    ``http://localhost:8000/a/{spec.id}``; bond-core's API serves that runtime
    with the same routes as bond-host.

Both modes save the spec and its URL with ``storage.save_spec`` and, when a
``run_id`` is given, build an ``AgentEvent(agent="builder", type="tool_result")``
describing the result (``data``: ``action``, ``app_id``, ``version``, ``url``,
``mode`` and, after a fallback, ``remote_error``). If local mode also fails,
``PublishError`` is raised.

``publish`` is synchronous (agent tools run in a worker thread and must not
touch the event bus): the event comes back in ``PublishResult.event``. From
async code, ``publish_and_announce`` runs it in a thread and publishes the event
on the bus.

``edit_remote(app_id, instruction)`` sends a natural-language edit to
``POST {BOND_HOST_URL}/apps/{app_id}/edit`` with ``{"instruction": ...}``; the
host answers ``{"spec": <new MiniAppSpec>, "url": "..."}``. It has no local
fallback (the local NL editor lives elsewhere) and raises ``PublishError`` if
the host is not configured or fails.

Privacy: only the spec and its seed (example data) leave the machine; never
transactions. Nothing here logs.
"""

from __future__ import annotations

import asyncio
import re
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any, Literal

import httpx
from sqlalchemy import func, select

from bond.core import storage
from bond.core.config import get_settings
from bond.core.events import EventBus
from bond.core.models import AgentEvent, MiniAppSpec
from bond.replace.engine import load_seed, materialize

__all__ = [
    "LOCAL_BASE_URL",
    "PublishError",
    "PublishResult",
    "edit_remote",
    "local_url",
    "publish",
    "publish_and_announce",
]

LOCAL_BASE_URL = "http://localhost:8000"
TIMEOUT_SECONDS = 15.0
_APP_ID = re.compile(r"^[a-z][a-z0-9_]{0,99}$")


class PublishError(RuntimeError):
    """Publishing or editing could not be done. The message is in Spanish."""


@dataclass(frozen=True)
class PublishResult:
    url: str
    app_id: str
    version: int
    mode: Literal["remote", "local"]
    event: AgentEvent | None = field(default=None, compare=False)


def local_url(spec_id: str) -> str:
    """URL of the local runtime of ``spec_id``."""
    return f"{LOCAL_BASE_URL}/a/{spec_id}"


def _new_client(timeout: float) -> httpx.Client:
    """HTTP client factory. Tests replace it to use ``httpx.MockTransport``."""
    return httpx.Client(timeout=timeout)


# --- publish -----------------------------------------------------------------


def publish(spec: MiniAppSpec, seed: dict[str, list[dict]] | None = None, *, run_id: str | None) -> PublishResult:
    """Publish ``spec`` with ``seed`` (default ``spec.seed``); see the module docstring."""
    seed = spec.seed if seed is None else seed
    settings = get_settings()
    remote_error: str | None = None

    if settings.bond_host_url:
        try:
            url, app_id, version = _post_app(settings.bond_host_url, settings.bond_host_token, spec, seed)
            storage.save_spec(spec, run_id=run_id, url=url)
            return _result(url, app_id, version, "remote", run_id, None)
        except PublishError as exc:
            remote_error = str(exc)

    url = _publish_local(spec, seed)
    storage.save_spec(spec, run_id=run_id, url=url)
    return _result(url, spec.id, spec.version, "local", run_id, remote_error)


async def publish_and_announce(
    spec: MiniAppSpec,
    seed: dict[str, list[dict]] | None = None,
    *,
    run_id: str,
    bus: EventBus,
) -> PublishResult:
    """``publish`` in a worker thread, then publish its event on ``bus``."""
    result = await asyncio.to_thread(publish, spec, seed, run_id=run_id)
    if result.event is not None:
        await bus.publish(result.event)
    return result


def _post_app(host: str, token: str, spec: MiniAppSpec, seed: dict) -> tuple[str, str, int]:
    body = {"spec": spec.model_dump(mode="json"), "seed": _jsonable_seed(seed)}
    data = _request("POST", f"{host.rstrip('/')}/apps", token, body)
    url = data.get("url")
    if not isinstance(url, str) or not url.startswith(("http://", "https://")):
        raise PublishError("bond-host no devolvió una URL válida")
    app_id = data.get("app_id") or spec.id
    version = data.get("version") or spec.version
    if not isinstance(app_id, str) or not isinstance(version, int):
        raise PublishError("bond-host devolvió app_id o version inválidos")
    return url, app_id, version


def _publish_local(spec: MiniAppSpec, seed: dict[str, list[dict]]) -> str:
    try:
        appdb = materialize(spec, storage.init_db())
        if seed and not _has_rows(appdb, seed):
            load_seed(appdb, seed)
    except Exception as exc:
        raise PublishError(f"No se pudo crear la mini-app local ({type(exc).__name__}).") from exc
    return local_url(spec.id)


def _has_rows(appdb, seed: dict) -> bool:
    with appdb.engine.connect() as conn:
        for name in seed:
            table = appdb.tables.get(name)
            if table is not None and conn.execute(select(func.count()).select_from(table)).scalar():
                return True
    return False


# --- edit --------------------------------------------------------------------


def edit_remote(app_id: str, instruction: str, *, run_id: str | None = None) -> PublishResult:
    """Ask bond-host to edit ``app_id`` in natural language; save and return the new version."""
    settings = get_settings()
    if not settings.bond_host_url:
        raise PublishError("La edición en línea necesita BOND_HOST_URL configurado.")
    if not _APP_ID.fullmatch(app_id):
        raise PublishError("Identificador de mini-app inválido.")
    if not instruction or not instruction.strip():
        raise PublishError("La instrucción de edición está vacía.")

    data = _request(
        "POST",
        f"{settings.bond_host_url.rstrip('/')}/apps/{app_id}/edit",
        settings.bond_host_token,
        {"instruction": instruction.strip()},
    )
    try:
        spec = MiniAppSpec.model_validate(data.get("spec"))
    except Exception as exc:
        raise PublishError("bond-host devolvió una mini-app inválida.") from exc
    url = data.get("url") or storage.load_spec_url(app_id)
    if not isinstance(url, str) or not url.startswith(("http://", "https://")):
        raise PublishError("bond-host no devolvió una URL válida")
    storage.save_spec(spec, run_id=run_id, url=url)
    return _result(url, spec.id, spec.version, "remote", run_id, None, action="edit")


# --- helpers -----------------------------------------------------------------


def _request(method: str, url: str, token: str, body: dict) -> dict:
    headers = {"X-Bond-Token": token} if token else {}
    try:
        with _new_client(TIMEOUT_SECONDS) as client:
            response = client.request(method, url, json=body, headers=headers)
    except httpx.HTTPError as exc:
        raise PublishError(type(exc).__name__) from exc
    if response.status_code // 100 != 2:
        raise PublishError(f"HTTP {response.status_code}")
    try:
        data = response.json()
    except ValueError as exc:
        raise PublishError("respuesta sin JSON") from exc
    if not isinstance(data, dict):
        raise PublishError("respuesta sin JSON")
    return data


def _jsonable_seed(seed: dict) -> dict:
    """Seed values as JSON (Decimals and dates to strings)."""
    def value(v: Any) -> Any:
        if v is None or isinstance(v, bool | int | float | str):
            return v
        return v.isoformat() if hasattr(v, "isoformat") else str(v)

    return {table: [{k: value(v) for k, v in row.items()} for row in rows] for table, rows in seed.items()}


def _result(
    url: str,
    app_id: str,
    version: int,
    mode: Literal["remote", "local"],
    run_id: str | None,
    remote_error: str | None,
    *,
    action: str = "publish",
) -> PublishResult:
    event = None
    if run_id is not None:
        data: dict[str, Any] = {"action": action, "app_id": app_id, "version": version, "url": url, "mode": mode}
        if remote_error:
            data["remote_error"] = remote_error
        verb = "editada" if action == "edit" else "publicada"
        where = "en bond-host" if mode == "remote" else "en este equipo"
        event = AgentEvent(
            run_id=run_id,
            ts=datetime.now(UTC),
            agent="builder",
            type="tool_result",
            message=f"Mini-app {verb} {where}: {url}",
            data=data,
        )
    return PublishResult(url=url, app_id=app_id, version=version, mode=mode, event=event)
