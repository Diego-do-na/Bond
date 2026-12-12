"""Watched folder: statements dropped in ``BOND_WATCH_DIR`` become runs.

Polls every ``POLL_SECONDS`` without extra dependencies. A ``.csv``/``.pdf`` file
is processed once its size is unchanged between two polls (so half-written files
are skipped); it then goes through ``execute_run`` like ``POST /runs`` and is
moved to ``<dir>/procesados/``. Failed files go to ``<dir>/con_error/``.
No file names or contents are logged.
"""
from __future__ import annotations

import asyncio
import logging
import shutil
from pathlib import Path
from uuid import uuid4

from bond.agents.runs import execute_run
from bond.core import storage

logger = logging.getLogger(__name__)

POLL_SECONDS = 2.0
PROCESSED_DIR = "procesados"
FAILED_DIR = "con_error"
_SUFFIXES = {".csv", ".pdf"}


def _unique_target(folder: Path, name: str) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / name
    if target.exists():
        target = folder / f"{uuid4().hex[:8]}-{name}"
    return target


class Watcher:
    """Stateful poller; ``poll_once`` is deterministic and used by tests."""

    def __init__(self, directory: str | Path) -> None:
        self.directory = Path(directory)
        self._sizes: dict[Path, int] = {}

    def _candidates(self) -> list[Path]:
        if not self.directory.is_dir():
            return []
        return sorted(
            p
            for p in self.directory.iterdir()
            if p.is_file() and p.suffix.lower() in _SUFFIXES and not p.name.startswith(".")
        )

    def _stable_files(self) -> list[Path]:
        seen: dict[Path, int] = {}
        stable: list[Path] = []
        for path in self._candidates():
            try:
                size = path.stat().st_size
            except OSError:
                continue
            if size > 0 and self._sizes.get(path) == size:
                stable.append(path)
            else:
                seen[path] = size
        self._sizes = seen
        return stable

    async def poll_once(self) -> list[str]:
        """Process stable files; return the ids of the runs created."""
        run_ids: list[str] = []
        for path in self._stable_files():
            run_id = await self._process(path)
            if run_id:
                run_ids.append(run_id)
        return run_ids

    async def _process(self, path: Path) -> str | None:
        run_id = f"watch{uuid4().hex}"
        staging = self.directory / f".{run_id}{path.suffix.lower()}"
        try:
            path.replace(staging)  # claim the file so it is never processed twice
        except OSError:
            return None
        storage.save_run(run_id, status="queued")
        try:
            await execute_run(run_id, [staging])
            destination = _unique_target(self.directory / PROCESSED_DIR, path.name)
        except Exception as exc:  # execute_run already marked the run failed
            logger.warning("Watched file failed (%s)", type(exc).__name__)
            destination = _unique_target(self.directory / FAILED_DIR, path.name)
        shutil.move(str(staging), str(destination))
        return run_id

    async def run_forever(self, interval: float = POLL_SECONDS) -> None:
        while True:
            try:
                await self.poll_once()
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                logger.warning("Watcher poll failed (%s)", type(exc).__name__)
            await asyncio.sleep(interval)


def start_watcher(directory: str | Path, interval: float = POLL_SECONDS) -> asyncio.Task:
    """Create the folder and start polling it as an asyncio task."""
    Path(directory).mkdir(parents=True, exist_ok=True)
    return asyncio.create_task(Watcher(directory).run_forever(interval), name="bond-watcher")
