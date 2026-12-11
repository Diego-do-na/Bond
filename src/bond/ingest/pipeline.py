"""Ingestion pipeline: load statement files (CSV/PDF) into deduplicated transactions.

This module is the entry point for ``bond.privacy.pipeline``.

Public API:

- ``IngestResult``:
  - ``transactions: list[Transaction]`` — deduplicated, sorted by ``date`` ascending.
  - ``stats_by_file: dict[str, ParseStats]`` — per-file parsing statistics keyed by filename.
  - ``dropped_duplicates: int`` — number of duplicate rows removed by ``dedupe``.
  - ``period_start: date | None`` — earliest transaction date, or ``None`` if empty.
  - ``period_end: date | None`` — latest transaction date, or ``None`` if empty.
  - ``errors: list[tuple[str, str]]`` — ``(filename, mensaje_es)`` for files that failed.
- ``load_files(paths: Sequence[str | Path]) -> IngestResult``
"""
from __future__ import annotations

import importlib
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

from bond.core.models import Transaction
from bond.ingest.csv_parser import ParseStats, parse_csv
from bond.ingest.dedupe import dedupe

__all__ = ["IngestResult", "load_files"]


@dataclass
class IngestResult:
    """Output of ``load_files``; feeds directly into ``bond.privacy.pipeline``."""

    transactions: list[Transaction]
    stats_by_file: dict[str, ParseStats]
    dropped_duplicates: int
    period_start: date | None
    period_end: date | None
    errors: list[tuple[str, str]] = field(default_factory=list)


def _load_pdf_parser():
    """Import ``bond.ingest.pdf_parser.parse_pdf`` if the optional module exists."""
    try:
        mod = importlib.import_module("bond.ingest.pdf_parser")
    except ModuleNotFoundError:
        return None
    return getattr(mod, "parse_pdf", None)


def load_files(paths: Sequence[str | Path]) -> IngestResult:
    """Load CSV and PDF statement files, deduplicate, sort by date, and compute period.

    Errors on individual files are collected in ``IngestResult.errors`` as
    ``(filename, mensaje_es)`` without aborting the remaining files.
    """
    all_transactions: list[Transaction] = []
    stats_by_file: dict[str, ParseStats] = {}
    errors: list[tuple[str, str]] = []

    for raw_path in paths:
        path = Path(raw_path)
        name = path.name or str(path)

        if not path.exists() or not path.is_file():
            errors.append((name, f"No se encontró el archivo: {name}."))
            continue

        suffix = path.suffix.lower()
        if suffix == ".csv":
            parser = parse_csv
        elif suffix == ".pdf":
            parser = _load_pdf_parser()
            if parser is None:
                errors.append((name, "El soporte para archivos PDF no está disponible todavía."))
                continue
        else:
            ext = suffix or "sin extensión"
            errors.append((name, f"Formato de archivo no soportado ({ext}): usa CSV o PDF."))
            continue

        try:
            txs, stats = parser(path, source=name)
        except Exception as exc:
            errors.append((name, f"No se pudo leer el archivo {name}: {exc}"))
            continue

        all_transactions.extend(txs)
        stats_by_file[name] = stats

    unique_txs, dropped = dedupe(all_transactions)
    unique_txs.sort(key=lambda t: t.date)

    period_start = unique_txs[0].date if unique_txs else None
    period_end = unique_txs[-1].date if unique_txs else None

    return IngestResult(
        transactions=unique_txs,
        stats_by_file=stats_by_file,
        dropped_duplicates=dropped,
        period_start=period_start,
        period_end=period_end,
        errors=errors,
    )
