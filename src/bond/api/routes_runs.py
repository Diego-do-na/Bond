"""Endpoints for run status, event streaming, and privacy samples.

SSE event examples::

    event: started
    data: {"run_id":"r1","type":"started","message":"Análisis iniciado"}
    event: tool_call
    data: {"run_id":"r1","type":"tool_call","message":"Herramienta"}
    event: tool_result
    data: {"run_id":"r1","type":"tool_result","message":"Resultado"}
    event: decision
    data: {"run_id":"r1","type":"decision","message":"Decisión"}
    event: finished
    data: {"run_id":"r1","type":"finished","message":"Agente terminado"}
    event: error
    data: {"run_id":"r1","type":"error","message":"Error"}
    event: done
    data: {"run_id":"r1","closed":true}

Privacy samples should be registered with :func:`save_privacy_result` immediately
after redaction. Only the already-sanitized sample from ``PrivacyResult`` is
kept in memory; raw descriptions are never included in the response.
"""
from __future__ import annotations

import json
from typing import Any

from fastapi import APIRouter, HTTPException
from sse_starlette.sse import EventSourceResponse

from bond.core import storage
from bond.core.events import get_bus
from bond.core.ledger import Ledger
from bond.privacy.audit import AuditLog
from bond.privacy.pipeline import PrivacyResult

router = APIRouter()

_TERMINAL_STATUSES = {"done", "finished", "failed", "error", "completed"}
_PRIVACY_RESULTS: dict[str, PrivacyResult] = {}


def save_privacy_result(run_id: str, result: PrivacyResult) -> None:
    """Keep the redaction result available to ``GET /runs/{id}/privacy/sample``."""
    _PRIVACY_RESULTS[run_id] = result


@router.get("/runs/{run_id}")
def get_run(run_id: str) -> dict[str, Any]:
    """Return status, privacy counts, transaction count, and estimated LLM cost."""
    run = storage.load_run(run_id)
    if run is None:
        raise HTTPException(status_code=404)

    audit = AuditLog.get().to_dict(run_id)
    privacy_result = _PRIVACY_RESULTS.get(run_id) or getattr(run, "privacy_result", None)
    return {
        "status": run.status,
        "period_start": run.period_start,
        "period_end": run.period_end,
        "transactions_count": len(storage.load_transactions(run_id)),
        "privacy_counts": run.privacy_counts or {},
        "llm_used": bool(
            audit["llm_used"]
            if privacy_result is None
            else privacy_result.llm_used
        ),
        "cost": Ledger.get().summary(run_id),
    }


@router.get("/runs/{run_id}/events")
async def run_events(run_id: str) -> EventSourceResponse:
    """Replay run events and stream new ones, sending ``done`` on closure."""
    run = storage.load_run(run_id)
    if run is None:
        raise HTTPException(status_code=404)

    async def stream():
        if run.status in _TERMINAL_STATUSES:
            for event in storage.load_events(run_id):
                yield {"event": event.type, "data": event.model_dump_json()}
            yield {
                "event": "done",
                "data": json.dumps({"run_id": run_id, "closed": True}),
            }
            return

        async for event in get_bus().subscribe(run_id):
            if event.data.get("closed") is True:
                yield {"event": "done", "data": event.model_dump_json()}
                return
            yield {"event": event.type, "data": event.model_dump_json()}

    return EventSourceResponse(stream(), ping=15)


@router.get("/runs/{run_id}/privacy/sample")
def privacy_sample(run_id: str) -> dict[str, list[list[str]]]:
    """Return up to three post-regex/final pairs from the saved redaction result."""
    run = storage.load_run(run_id)
    if run is None:
        raise HTTPException(status_code=404)

    result = _PRIVACY_RESULTS.get(run_id) or getattr(run, "privacy_result", None)
    sample = [] if result is None else result.sample
    return {"sample": [list(pair) for pair in sample[:3]]}
