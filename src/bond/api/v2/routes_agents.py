"""Agents (docs/contratos-v2.md §3.8).

- `GET    /v2/agents`                 -> `AgentList` (5 built-in + custom)
- `POST   /v2/agents`                 -> `201 AgentInfo` (body `CustomAgentSpec`)
- `GET    /v2/agents/activity`        -> `ActivityList` (`agent`, `limit`)
- `POST   /v2/agents/draft`           -> `AgentDraft` (body `AgentDraftRequest`)
- `PATCH  /v2/agents/{id}`            -> `AgentInfo` (body `AgentPatch`)
- `DELETE /v2/agents/{id}`            -> `204` (custom agents only)
- `POST   /v2/agents/{id}/backtest`   -> `BacktestResult` (body `BacktestRequest`, optional)

Static paths (`activity`, `draft`) are declared before `{agent_id}` on purpose.
"""
from __future__ import annotations

from fastapi import APIRouter, Query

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

router = APIRouter(prefix="/v2", tags=["v2"], responses=NOT_IMPLEMENTED)


@router.get("/agents", response_model=AgentList)
def list_agents():
    return not_implemented()


@router.post("/agents", response_model=AgentInfo, status_code=201)
def create_agent(body: CustomAgentSpec):
    return not_implemented()


@router.get("/agents/activity", response_model=ActivityList)
def agents_activity(agent: str | None = None, limit: int = Query(50, ge=1, le=500)):
    return not_implemented()


@router.post("/agents/draft", response_model=AgentDraft)
def draft_agent(body: AgentDraftRequest):
    return not_implemented()


@router.patch("/agents/{agent_id}", response_model=AgentInfo)
def patch_agent(agent_id: str, body: AgentPatch):
    return not_implemented()


@router.delete("/agents/{agent_id}", status_code=204)
def delete_agent(agent_id: str):
    return not_implemented()


@router.post("/agents/{agent_id}/backtest", response_model=BacktestResult)
def backtest_agent(agent_id: str, body: BacktestRequest | None = None):
    return not_implemented()
