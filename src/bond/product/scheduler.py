"""Periodic asyncio tasks: workspace re-analysis and a callback registry.

* ``start_scheduler(minutes)`` re-analyzes the workspace every ``minutes`` and
  fires ``weekly`` callbacks once every 7 days.
* ``register_callback(trigger, fn)`` lets other modules (own agents) hook into a
  trigger. Callbacks may be sync or async; failures are logged without detail.
"""
from __future__ import annotations

import asyncio
import inspect
import logging
from collections.abc import Callable
from typing import Any
from uuid import uuid4

logger = logging.getLogger(__name__)

WEEKLY = "weekly"
WEEK_SECONDS = 7 * 24 * 3600
_callbacks: dict[str, list[Callable[[], Any]]] = {}


def register_callback(trigger: str, fn: Callable[[], Any]) -> None:
    """Register ``fn`` for ``trigger`` (e.g. ``'weekly'``); duplicates are ignored."""
    items = _callbacks.setdefault(trigger, [])
    if fn not in items:
        items.append(fn)


def unregister_callback(trigger: str, fn: Callable[[], Any]) -> None:
    if fn in _callbacks.get(trigger, []):
        _callbacks[trigger].remove(fn)


async def fire(trigger: str) -> int:
    """Run every callback of ``trigger``; return how many succeeded."""
    ok = 0
    for fn in list(_callbacks.get(trigger, [])):
        try:
            result = fn()
            if inspect.isawaitable(result):
                await result
            ok += 1
        except Exception as exc:
            logger.warning("Scheduler callback failed (%s)", type(exc).__name__)
    return ok


async def reanalyze_workspace() -> str | None:
    """Run the coordinator over the (already redacted) workspace transactions."""
    from bond.agents.coordinator import run_coordinator
    from bond.core import storage
    from bond.product import workspace

    txs = workspace.transactions()
    if not txs:
        return None
    run_id = f"reanalyze{uuid4().hex}"
    storage.save_run(run_id, status="running")
    await run_coordinator(run_id, txs)
    return run_id


async def _loop(minutes: int) -> None:
    elapsed = 0.0
    interval = minutes * 60
    while True:
        await asyncio.sleep(interval)
        elapsed += interval
        try:
            await reanalyze_workspace()
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            logger.warning("Workspace re-analysis failed (%s)", type(exc).__name__)
        if elapsed >= WEEK_SECONDS:
            elapsed = 0.0
            await fire(WEEKLY)


def start_scheduler(minutes: int) -> asyncio.Task:
    return asyncio.create_task(_loop(max(1, minutes)), name="bond-scheduler")
