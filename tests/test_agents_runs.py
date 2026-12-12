"""Tests for the full run lifecycle and persisted event replay."""

from __future__ import annotations

import asyncio
from collections import Counter
from pathlib import Path

import pytest

from bond.actions.cancel_email import UserProfile
from bond.agents.runs import execute_run, replay
from bond.core import config, storage
from bond.core.events import EventBus
from bond.core.ledger import Ledger

REPO_ROOT = Path(__file__).resolve().parents[1]
SYNTHETIC_DIR = REPO_ROOT / "data" / "synthetic"


@pytest.fixture
def env(monkeypatch, tmp_path):
    """Dry mode, no external services, fresh in-memory persistence."""
    monkeypatch.chdir(tmp_path)
    for key in ("ANTHROPIC_API_KEY", "BOND_HOST_URL", "BOND_HOST_TOKEN"):
        monkeypatch.delenv(key, raising=False)
    config.reset_settings()
    Ledger.get().reset()
    storage.init_db("sqlite:///:memory:")
    yield
    config.reset_settings()
    Ledger.get().reset()


def test_dry_run_ingests_redacts_and_replays_six_synthetic_csvs(env):
    paths = sorted(SYNTHETIC_DIR.glob("*.csv"))
    assert len(paths) == 6
    bus = EventBus()
    run_id = "run-agents-runs-synthetic"
    user = UserProfile(name="Lucía Robles", email="lucia@ejemplo.mx", last4="4821")

    result = asyncio.run(
        execute_run(run_id, paths, user, bus=bus, store=storage)
    )

    saved_run = storage.load_run(run_id)
    assert saved_run is not None and saved_run.status == "done"
    assert len(storage.load_transactions(run_id)) == 243
    assert len(result.report.leaks) >= 3

    events = replay(run_id, store=storage)
    assert events == storage.load_events(run_id)
    assert any(event.agent == "privacy" for event in events)
    assert any(event.agent == "coordinator" for event in events)
    privacy_finished = next(
        event for event in events if event.agent == "privacy" and event.type == "finished"
    )
    assert privacy_finished.data["transactions_count"] == 243
    assert isinstance(privacy_finished.data["counts"], dict)
    assert bus.history(run_id)[-1].data == {"closed": True}
    assert Counter(event.agent for event in events)["coordinator"] > 0


def test_ingest_failure_is_persisted_and_closes_bus(env, tmp_path):
    bus = EventBus()
    run_id = "run-agents-runs-failed"

    with pytest.raises(ValueError):
        asyncio.run(
            execute_run(
                run_id,
                [tmp_path / "missing.csv"],
                bus=bus,
                store=storage,
            )
        )

    saved_run = storage.load_run(run_id)
    assert saved_run is not None and saved_run.status == "failed"
    events = replay(run_id, store=storage)
    assert len(events) == 1
    assert events[0].type == "error"
    assert events[0].data == {"error": "ValueError", "stage": "ingest"}
    assert bus.history(run_id)[-1].data == {"closed": True}
