from __future__ import annotations

from datetime import date, datetime, timezone

import httpx
import pytest

from bond.api import routes_runs
from bond.api.app import create_app
from bond.core import storage
from bond.core.events import EventBus
from bond.core.ledger import Ledger
from bond.core.models import AgentEvent
from bond.privacy.audit import AuditLog
from bond.privacy.pipeline import PrivacyResult


@pytest.fixture
def api(tmp_path, monkeypatch):
    storage.init_db(f"sqlite:///{tmp_path / 'runs.db'}")
    bus = EventBus()
    monkeypatch.setattr(routes_runs, "get_bus", lambda: bus)
    routes_runs._PRIVACY_RESULTS.clear()
    return create_app(), bus


@pytest.mark.asyncio
async def test_missing_run_returns_json_404(api):
    app, _ = api
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url="http://test",
    ) as client:
        response = await client.get("/runs/missing")

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "not_found"


@pytest.mark.asyncio
async def test_run_status_includes_period_privacy_and_cost(api):
    app, _ = api
    storage.save_run(
        "status-run",
        status="done",
        period_start=date(2026, 1, 1),
        period_end=date(2026, 1, 31),
        privacy_counts={"[EMAIL]": 2},
    )
    AuditLog.get().record("status-run", {"[EMAIL]": 2}, llm_used=True)
    Ledger.get().record("status-run", "auditor", "unknown-model", 10, 5)

    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url="http://test",
    ) as client:
        response = await client.get("/runs/status-run")

    assert response.status_code == 200
    assert response.json() == {
        "status": "done",
        "period_start": "2026-01-01",
        "period_end": "2026-01-31",
        "transactions_count": 0,
        "privacy_counts": {"[EMAIL]": 2},
        "llm_used": True,
        "cost": {
            "by_agent": {
                "auditor": {
                    "calls": 1,
                    "input_tokens": 10,
                    "output_tokens": 5,
                    "cached_tokens": 0,
                    "total_tokens": 15,
                    "estimated_usd": 0.0,
                }
            },
            "total_tokens": 15,
            "estimated_usd": 0.0,
        },
    }


@pytest.mark.asyncio
async def test_sse_replays_bus_events_and_sends_done(api):
    app, bus = api
    storage.save_run("stream-run", status="running")
    for event_type in ("started", "decision"):
        await bus.publish(
            AgentEvent(
                run_id="stream-run",
                ts=datetime.now(timezone.utc),
                agent="coordinator",
                type=event_type,
                message=event_type,
            )
        )
    await bus.close("stream-run")

    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url="http://test",
    ) as client:
        response = await client.get("/runs/stream-run/events")

    assert response.status_code == 200
    assert "event: started" in response.text
    assert "event: decision" in response.text
    assert "event: done" in response.text


@pytest.mark.asyncio
async def test_privacy_sample_is_limited_to_three_pairs(api):
    app, _ = api
    storage.save_run("sample-run")
    routes_runs.save_privacy_result(
        "sample-run",
        PrivacyResult(
            transactions=[],
            sample=[(f"post-regex-{i}", f"final-{i}") for i in range(5)],
        ),
    )

    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url="http://test",
    ) as client:
        response = await client.get("/runs/sample-run/privacy/sample")

    assert response.status_code == 200
    sample = response.json()["sample"]
    assert sample == [
        ["post-regex-0", "final-0"],
        ["post-regex-1", "final-1"],
        ["post-regex-2", "final-2"],
    ]
    assert len(sample) <= 3
