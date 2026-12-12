""""Bond notó" proposals and the bell (docs/contratos-v2.md §3.7).

- `GET  /v2/proposals`                -> `ProposalList` (open ones, newest first; regenerates first)
- `POST /v2/proposals/{id}/accept`    -> `ProposalResult` (`result.route`, `result.agent_id` for create_agent)
- `POST /v2/proposals/{id}/dismiss`   -> `ProposalResult`; body `{"suppress": bool}` (default false)
  snoozes the key for a week, `true` suppresses it for good.
- `404 not_found` unknown id; `409 invalid_transition` when it is no longer open.
"""
from __future__ import annotations

from fastapi import APIRouter
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from bond.api.errors import error_body
from bond.api.v2.schemas import ProposalList, ProposalResult
from bond.product import proposals

router = APIRouter(prefix="/v2", tags=["v2"])


class DismissRequest(BaseModel):
    suppress: bool = False


def _not_found() -> JSONResponse:
    return JSONResponse(status_code=404, content=error_body("not_found", "La propuesta no existe."))


def _closed() -> JSONResponse:
    return JSONResponse(status_code=409, content=error_body("invalid_transition", "La propuesta ya fue atendida."))


@router.get("/proposals", response_model=ProposalList)
def list_proposals():
    proposals.regenerate()
    return ProposalList(items=proposals.list_open())


@router.post("/proposals/{proposal_id}/accept", response_model=ProposalResult)
def accept_proposal(proposal_id: str):
    try:
        result = proposals.accept(proposal_id)
    except proposals.ProposalNotFound:
        return _not_found()
    except proposals.ProposalClosed:
        return _closed()
    return ProposalResult(proposal_id=proposal_id, status="accepted", result=result)


@router.post("/proposals/{proposal_id}/dismiss", response_model=ProposalResult)
def dismiss_proposal(proposal_id: str, body: DismissRequest | None = None):
    try:
        proposals.dismiss(proposal_id, suppress=bool(body and body.suppress))
    except proposals.ProposalNotFound:
        return _not_found()
    except proposals.ProposalClosed:
        return _closed()
    return ProposalResult(proposal_id=proposal_id, status="dismissed", result={})
