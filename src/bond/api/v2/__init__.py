"""API v2 (docs/contratos-v2.md): one router module per area, all under `/v2`.

`ROUTER_MODULES` is what `bond.api.app.create_app` registers. Until an area is
implemented its endpoints answer `501 {"error": {"code": "not_implemented"}}`
through `not_implemented()`.
"""
from __future__ import annotations

from fastapi.responses import JSONResponse

from bond.api.errors import error_body

ROUTER_MODULES = (
    "routes_overview",
    "routes_leaks",
    "routes_money",
    "routes_categories",
    "routes_ask",
    "routes_widgets",
    "routes_proposals",
    "routes_agents",
    "routes_apps",
    "routes_privacy",
    "routes_mcp",
    "routes_demo",
)

NOT_IMPLEMENTED = {501: {"description": "Todavía no implementado", "content": {"application/json": {}}}}


def not_implemented() -> JSONResponse:
    """501 in the v1 error format; implementers replace the call with the real logic."""
    return JSONResponse(
        status_code=501,
        content=error_body("not_implemented", "Esta función todavía no está disponible."),
    )
