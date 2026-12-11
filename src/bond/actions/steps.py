"""Cancellation steps catalog and lookup by canonical merchant.

Loads ``data/cancel_steps.yaml`` and returns structured cancellation
instructions in es-MX for known merchants, falling back to a generic
instruction when a merchant is not in the catalog.

Covered merchants (19):
- Netflix
- Spotify
- Disney+
- HBO Max
- Amazon Prime
- YouTube Premium
- Apple
- Google
- Microsoft 365
- Adobe
- Canva
- Dropbox
- Smart Fit
- Sports World
- Uber One
- Rappi Pro
- Telcel
- Totalplay
- Izzi
"""

from __future__ import annotations

from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml

__all__ = [
    "DATA_PATH",
    "GENERIC_STEP",
    "CancelSteps",
    "list_merchants",
    "load_catalog",
    "lookup",
]

DATA_PATH = Path(__file__).resolve().parents[3] / "data" / "cancel_steps.yaml"

GENERIC_STEP = (
    "Entra a tu cuenta → Suscripción → Cancelar; "
    "si no hay opción, envía el correo generado"
)


@dataclass(frozen=True)
class CancelSteps:
    """Cancellation instructions for a merchant."""

    merchant: str
    email_contact: str = ""
    url_cancel: str = ""
    steps: list[str] = field(default_factory=list)
    notes: str = ""
    is_generic: bool = False


def _normalize(name: str) -> str:
    return " ".join(name.strip().lower().split())


@lru_cache(maxsize=1)
def _load_default_catalog() -> dict[str, CancelSteps]:
    return load_catalog(DATA_PATH)


def load_catalog(path: Path | None = None) -> dict[str, CancelSteps]:
    """Load the cancellation steps YAML into a dict keyed by canonical name."""
    target = path or DATA_PATH
    raw: Any = yaml.safe_load(target.read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        return {}

    catalog: dict[str, CancelSteps] = {}
    for merchant, entry in raw.items():
        if not isinstance(merchant, str) or not isinstance(entry, dict):
            continue
        steps_raw = entry.get("steps") or []
        steps = [str(s) for s in steps_raw]
        catalog[merchant] = CancelSteps(
            merchant=merchant,
            email_contact=str(entry.get("email_contact") or ""),
            url_cancel=str(entry.get("url_cancel") or ""),
            steps=steps,
            notes=str(entry.get("notes") or ""),
            is_generic=False,
        )
    return catalog


def list_merchants() -> list[str]:
    """Return the list of canonical merchants covered by the catalog."""
    return list(_load_default_catalog().keys())


def lookup(merchant: str) -> CancelSteps:
    """Return cancellation steps for ``merchant``, or a generic fallback."""
    catalog = _load_default_catalog()
    key = _normalize(merchant)
    if key:
        for name, entry in catalog.items():
            if _normalize(name) == key:
                return entry

    label = merchant.strip() or "Comercio"
    return CancelSteps(
        merchant=label,
        email_contact="",
        url_cancel="",
        steps=[GENERIC_STEP],
        notes="Si no encuentras la opción de baja en línea, usa el correo de cancelación generado.",
        is_generic=True,
    )
