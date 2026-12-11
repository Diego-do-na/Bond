"""Proposed actions of a run and their confirmation.

``GET /runs/{run_id}/actions`` -> list of ``Action`` plus ``confirm_token``::

    [
      {"id": "act-1", "leak_id": "leak-canva", "kind": "cancel_email", "status": "proposed",
       "rationale": "...", "payload": {"to": "...", "subject": "...", "body_text": "..."},
       "executed_at": null, "result": null,
       "confirm_token": "3f1c...e9"}
    ]

The token is ``executor.make_token(action_id)``: the UI sends it back only when
the user presses "Confirmar", so nothing is executed without that click.

``POST /actions/{action_id}/confirm`` ``{"token": "3f1c...e9"}`` -> the updated
``Action`` (``executor.confirm_and_execute``)::

    {"id": "act-1", "kind": "cancel_email", "status": "sent",
     "result": {"ok": true, "provider": "dry", "message_id": "<...>", "to_domain": "canva.com", ...}, ...}

For ``replace_with_miniapp`` the action stays ``confirmed`` and the answer adds
where to go next (publishing is a separate call, ``routes_apps``)::

    {"id": "act-3", "kind": "replace_with_miniapp", "status": "confirmed", ...,
     "next": "/apps/cotizaciones_3f9a1c/publish"}

``next`` is ``null`` when the action has no spec yet (``payload.app_spec_id``).

Errors (``{"error": {"code", "message"}}``):

* ``403 invalid_token``: missing or wrong token. Nothing runs.
* ``404 not_found``: unknown run or action.
* ``409 not_confirmable``: already sent, failed or skipped (never re-sent), or
  being executed right now.
* ``503 misconfigured``: a real email provider without ``BOND_SECRET``.

A failed send is not an HTTP error: the action comes back with
``status: "failed"`` and ``result.error``.
"""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Body
from fastapi.responses import JSONResponse

from bond.actions import executor
from bond.api.errors import error_body
from bond.core import storage
from bond.core.events import get_bus
from bond.core.models import Action, ActionKind

router = APIRouter()


def _error(status: int, code: str, message: str) -> JSONResponse:
    return JSONResponse(status_code=status, content=error_body(code, message))


@router.get("/runs/{run_id}/actions")
def list_actions(run_id: str) -> Any:
    if storage.load_run(run_id) is None:
        return _error(404, "not_found", "La corrida no existe.")
    try:
        return [
            {**action.model_dump(mode="json"), "confirm_token": executor.make_token(action.id)}
            for action in storage.load_actions(run_id)
        ]
    except RuntimeError:
        return _error(503, "misconfigured", "Falta configurar BOND_SECRET para confirmar acciones.")


@router.post("/actions/{action_id}/confirm")
async def confirm_action(action_id: str, body: Annotated[dict | None, Body()] = None) -> Any:
    token = (body or {}).get("token")
    try:
        if not executor.verify_token(action_id, token):
            return _error(403, "invalid_token", "El token de confirmación no es válido.")
        action = await executor.confirm_and_execute(action_id, token, bus=get_bus(), store=storage)
    except RuntimeError:
        return _error(503, "misconfigured", "Falta configurar BOND_SECRET para confirmar acciones.")
    except KeyError:
        return _error(404, "not_found", "La acción no existe.")
    except ValueError as exc:
        return _error(409, "not_confirmable", str(exc))
    return _with_next(action)


def _with_next(action: Action) -> dict:
    out = action.model_dump(mode="json")
    if action.kind == ActionKind.replace_with_miniapp:
        spec_id = action.payload.get("app_spec_id") or action.payload.get("spec_id")
        out["next"] = f"/apps/{spec_id}/publish" if spec_id else None
    return out
