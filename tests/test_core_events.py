import asyncio
from datetime import datetime, timezone

import pytest

from bond.core import events
from bond.core.events import MAX_HISTORY, EventBus, get_bus
from bond.core.models import AgentEvent


def make_event(message: str, run_id: str = "r1", type: str = "decision") -> AgentEvent:
    return AgentEvent(
        run_id=run_id,
        ts=datetime.now(timezone.utc),
        agent="auditor",
        type=type,
        message=message,
    )


async def collect(bus: EventBus, run_id: str = "r1", from_index: int = 0) -> list[str]:
    return [event.message async for event in bus.subscribe(run_id, from_index)]


async def finish(*tasks: asyncio.Task) -> list:
    return await asyncio.wait_for(asyncio.gather(*tasks), timeout=1)


CLOSED = "Análisis terminado"


@pytest.mark.asyncio
async def test_replays_history_then_receives_new_events():
    bus = EventBus()
    for message in ("1", "2", "3"):
        await bus.publish(make_event(message))
    stream = bus.subscribe("r1")
    replayed = [(await anext(stream)).message for _ in range(3)]
    assert replayed == ["1", "2", "3"]

    pending = asyncio.create_task(anext(stream))
    await asyncio.sleep(0)
    assert not pending.done()
    await bus.publish(make_event("4"))
    assert (await finish(pending))[0].message == "4"
    await stream.aclose()


@pytest.mark.asyncio
async def test_close_sends_sentinel_and_ends_every_iterator():
    bus = EventBus()
    first = asyncio.create_task(collect(bus))
    second = asyncio.create_task(collect(bus))
    await asyncio.sleep(0)  # both are waiting on an empty run
    await bus.publish(make_event("1"))
    # a 'finished' event from an agent must not end the stream
    await bus.publish(make_event("2", type="finished"))
    await bus.publish(make_event("3"))
    await bus.close("r1")

    assert await finish(first, second) == [["1", "2", "3", CLOSED]] * 2
    sentinel = bus.history("r1")[-1]
    assert (sentinel.type, sentinel.data) == ("finished", {"closed": True})


@pytest.mark.asyncio
async def test_closed_run_replays_and_ignores_later_calls():
    bus = EventBus()
    await bus.publish(make_event("1"))
    await bus.close("r1")
    await bus.close("r1")
    await bus.publish(make_event("late"))

    assert await finish(asyncio.create_task(collect(bus))) == [["1", CLOSED]]
    assert [event.message for event in bus.history("r1")] == ["1", CLOSED]


@pytest.mark.asyncio
async def test_from_index_and_runs_are_isolated():
    bus = EventBus()
    for message in ("1", "2", "3"):
        await bus.publish(make_event(message))
    await bus.publish(make_event("other", run_id="r2"))
    await bus.close("r1")

    result = await finish(
        asyncio.create_task(collect(bus, from_index=2)),
        asyncio.create_task(collect(bus, from_index=99)),
    )
    assert result == [["3", CLOSED], []]
    assert [event.message for event in bus.history("r2")] == ["other"]
    assert bus.history("unknown") == []


@pytest.mark.asyncio
async def test_history_is_limited_and_indexes_stay_absolute():
    bus = EventBus()
    await bus.publish(make_event("0"))
    slow = bus.subscribe("r1")
    assert (await anext(slow)).message == "0"
    for i in range(1, MAX_HISTORY + 5):
        await bus.publish(make_event(str(i)))

    history = bus.history("r1")
    assert len(history) == MAX_HISTORY
    assert history[0].message == "5"
    assert (await anext(slow)).message == "5"  # discarded events are skipped
    await slow.aclose()

    await bus.close("r1")
    tail = await finish(asyncio.create_task(collect(bus, from_index=MAX_HISTORY + 4)))
    assert tail == [[str(MAX_HISTORY + 4), CLOSED]]


def test_get_bus_is_a_singleton(monkeypatch):
    monkeypatch.setattr(events, "_bus", None)
    assert get_bus() is get_bus()
