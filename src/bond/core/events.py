"""In-memory event bus: one ordered stream of `AgentEvent` per run.

`publish` and `close` are coroutines and must be awaited. The bus lives in one
process and one asyncio event loop and is not thread-safe: from a worker thread,
use `asyncio.run_coroutine_threadsafe(bus.publish(event), loop)`. Nothing is
persisted here (see `bond.core.storage` for that).

Usage from FastAPI with sse-starlette::

    from fastapi import FastAPI
    from sse_starlette.sse import EventSourceResponse

    from bond.core.events import get_bus

    app = FastAPI()

    @app.get("/runs/{run_id}/events")
    async def run_events(run_id: str):
        async def stream():
            async for event in get_bus().subscribe(run_id):
                yield {"event": event.type, "data": event.model_dump_json()}

        return EventSourceResponse(stream())

The producer publishes as it works and closes the run when it is done::

    bus = get_bus()
    try:
        await bus.publish(event)
    finally:
        await bus.close(run_id)

A subscriber may connect before, during or after the run: it first gets the
stored events, then waits for new ones. The last one is the sentinel sent by
`close` (``type="finished"``, ``data={"closed": True}``). Other events may also
have ``type="finished"``, so clients should check ``data["closed"]`` before
closing their `EventSource` (otherwise the browser reconnects and gets the whole
history again). `subscribe` on a run id that never publishes or closes waits
forever, so the endpoint should reject unknown ids.
"""
import asyncio
from collections import deque
from collections.abc import AsyncIterator
from datetime import datetime, timezone

from bond.core.models import AgentEvent

MAX_HISTORY = 2000


class _Run:
    def __init__(self) -> None:
        self.events: deque[AgentEvent] = deque(maxlen=MAX_HISTORY)
        self.total = 0  # events ever published, including the discarded ones
        self.closed = False
        self.changed = asyncio.Condition()

    def append(self, event: AgentEvent) -> None:
        self.events.append(event)
        self.total += 1

    @property
    def first_index(self) -> int:
        return self.total - len(self.events)


class EventBus:
    def __init__(self) -> None:
        self._runs: dict[str, _Run] = {}

    def _run(self, run_id: str) -> _Run:
        run = self._runs.get(run_id)
        if run is None:
            run = self._runs[run_id] = _Run()
        return run

    async def publish(self, event: AgentEvent) -> None:
        """Store the event and wake the subscribers. Ignored if the run is closed."""
        run = self._run(event.run_id)
        async with run.changed:
            if run.closed:
                return
            run.append(event)
            run.changed.notify_all()

    async def subscribe(
        self, run_id: str, from_index: int = 0
    ) -> AsyncIterator[AgentEvent]:
        """Yield the run's events from `from_index`, then new ones until closed.

        `from_index` counts every event ever published in the run, starting at 0.
        Events already discarded by the history limit are skipped, also for a
        subscriber that falls more than `MAX_HISTORY` events behind.
        """
        run = self._run(run_id)
        index = max(from_index, 0)
        while True:
            async with run.changed:
                await run.changed.wait_for(lambda: run.total > index or run.closed)
                if run.total <= index:
                    return
                index = max(index, run.first_index)
                event = run.events[index - run.first_index]
            index += 1
            # yield outside the lock so a slow consumer never blocks publishers
            yield event

    def history(self, run_id: str) -> list[AgentEvent]:
        """Copy of the stored events (the last `MAX_HISTORY`), oldest first."""
        run = self._runs.get(run_id)
        return list(run.events) if run else []

    async def close(self, run_id: str) -> None:
        """Publish the 'finished' sentinel and end the iterators. Idempotent."""
        run = self._run(run_id)
        async with run.changed:
            if run.closed:
                return
            run.append(
                AgentEvent(
                    run_id=run_id,
                    ts=datetime.now(timezone.utc),
                    agent="coordinator",
                    type="finished",
                    message="Análisis terminado",
                    data={"closed": True},
                )
            )
            run.closed = True
            run.changed.notify_all()


_bus: EventBus | None = None


def get_bus() -> EventBus:
    """Process-wide `EventBus`."""
    global _bus
    if _bus is None:
        _bus = EventBus()
    return _bus
