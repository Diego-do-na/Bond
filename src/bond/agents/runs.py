"""Run lifecycle: ingest statements, redact data, coordinate decisions, and replay events.

A typical run creates its ``Run`` record, ingests all statement files (the six
synthetic CSVs take under 2 seconds), emits privacy counts, saves only redacted
transactions, and then runs the coordinator (usually a few seconds in dry mode).
The event bus is closed on both success and failure; replay reads the persisted
event history and does not include the bus-only close sentinel.
"""

from __future__ import annotations

import logging
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from bond.actions.cancel_email import UserProfile
from bond.agents.coordinator import CoordinatorResult, run_coordinator
from bond.core import storage
from bond.core.config import get_settings
from bond.core.events import EventBus, get_bus
from bond.core.models import AgentEvent, Transaction
from bond.ingest.pipeline import load_files
from bond.privacy.pipeline import redact_transactions

__all__ = ["execute_run", "replay"]

logger = logging.getLogger(__name__)


async def execute_run(
    run_id: str,
    file_paths: Sequence[str | Path],
    user: UserProfile | dict[str, Any] | None = None,
    *,
    bus: EventBus | None = None,
    store: Any = storage,
) -> CoordinatorResult:
    """Execute a complete run and persist its result and live events.

    On failure, records a sanitized ``error`` event, marks the run failed, closes
    the bus, and re-raises the original exception for the background caller.
    """
    active_bus = bus if bus is not None else get_bus()
    active_store = store if store is not None else storage
    stage = "ingest"

    async def emit(agent: str, event_type: str, message: str, data: dict[str, Any]) -> None:
        event = AgentEvent(
            run_id=run_id,
            ts=datetime.now(UTC),
            agent=agent,
            type=event_type,
            message=message,
            data=data,
        )
        if hasattr(active_store, "append_event"):
            active_store.append_event(event)
        await active_bus.publish(event)

    try:
        active_store.save_run(run_id, status="running")

        ingest = load_files(file_paths)
        if ingest.errors:
            raise ValueError("No se pudieron cargar todos los archivos de movimientos.")

        stage = "privacy"
        await emit(
            "privacy",
            "started",
            f"Privacidad inició el tachado de {len(ingest.transactions)} movimientos",
            {"transactions_count": len(ingest.transactions)},
        )
        privacy = redact_transactions(
            ingest.transactions,
            use_llm=get_settings().llm_mode != "dry",
            run_id=run_id,
        )
        active_store.save_transactions(run_id, privacy.transactions)
        active_store.save_run(
            run_id,
            status="running",
            period_start=ingest.period_start,
            period_end=ingest.period_end,
            privacy_counts=privacy.counts,
        )
        await emit(
            "privacy",
            "finished",
            f"Privacidad terminó el tachado de {len(privacy.transactions)} movimientos",
            {
                "transactions_count": len(privacy.transactions),
                "counts": privacy.counts,
                "llm_used": privacy.llm_used,
            },
        )

        stage = "coordinator"
        result = await run_coordinator(
            run_id,
            privacy.transactions,
            user,
            bus=active_bus,
            store=active_store,
        )
        if active_store is storage:
            _run_custom_agents(run_id, len(result.report.leaks))
            _verify_savings(run_id)
        return result
    except Exception as exc:
        active_store.save_run(run_id, status="failed")
        await emit(
            "privacy" if stage == "privacy" else "coordinator",
            "error",
            f"El run falló ({type(exc).__name__})",
            {"error": type(exc).__name__, "stage": stage},
        )
        raise
    finally:
        await active_bus.close(run_id)


def _run_custom_agents(run_id: str, leaks_found: int) -> None:
    """Fire ``on_upload`` (and ``on_leak`` if leaks were found) custom agents.

    Custom agents only read the workspace and create proposals/notifications;
    a failure here never fails the run.
    """
    try:
        from bond.product import custom_agents

        custom_agents.on_run_finished(run_id, leaks_found)
    except Exception as exc:
        logger.warning("Custom agents hook failed (%s)", type(exc).__name__)


def _verify_savings(run_id: str) -> None:
    """Confirm savings for cancelled charges that no longer appear; never fails the run."""
    try:
        from bond.product import verify_savings

        verify_savings.on_run_finished(run_id)
    except Exception as exc:
        logger.warning("Savings verification hook failed (%s)", type(exc).__name__)


def replay(run_id: str, *, store: Any = storage) -> list[AgentEvent]:
    """Return persisted events for ``run_id`` in append order."""
    active_store = store if store is not None else storage
    return active_store.load_events(run_id)
