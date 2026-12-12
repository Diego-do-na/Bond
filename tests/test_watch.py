"""Watched folder and scheduler tests (no network)."""
from __future__ import annotations

import asyncio
import shutil
from pathlib import Path

import pytest

from bond.core import config, storage
from bond.core.ledger import Ledger
from bond.ingest.watch import Watcher
from bond.product import scheduler

SYNTHETIC = Path(__file__).resolve().parents[1] / "data" / "synthetic" / "2026-06.csv"


@pytest.fixture
def env(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    for key in ("ANTHROPIC_API_KEY", "BOND_HOST_URL", "BOND_HOST_TOKEN"):
        monkeypatch.delenv(key, raising=False)
    config.reset_settings()
    Ledger.get().reset()
    storage.init_db("sqlite:///:memory:")
    yield tmp_path
    config.reset_settings()
    Ledger.get().reset()


def test_dropped_csv_creates_done_run_and_is_moved(env):
    watch_dir = env / "bandeja"
    watch_dir.mkdir()
    dropped = watch_dir / "estado.csv"
    shutil.copyfile(SYNTHETIC, dropped)
    watcher = Watcher(watch_dir)

    assert asyncio.run(watcher.poll_once()) == []  # first sighting: not yet stable
    assert dropped.exists()
    run_ids = asyncio.run(watcher.poll_once())

    assert len(run_ids) == 1
    assert run_ids[0].startswith("watch")
    assert storage.load_run(run_ids[0]).status == "done"
    assert not dropped.exists()
    assert (watch_dir / "procesados" / "estado.csv").exists()


def test_file_still_growing_is_not_processed(env):
    watch_dir = env / "bandeja"
    watch_dir.mkdir()
    partial = watch_dir / "a_medias.csv"
    content = SYNTHETIC.read_bytes()
    partial.write_bytes(content[:100])
    watcher = Watcher(watch_dir)

    assert asyncio.run(watcher.poll_once()) == []
    partial.write_bytes(content[:200])  # size changed between polls
    assert asyncio.run(watcher.poll_once()) == []
    assert partial.exists()
    assert not (watch_dir / "procesados").exists()


def test_other_extensions_are_ignored(env):
    watch_dir = env / "bandeja"
    watch_dir.mkdir()
    note = watch_dir / "notas.txt"
    note.write_text("hola")
    watcher = Watcher(watch_dir)
    asyncio.run(watcher.poll_once())
    assert asyncio.run(watcher.poll_once()) == []
    assert note.exists()


def test_scheduler_callbacks_fire_and_survive_errors(monkeypatch):
    # Other modules (own agents, proposals) register weekly callbacks in the global
    # registry; start from an empty one so the count only covers this test's callbacks.
    monkeypatch.setattr(scheduler, "_callbacks", {})
    calls: list[str] = []

    def bad():
        raise RuntimeError("x")

    async def good():
        calls.append("ok")

    scheduler.register_callback("weekly", bad)
    scheduler.register_callback("weekly", good)
    try:
        assert asyncio.run(scheduler.fire("weekly")) == 1
        assert calls == ["ok"]
    finally:
        scheduler.unregister_callback("weekly", bad)
        scheduler.unregister_callback("weekly", good)
