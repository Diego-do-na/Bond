"""Agents (docs/contratos-v2.md §3.8).

- `GET    /v2/agents`                 -> `AgentList` (5 built-in + custom)
- `POST   /v2/agents`                 -> `201 AgentInfo` (body `CustomAgentSpec`)
- `GET    /v2/agents/activity`        -> `ActivityList` (`agent`, `run_id`, `limit`, `offset`; newest first)
- `POST   /v2/agents/draft`           -> `AgentDraft` (body `AgentDraftRequest`)
- `PATCH  /v2/agents/{id}`            -> `AgentInfo` (body `AgentPatch`)
- `DELETE /v2/agents/{id}`            -> `204` (custom agents only)
- `POST   /v2/agents/{id}/backtest`   -> `BacktestResult` (body `BacktestRequest`, optional)

Static paths (`activity`, `draft`) are declared before `{agent_id}` on purpose.
"""
from __future__ import annotations

from fastapi import APIRouter, Query
from fastapi.responses import JSONResponse

from bond.api.errors import error_body
from bond.api.v2 import NOT_IMPLEMENTED, not_implemented
from bond.api.v2.schemas import (
    ActivityList,
    AgentDraft,
    AgentDraftRequest,
    AgentInfo,
    AgentList,
    AgentPatch,
    BacktestRequest,
    BacktestResult,
    CustomAgentSpec,
)
from bond.product import agents_registry

router = APIRouter(prefix="/v2", tags=["v2"], responses=NOT_IMPLEMENTED)

# ActivityEntry.type is frozen: map the registry-only event types onto it
_ACTIVITY_TYPES = {"budget_exhausted": "budget", "paused": "finished"}


@router.get("/agents", response_model=AgentList)
def list_agents():
    return AgentList.model_validate({"items": agents_registry.list_agents()})


@router.post("/agents", response_model=AgentInfo, status_code=201)
def create_agent(body: CustomAgentSpec):
    return not_implemented()


@router.get("/agents/activity", response_model=ActivityList)
def agents_activity(
    agent: str | None = None,
    run_id: str | None = None,
    limit: int = Query(50, ge=1, le=500),
    offset: int = Query(0, ge=0),
):
    items = []
    for entry in agents_registry.activity(agent=agent, run_id=run_id, limit=limit, offset=offset):
        items.append(
            {
                "ts": entry["ts"],
                "agent": entry["agent"],
                "type": _ACTIVITY_TYPES.get(entry["type"], entry["type"]),
                "message": entry["message"],
                "run_id": entry["run_id"],
            }
        )
    return ActivityList.model_validate({"items": items})


@router.post("/agents/draft", response_model=AgentDraft)
def draft_agent(body: AgentDraftRequest):
    return not_implemented()


@router.patch("/agents/{agent_id}", response_model=AgentInfo)
def patch_agent(agent_id: str, body: AgentPatch):
    if not agents_registry.is_known(agent_id):
        return JSONResponse(status_code=404, content=error_body("not_found", "No encontré ese agente."))
    if body.paused is not None:
        agents_registry.set_paused(agent_id, body.paused)
    if body.budget_tokens is not None:
        agents_registry.set_budget(agent_id, body.budget_tokens)
    return AgentInfo.model_validate(agents_registry.agent_info(agent_id))


@router.delete("/agents/{agent_id}", status_code=204)
def delete_agent(agent_id: str):
    return not_implemented()


@router.post("/agents/{agent_id}/backtest", response_model=BacktestResult)
def backtest_agent(agent_id: str, body: BacktestRequest | None = None):
    return not_implemented()
