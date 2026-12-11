""""Bond notó" proposals and the bell (docs/contratos-v2.md §3.7).

- `GET  /v2/proposals`                -> `ProposalList` (open ones, newest first)
- `POST /v2/proposals/{id}/accept`    -> `ProposalResult`
- `POST /v2/proposals/{id}/dismiss`   -> `ProposalResult` (also suppresses its key)
"""
from __future__ import annotations

from fastapi import APIRouter

from bond.api.v2 import NOT_IMPLEMENTED, not_implemented
from bond.api.v2.schemas import ProposalList, ProposalResult

router = APIRouter(prefix="/v2", tags=["v2"], responses=NOT_IMPLEMENTED)


@router.get("/proposals", response_model=ProposalList)
def list_proposals():
    return not_implemented()


@router.post("/proposals/{proposal_id}/accept", response_model=ProposalResult)
def accept_proposal(proposal_id: str):
    return not_implemented()


@router.post("/proposals/{proposal_id}/dismiss", response_model=ProposalResult)
def dismiss_proposal(proposal_id: str):
    return not_implemented()
