"""Privacy audit log: stores redaction counts per run_id, never redacted values.

Exposes ``AuditLog`` for tracking how many items of each PII category were
redacted during a run. Keys must be bracketed token names (such as
``[TARJETA]``, ``[CLABE]``, ``[NOMBRE]``, ``[DESCRIPCION_TACHADA]``) and values
must be non-negative integers, structurally preventing raw PII from ever being
recorded.
"""

from __future__ import annotations

import re
import threading
from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any

__all__ = ["AuditLog"]

_TOKEN_KEY = re.compile(r"^\[[A-Z0-9_ +]+\]$")


@dataclass
class _RunAudit:
    counts: dict[str, int] = field(default_factory=dict)
    llm_used: bool = False
    transactions_count: int = 0
    stripped_headers: int = 0


class AuditLog:
    """Thread-safe store of redaction counts keyed by ``run_id``.

    Never stores raw statement lines or redacted PII values.
    """

    _instance: AuditLog | None = None
    _instance_lock = threading.Lock()

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._runs: dict[str, _RunAudit] = {}

    @classmethod
    def get(cls) -> AuditLog:
        """Return the process-wide ``AuditLog`` singleton."""
        with cls._instance_lock:
            if cls._instance is None:
                cls._instance = cls()
            return cls._instance

    def record(
        self,
        run_id: str,
        counts: Mapping[str, int],
        *,
        llm_used: bool = False,
        transactions_count: int = 0,
        stripped_headers: int = 0,
    ) -> None:
        """Record redaction counts for ``run_id``.

        Raises ``ValueError`` if ``run_id`` is empty, a key is not a bracketed
        token label, or a count is not a non-negative integer.
        """
        if not isinstance(run_id, str) or not run_id.strip():
            raise ValueError("run_id must be a non-empty string")
        validated: dict[str, int] = {}
        for token, count in counts.items():
            if not isinstance(token, str) or not _TOKEN_KEY.match(token):
                raise ValueError(f"Invalid redaction token key: {token!r}")
            if isinstance(count, bool) or not isinstance(count, int) or count < 0:
                raise ValueError(f"Count for {token} must be a non-negative int")
            if count > 0:
                validated[token] = count

        with self._lock:
            entry = self._runs.get(run_id)
            if entry is None:
                entry = _RunAudit()
                self._runs[run_id] = entry
            for token, count in validated.items():
                entry.counts[token] = entry.counts.get(token, 0) + count
            entry.llm_used = entry.llm_used or bool(llm_used)
            entry.transactions_count += int(transactions_count)
            entry.stripped_headers += int(stripped_headers)

    def get_counts(self, run_id: str) -> dict[str, int]:
        """Return a copy of the token counts recorded for ``run_id``."""
        with self._lock:
            entry = self._runs.get(run_id)
            return dict(entry.counts) if entry is not None else {}

    def to_dict(self, run_id: str | None = None) -> dict[str, Any]:
        """Serialize audit counts to a JSON-safe dictionary.

        If ``run_id`` is given, returns the summary for that run:
        ``{"run_id", "counts", "total", "llm_used", "transactions_count", "stripped_headers"}``.
        Otherwise returns a mapping ``{run_id: summary_dict}`` for all runs.
        """
        with self._lock:
            if run_id is not None:
                entry = self._runs.get(run_id)
                return self._format_entry(run_id, entry)
            return {
                rid: self._format_entry(rid, entry)
                for rid, entry in self._runs.items()
            }

    def clear(self, run_id: str | None = None) -> None:
        """Clear one run (if ``run_id`` is provided) or all runs."""
        with self._lock:
            if run_id is None:
                self._runs.clear()
            else:
                self._runs.pop(run_id, None)

    @staticmethod
    def _format_entry(run_id: str, entry: _RunAudit | None) -> dict[str, Any]:
        if entry is None:
            return {
                "run_id": run_id,
                "counts": {},
                "total": 0,
                "llm_used": False,
                "transactions_count": 0,
                "stripped_headers": 0,
            }
        counts = dict(entry.counts)
        return {
            "run_id": run_id,
            "counts": counts,
            "total": sum(counts.values()),
            "llm_used": entry.llm_used,
            "transactions_count": entry.transactions_count,
            "stripped_headers": entry.stripped_headers,
        }
