"""`GET /v2/mcp/status` -> `McpStatus` (docs/contratos-v2.md §3.11)."""
from __future__ import annotations

from fastapi import APIRouter

from bond.api.v2 import NOT_IMPLEMENTED, not_implemented
from bond.api.v2.schemas import McpStatus

router = APIRouter(prefix="/v2", tags=["v2"], responses=NOT_IMPLEMENTED)


@router.get("/mcp/status", response_model=McpStatus)
def mcp_status():
    return not_implemented()
