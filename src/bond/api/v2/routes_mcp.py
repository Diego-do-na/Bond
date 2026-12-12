"""`GET /v2/mcp/status` -> `McpStatus` (docs/contratos-v2.md §3.11)."""
from __future__ import annotations

import importlib.util
import json
import sys
from datetime import datetime, timedelta

from fastapi import APIRouter

from bond.api.v2 import NOT_IMPLEMENTED
from bond.api.v2.schemas import McpStatus
from bond.mcp import server
from bond.privacy import outbound

router = APIRouter(prefix="/v2", tags=["v2"], responses=NOT_IMPLEMENTED)

RECENT = timedelta(minutes=10)
LOOKBACK = 1000


def config_snippet() -> str:
    """JSON listo para `claude_desktop_config.json`."""
    return json.dumps(
        {"mcpServers": {server.SERVER_NAME: {"command": sys.executable, "args": ["-m", "bond.mcp"]}}},
        indent=2,
    )


def _mcp_entries() -> list[dict]:
    return [e for e in outbound.entries(LOOKBACK) if e["destination"] == server.DESTINATION]


@router.get("/mcp/status", response_model=McpStatus)
def mcp_status():
    calls = _mcp_entries()
    last = calls[0]["ts"] if calls else None
    if isinstance(last, datetime):
        now = datetime.now(last.tzinfo) if last.tzinfo else datetime.now()
        running = now - last <= RECENT
    else:
        last, running = None, False
    return McpStatus(
        available=importlib.util.find_spec("mcp") is not None,
        running=running,
        command=server.COMMAND,
        tools=list(server.TOOL_NAMES),
        clients_seen=1 if calls else 0,  # stdio: un cliente por proceso, no hay más detalle
        last_call_at=last,
        config_snippet=config_snippet(),
    )
