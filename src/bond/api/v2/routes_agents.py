"""Agents (docs/contratos-v2.md §3.8).

- `GET    /v2/agents`                 -> `AgentList` (5 built-in + custom)
- `POST   /v2/agents`                 -> `201 AgentInfo` (body `CustomAgentSpec` or `{"spec": CustomAgentSpec}`)
- `GET    /v2/agents/activity`        -> `ActivityList` (`agent`, `run_id`, `limit`, `offset`; newest first)
- `POST   /v2/agents/draft`           -> `AgentDraft` (body `AgentDraftRequest`)
- `PATCH  /v2/agents/{id}`            -> `AgentInfo` (body `AgentPatch`)
- `DELETE /v2/agents/{id}`            -> `204` (custom agents only; `409 builtin_agent`)
- `POST   /v2/agents/{id}/backtest`   -> `BacktestResult` (body `BacktestRequest`, optional)

Static paths (`activity`, `draft`) are declared before `{agent_id}` on purpose.
Custom agents may only `notify` or `propose` with permissions ⊆ `[read, propose]`;
anything else is `422 validation_error` (schema or `custom_agents.validate_spec`).
"""
from __future__ import annotations

from fastapi import APIRouter, Query, Response
from fastapi.responses import JSONResponse
from pydantic import ConfigDict

from bond.api.errors import error_body
from bond.api.v2 import NOT_IMPLEMENTED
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
    _Model,
)
from bond.product import agents_registry, custom_agents

router = APIRouter(prefix="/v2", tags=["v2"], responses=NOT_IMPLEMENTED)

# ActivityEntry.type is frozen: map the registry-only event types onto it
_ACTIVITY_TYPES = {"budget_exhausted": "budget", "paused": "finished"}


class CreateAgentRequest(_Model):
    """Wrapped form `{"spec": CustomAgentSpec}` accepted next to the bare spec."""

    model_config = ConfigDict(extra="forbid")
    spec: CustomAgentSpec


def _not_found() -> JSONResponse:
    return JSONResponse(status_code=404, content=error_body("not_found", "No encontré ese agente."))


def _invalid(message: str) -> JSONResponse:
    return JSONResponse(status_code=422, content=error_body("validation_error", message))


@router.get("/agents", response_model=AgentList)
def list_agents():
    items = agents_registry.list_agents() + custom_agents.list_infos()
    return AgentList.model_validate({"items": items})


@router.post("/agents", response_model=AgentInfo, status_code=201)
def create_agent(body: CustomAgentSpec | CreateAgentRequest):
    spec = body.spec if isinstance(body, CreateAgentRequest) else body
    try:
        agent_id = custom_agents.create(spec)
    except custom_agents.SpecError as exc:
        return _invalid(str(exc))
    return AgentInfo.model_validate(custom_agents.agent_info(agent_id))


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
    try:
        result = custom_agents.draft(body.text)
    except (custom_agents.DraftError, custom_agents.SpecError) as exc:
        return _invalid(str(exc))
    return AgentDraft.model_validate(
        {
            "spec": result["spec"],
            "yaml": result["yaml"],
            "explain": result["explain"],
            "warnings": result["warnings"],
        }
    )


@router.patch("/agents/{agent_id}", response_model=AgentInfo)
def patch_agent(agent_id: str, body: AgentPatch):
    custom = custom_agents.exists(agent_id)
    if not custom and not agents_registry.is_known(agent_id):
        return _not_found()
    if body.paused is not None:
        agents_registry.set_paused(agent_id, body.paused)
    if body.budget_tokens is not None:
        agents_registry.set_budget(agent_id, body.budget_tokens)
    info = custom_agents.agent_info(agent_id) if custom else agents_registry.agent_info(agent_id)
    return AgentInfo.model_validate(info)


@router.delete("/agents/{agent_id}", status_code=204)
def delete_agent(agent_id: str):
    if agents_registry.is_known(agent_id):
        return JSONResponse(
            status_code=409, content=error_body("builtin_agent", "Los agentes de Bond no se pueden borrar.")
        )
    if not custom_agents.delete(agent_id):
        return _not_found()
    return Response(status_code=204)


@router.post("/agents/{agent_id}/backtest", response_model=BacktestResult)
def backtest_agent(agent_id: str, body: BacktestRequest | None = None):
    spec = body.spec if body is not None else None
    if spec is None:
        spec = custom_agents.get_spec(agent_id) if custom_agents.exists(agent_id) else None
        if spec is None:
            return _not_found()
    try:
        result = custom_agents.backtest(spec)
    except custom_agents.SpecError as exc:
        return _invalid(str(exc))
    return BacktestResult.model_validate(result)
