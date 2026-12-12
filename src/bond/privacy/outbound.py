"""Monitor de salida y modo avión.

`record` guarda en `outbound_log` cada envío a un servicio externo: solo el
número de caracteres y una vista previa de 120 caracteres ya tachada, nunca el
texto completo. `summary` agrega el registro. El modo avión vive en memoria
(`is_airplane` / `set_airplane`) y se persiste en `agent_config`.
"""
from __future__ import annotations

import logging
from datetime import datetime
from typing import Any

from sqlalchemy import func, select

from bond.core import storage
from bond.core.config import get_settings
from bond.privacy import verify as _verify
from bond.privacy.regex_redact import redact

logger = logging.getLogger(__name__)

PREVIEW_CHARS = 120
AIRPLANE_KEY = "_airplane"

_airplane: bool | None = None  # None = aún no decidido en este proceso


def _preview(text: str) -> str:
    """Primeros caracteres, tachados con regex y forzados por `verify`."""
    redacted, _ = redact(text[: PREVIEW_CHARS * 2])
    return _verify.enforce(redacted[:PREVIEW_CHARS])


def record(agent: str, destination: str, text: str) -> None:
    """Registra una salida. Guarda `len(text)` y una vista previa tachada de 120."""
    from bond.product.tables import OutboundLogRow

    row = OutboundLogRow(
        agent=agent, destination=destination, chars=len(text), redacted=True, preview=_preview(text)
    )
    try:
        with storage._transaction() as session:
            session.add(row)
    except Exception as exc:  # el registro nunca debe tumbar la llamada
        logger.warning("outbound: no se pudo registrar la salida (%s)", type(exc).__name__)


def entries(limit: int = 100) -> list[dict[str, Any]]:
    """Salidas más recientes primero."""
    from bond.product.tables import OutboundLogRow

    with storage._transaction() as session:
        rows = session.scalars(
            select(OutboundLogRow).order_by(OutboundLogRow.ts.desc(), OutboundLogRow.id.desc()).limit(limit)
        ).all()
        return [
            {"ts": r.ts, "agent": r.agent, "destination": r.destination, "chars": r.chars,
             "redacted": True, "preview": r.preview}
            for r in rows
        ]


def summary() -> dict[str, Any]:
    """Conteos del registro y datos personales detectados en las vistas previas."""
    from bond.product.tables import OutboundLogRow

    with storage._transaction() as session:
        count, chars, last = session.execute(
            select(func.count(OutboundLogRow.id), func.coalesce(func.sum(OutboundLogRow.chars), 0),
                   func.max(OutboundLogRow.ts))
        ).one()
        previews = session.scalars(select(OutboundLogRow.preview)).all()
    leaked = sum(1 for p in previews if not _verify.verify(p)[0])
    return {
        "outbound_count": int(count),
        "outbound_chars": int(chars),
        "last_outbound_at": last if isinstance(last, datetime) else None,
        "pii_leaked": leaked,
    }


# --- modo avión --------------------------------------------------------------


def _load_persisted() -> bool | None:
    if storage._engine is None:
        return None
    from bond.product.tables import AgentConfigRow

    try:
        with storage._transaction() as session:
            row = session.get(AgentConfigRow, AIRPLANE_KEY)
            return bool(row.paused) if row is not None else None
    except Exception:
        return None


def is_airplane() -> bool:
    """True con toggle en runtime, `BOND_AIRPLANE=1` o valor guardado."""
    global _airplane
    if _airplane is None:
        stored = _load_persisted()
        if stored is None:
            return get_settings().bond_airplane
        _airplane = stored
    return _airplane


def set_airplane(on: bool, *, persist: bool = True) -> bool:
    """Activa o desactiva el modo avión en memoria y en `agent_config`."""
    global _airplane
    from bond.product.tables import AgentConfigRow

    _airplane = bool(on)
    if not persist:
        return _airplane
    with storage._transaction() as session:
        row = session.get(AgentConfigRow, AIRPLANE_KEY)
        if row is None:
            session.add(AgentConfigRow(agent_id=AIRPLANE_KEY, paused=_airplane, budget_tokens=0, used_tokens=0))
        else:
            row.paused = _airplane
    return _airplane


def reset_airplane_cache() -> None:
    """Olvida el valor en memoria (tests)."""
    global _airplane
    _airplane = None
