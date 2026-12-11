"""Envío de correos de Bond: `dry` (archivo .eml), SMTP o Resend (SPEC 5.4).

Uso:
    from bond.actions.sender import Email, send
    result = send(Email(to="bajas@proveedor.com", subject="Solicitud de cancelación",
                        body_text="Hola, ..."))
    if not result.ok: print(result.error)

`send` nunca lanza excepción por fallas de red, configuración o lista blanca:
devuelve `SendResult(ok=False, error=...)`. Nunca registra el cuerpo del correo
(ni el texto ni el HTML); los logs solo llevan proveedor, dominio y message_id.

Proveedor (`EMAIL_PROVIDER`):
- `dry` (default): no sale nada a la red. Escribe `outbox/{timestamp}_{slug}.eml`
  en el directorio de trabajo, en formato RFC 822 (`email.message.EmailMessage`),
  y devuelve el `Message-ID` escrito en el archivo.
- `smtp`: `smtplib.SMTP(SMTP_HOST, SMTP_PORT)` + STARTTLS + login con
  `SMTP_USER`/`SMTP_PASSWORD`; remitente `SMTP_FROM` (o `SMTP_USER` si falta).
- `resend`: `POST https://api.resend.com/emails` con `RESEND_API_KEY`;
  remitente `SMTP_FROM` (debe ser de un dominio verificado en Resend).
Todas las conexiones usan timeout de 15 s.

Gmail con contraseña de aplicación:
1. Activa la verificación en dos pasos en tu cuenta de Google.
2. Ve a https://myaccount.google.com/apppasswords, crea una contraseña de
   aplicación (p. ej. "Bond") y copia los 16 caracteres (sin espacios).
3. En `.env` (nunca se sube al repo):
       EMAIL_PROVIDER=smtp
       SMTP_HOST=smtp.gmail.com
       SMTP_PORT=587
       SMTP_USER=tu.cuenta@gmail.com
       SMTP_PASSWORD=<contraseña de aplicación>
       SMTP_FROM=tu.cuenta@gmail.com
   Tu contraseña normal de Google no funciona: debe ser la de aplicación.

Resend:
1. Crea una cuenta en https://resend.com y verifica tu dominio (registros DNS),
   o usa `onboarding@resend.dev` solo para pruebas a tu propio correo.
2. Crea una API key en el panel (permiso "Sending access").
3. En `.env`:
       EMAIL_PROVIDER=resend
       RESEND_API_KEY=re_...
       SMTP_FROM=bond@tu-dominio.com

Lista blanca (`EMAIL_ALLOWLIST`):
- Dominios separados por comas, p. ej. `EMAIL_ALLOWLIST=example.com, equipo-bond.test`.
- Se compara el dominio del destinatario (sin mayúsculas). Se acepta el dominio
  exacto y sus subdominios (`example.com` permite `soporte.example.com`).
- Si el dominio no está en la lista ⇒ `ok=False`, no se escribe ni envía nada.
- Si la lista está vacía: con `smtp` o `resend` se rechaza todo (nada sale a la
  red por accidente); con `dry` se acepta cualquier destinatario, pues solo se
  escribe un archivo local.
"""
from __future__ import annotations

import logging
import re
import smtplib
import unicodedata
from dataclasses import dataclass
from datetime import datetime, timezone
from email.message import EmailMessage
from email.utils import make_msgid
from pathlib import Path

import httpx

from bond.core.config import Settings, get_settings

logger = logging.getLogger(__name__)

TIMEOUT_SECONDS = 15
OUTBOX_DIR = Path("outbox")
RESEND_URL = "https://api.resend.com/emails"
_EMAIL_RE = re.compile(r"^[^@\s]+@([A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+)$")


@dataclass(frozen=True)
class Email:
    to: str
    subject: str
    body_text: str
    body_html: str | None = None
    reply_to: str | None = None


@dataclass(frozen=True)
class SendResult:
    ok: bool
    provider: str
    message_id: str | None = None
    error: str | None = None


def _domain(address: str) -> str | None:
    """Dominio en minúsculas de una dirección válida, o None."""
    match = _EMAIL_RE.match(address.strip())
    return match.group(1).lower() if match else None


def _allowed(domain: str, allowlist: list[str]) -> bool:
    return any(domain == d or domain.endswith("." + d) for d in allowlist)


def _slug(text: str, max_len: int = 40) -> str:
    ascii_text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    slug = re.sub(r"[^a-z0-9]+", "-", ascii_text.lower()).strip("-")
    return slug[:max_len].rstrip("-") or "correo"


def _validate(email: Email, settings: Settings) -> str | None:
    """Mensaje de error en español, o None si el correo puede enviarse."""
    for value in (email.to, email.subject, email.reply_to or ""):
        if "\r" in value or "\n" in value:
            return "El destinatario, asunto o reply-to contiene saltos de línea."
    domain = _domain(email.to)
    if domain is None:
        return "La dirección del destinatario no es válida."
    if email.reply_to and _domain(email.reply_to) is None:
        return "La dirección de respuesta (reply-to) no es válida."
    allowlist = settings.email_allowlist
    if not allowlist:
        if settings.email_provider == "dry":
            return None
        return "EMAIL_ALLOWLIST está vacía: no se envían correos reales."
    if not _allowed(domain, allowlist):
        return f"El dominio {domain} no está en EMAIL_ALLOWLIST."
    return None


def _build_message(email: Email, sender: str) -> EmailMessage:
    msg = EmailMessage()
    msg["From"] = sender
    msg["To"] = email.to
    msg["Subject"] = email.subject
    if email.reply_to:
        msg["Reply-To"] = email.reply_to
    msg["Date"] = datetime.now(timezone.utc).strftime("%a, %d %b %Y %H:%M:%S +0000")
    sender_domain = _domain(sender) or "bond.local"
    msg["Message-ID"] = make_msgid(domain=sender_domain)
    msg.set_content(email.body_text)
    if email.body_html:
        msg.add_alternative(email.body_html, subtype="html")
    return msg


def _send_dry(email: Email, settings: Settings) -> SendResult:
    msg = _build_message(email, settings.smtp_from or "bond@bond.local")
    OUTBOX_DIR.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    path = OUTBOX_DIR / f"{stamp}_{_slug(email.subject)}.eml"
    path.write_bytes(msg.as_bytes())
    message_id = str(msg["Message-ID"])
    logger.info("email written provider=dry file=%s message_id=%s", path.name, message_id)
    return SendResult(ok=True, provider="dry", message_id=message_id)


def _send_smtp(email: Email, settings: Settings) -> SendResult:
    if not settings.smtp_host:
        return SendResult(ok=False, provider="smtp", error="Falta SMTP_HOST.")
    sender = settings.smtp_from or settings.smtp_user
    if not sender:
        return SendResult(ok=False, provider="smtp", error="Falta SMTP_FROM.")
    msg = _build_message(email, sender)
    try:
        with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=TIMEOUT_SECONDS) as smtp:
            smtp.starttls()
            if settings.smtp_user:
                smtp.login(settings.smtp_user, settings.smtp_password)
            smtp.send_message(msg)
    except (smtplib.SMTPException, OSError) as exc:
        logger.warning("smtp send failed: %s", type(exc).__name__)
        return SendResult(ok=False, provider="smtp", error=f"Falló el envío SMTP ({type(exc).__name__}).")
    message_id = str(msg["Message-ID"])
    logger.info("email sent provider=smtp message_id=%s", message_id)
    return SendResult(ok=True, provider="smtp", message_id=message_id)


def _send_resend(email: Email, settings: Settings) -> SendResult:
    if not settings.resend_api_key:
        return SendResult(ok=False, provider="resend", error="Falta RESEND_API_KEY.")
    if not settings.smtp_from:
        return SendResult(ok=False, provider="resend", error="Falta SMTP_FROM (remitente).")
    payload: dict = {
        "from": settings.smtp_from,
        "to": [email.to],
        "subject": email.subject,
        "text": email.body_text,
    }
    if email.body_html:
        payload["html"] = email.body_html
    if email.reply_to:
        payload["reply_to"] = email.reply_to
    try:
        response = httpx.post(
            RESEND_URL,
            json=payload,
            headers={"Authorization": f"Bearer {settings.resend_api_key}"},
            timeout=TIMEOUT_SECONDS,
        )
    except httpx.HTTPError as exc:
        logger.warning("resend send failed: %s", type(exc).__name__)
        return SendResult(ok=False, provider="resend", error=f"Falló la conexión con Resend ({type(exc).__name__}).")
    if response.status_code >= 400:
        logger.warning("resend rejected email status=%s", response.status_code)
        return SendResult(ok=False, provider="resend", error=f"Resend rechazó el correo (HTTP {response.status_code}).")
    try:
        message_id = response.json().get("id")
    except ValueError:
        message_id = None
    logger.info("email sent provider=resend message_id=%s", message_id)
    return SendResult(ok=True, provider="resend", message_id=message_id)


_PROVIDERS = {"dry": _send_dry, "smtp": _send_smtp, "resend": _send_resend}


def send(email: Email, settings: Settings | None = None) -> SendResult:
    """Envía `email` con el proveedor de `EMAIL_PROVIDER`, tras validar la lista blanca."""
    settings = settings or get_settings()
    provider = settings.email_provider
    error = _validate(email, settings)
    if error:
        logger.info("email rejected provider=%s reason=validation", provider)
        return SendResult(ok=False, provider=provider, error=error)
    handler = _PROVIDERS.get(provider)
    if handler is None:
        return SendResult(ok=False, provider=provider, error=f"Proveedor desconocido: {provider}.")
    return handler(email, settings)
