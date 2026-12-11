"""Ejecución confirmada de acciones (SPEC 5.5): confirmar → enviar → actualizar → publicar.

Uso (desde la API, una vez que el usuario confirmó en la pantalla):
    from bond.actions import executor
    from bond.core import storage
    from bond.core.events import get_bus

    token = executor.make_token(action.id)          # se entrega a la UI con la propuesta
    action = await executor.confirm_and_execute(action.id, token,
                                                bus=get_bus(), store=storage)

Token: HMAC-SHA256 (hex) de `action_id` con `BOND_SECRET`. Si `BOND_SECRET` falta y
`EMAIL_PROVIDER == "dry"`, se usa el secreto `"dev"`; con `smtp`/`resend` sin
`BOND_SECRET` se lanza `RuntimeError` (no se ejecuta nada real con un secreto conocido).

Máquina de estados de `Action.status`:

    proposed ──confirm──┬── cancel_email / claim_email ──send ok──▶ sent      (terminal)
        │               │                              └─send falla─▶ failed    (terminal)
        │               ├── replace_with_miniapp ──────────────────▶ confirmed
        │               └── ignore ────────────────────────────────▶ skipped   (terminal)
    confirmed ──confirm──▶ (mismo ramal que proposed)

- Solo se acepta confirmar desde `proposed` o `confirmed`; cualquier otro estado
  (`sent`, `failed`, `skipped`) ⇒ `ValueError` y no se reenvía nada. Así, un
  segundo confirm de un correo ya enviado nunca lo duplica.
- `confirmed` es el estado de una mini-app aprobada: `result == {"next": "publish"}`
  y la publica `replace.publish` desde la API (que luego la deja en `sent`/`failed`).
  Un correo solo queda en `confirmed` si el proceso murió a media ejecución; un
  nuevo confirm lo reintenta.
- `failed` también cubre payloads incompletos (`missing_fields` no vacío): no se
  intenta el envío y `result["missing_fields"]` dice qué falta.

Cada ejecución publica un `AgentEvent(agent="negotiator")` en el bus y lo guarda
con `store.append_event`: `type="tool_result"` si salió bien, `"error"` si falló.
Ni los eventos ni los logs llevan el cuerpo del correo ni la dirección completa
del destinatario (solo su dominio).
"""
from __future__ import annotations

import asyncio
import hashlib
import hmac
import logging
import os
from datetime import datetime, timezone
from types import ModuleType
from typing import Any

from bond.actions import sender
from bond.core.config import get_settings
from bond.core.events import EventBus
from bond.core.models import Action, ActionKind, AgentEvent

logger = logging.getLogger(__name__)

DEV_SECRET = "dev"
CONFIRMABLE = frozenset({"proposed", "confirmed"})

# ids que se están ejecutando en este proceso: evita doble envío por confirms simultáneos
_in_flight: set[str] = set()


def _secret() -> bytes:
    secret = os.environ.get("BOND_SECRET", "").strip()
    if secret:
        return secret.encode()
    if get_settings().email_provider == "dry":
        return DEV_SECRET.encode()
    raise RuntimeError("Falta BOND_SECRET: es obligatorio cuando EMAIL_PROVIDER no es 'dry'.")


def make_token(action_id: str) -> str:
    """Token de confirmación de `action_id`: HMAC-SHA256 hex con `BOND_SECRET` (o 'dev' en dry)."""
    return hmac.new(_secret(), action_id.encode(), hashlib.sha256).hexdigest()


def verify_token(action_id: str, token: str) -> bool:
    """True si `token` es el de `make_token(action_id)` (comparación en tiempo constante)."""
    if not isinstance(token, str) or not token:
        return False
    return hmac.compare_digest(make_token(action_id), token)


def _run_id(store: ModuleType, action_id: str) -> str:
    """run_id de la acción (no viene en el modelo `Action`, sí en la fila de storage)."""
    with store.SessionLocal() as session:
        row = session.get(store.ActionRow, action_id)
        return row.run_id if row is not None else ""


def _domain(address: str) -> str | None:
    return address.rsplit("@", 1)[1].lower() if "@" in address else None


async def _send_email(action: Action) -> tuple[str, dict[str, Any]]:
    """Envía el correo de `action.payload`. Devuelve (status, result)."""
    payload = action.payload
    missing = list(payload.get("missing_fields") or [])
    if missing:
        return "failed", {
            "ok": False,
            "error": "Faltan datos para enviar el correo: " + ", ".join(missing) + ".",
            "missing_fields": missing,
        }
    to = str(payload.get("to") or "")
    email = sender.Email(
        to=to,
        subject=str(payload.get("subject") or ""),
        body_text=str(payload.get("body_text") or ""),
        body_html=payload.get("body_html") or None,
        reply_to=payload.get("reply_to") or None,
    )
    # send es bloqueante (SMTP/HTTP): fuera del event loop
    outcome = await asyncio.to_thread(sender.send, email)
    result: dict[str, Any] = {
        "ok": outcome.ok,
        "provider": outcome.provider,
        "message_id": outcome.message_id,
        "to_domain": _domain(to),
        "to_is_user": bool(payload.get("to_is_user", False)),
    }
    if not outcome.ok:
        result["error"] = outcome.error
    return ("sent" if outcome.ok else "failed"), result


def _event_message(action: Action) -> str:
    if action.status == "sent":
        return "Correo enviado."
    if action.status == "failed":
        error = (action.result or {}).get("error")
        return f"No se pudo enviar el correo. {error}" if error else "No se pudo enviar el correo."
    if action.status == "confirmed":
        return "Mini-app confirmada; pendiente de publicar."
    return "Fuga marcada como ignorada."


async def confirm_and_execute(
    action_id: str, token: str, *, bus: EventBus, store: ModuleType
) -> Action:
    """Confirma y ejecuta la acción `action_id`; devuelve la `Action` actualizada.

    `store` es el módulo `bond.core.storage` (o uno con la misma interfaz).
    Errores: token inválido ⇒ `ValueError`; acción inexistente ⇒ `KeyError`;
    estado fuera de {proposed, confirmed} ⇒ `ValueError` (sin reenviar);
    ejecución simultánea del mismo id ⇒ `ValueError`.
    Un fallo de envío no lanza: deja `status="failed"` con `result["error"]`.
    """
    if not verify_token(action_id, token):
        raise ValueError("Token de confirmación inválido.")
    if action_id in _in_flight:
        raise ValueError("La acción ya se está ejecutando.")
    _in_flight.add(action_id)
    try:
        action = store.load_action(action_id)
        if action is None:
            raise KeyError(action_id)
        if action.status not in CONFIRMABLE:
            raise ValueError(f"La acción ya no se puede confirmar (estado: {action.status}).")

        now = datetime.now(timezone.utc)
        if action.kind in (ActionKind.cancel_email, ActionKind.claim_email):
            status, result = await _send_email(action)
            executed_at: datetime | None = now
        elif action.kind == ActionKind.replace_with_miniapp:
            status, result, executed_at = "confirmed", {"next": "publish"}, None
        else:  # ActionKind.ignore
            status, result, executed_at = "skipped", {"ok": True}, now

        action = action.model_copy(
            update={"status": status, "result": result, "executed_at": executed_at}
        )
        store.update_action(action)
        logger.info("action %s (%s) -> %s", action.id, action.kind.value, status)

        data: dict[str, Any] = {
            "action_id": action.id,
            "leak_id": action.leak_id,
            "kind": action.kind.value,
            "status": action.status,
        }
        for key in ("provider", "message_id", "error", "missing_fields", "next"):
            if key in result and result[key] is not None:
                data[key] = result[key]
        event = AgentEvent(
            run_id=_run_id(store, action.id),
            ts=now,
            agent="negotiator",
            type="error" if status == "failed" else "tool_result",
            message=_event_message(action),
            data=data,
        )
        if hasattr(store, "append_event"):
            store.append_event(event)
        await bus.publish(event)
        return action
    finally:
        _in_flight.discard(action_id)
