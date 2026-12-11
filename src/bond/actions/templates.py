"""Formal es-MX e-mail templates: subscription cancellation and charge claim.

Both renderers build the message once as a list of blocks (paragraphs and
bullet lists) and produce ``body_text`` and ``body_html`` from the same
blocks, so both versions always say the same thing.

Sensitive data: the only account data a message may carry is the last 4
digits of the card/account. They are never inferred from statements (those
are already redacted): when the caller does not have them, the body keeps the
placeholder ``[ÚLTIMOS 4 DÍGITOS]`` and ``Email.missing_fields`` lists
``"last4"`` so the UI asks the user before sending. The same goes for the
user's name in claims (``[TU NOMBRE]`` / ``"user_name"``).
"""

from __future__ import annotations

import html
import re
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal

__all__ = [
    "LAST4_PLACEHOLDER",
    "NAME_PLACEHOLDER",
    "Email",
    "render_cancel",
    "render_claim",
]

LAST4_PLACEHOLDER = "[ÚLTIMOS 4 DÍGITOS]"
NAME_PLACEHOLDER = "[TU NOMBRE]"

_MONTHS_ES = (
    "enero", "febrero", "marzo", "abril", "mayo", "junio",
    "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre",
)

# A block is a paragraph (str) or a bullet list (list[str]).
Block = str | list[str]


@dataclass
class Email:
    """A rendered message, ready to preview and, once complete, to send.

    ``to`` is left as ``None``: the recipient comes from the cancellation
    steps catalog or the user, not from the template. ``missing_fields``
    names the placeholders the user must fill in before sending.
    """

    subject: str
    body_text: str
    body_html: str
    to: str | None = None
    missing_fields: list[str] = field(default_factory=list)


def render_cancel(
    merchant: str,
    user_name: str,
    last4: str | None,
    effective_date: date,
    reference: str | None,
) -> Email:
    """Formal request to cancel a subscription with ``merchant``."""
    missing: list[str] = []
    name = _name_or_placeholder(user_name, missing)
    card = _last4_or_placeholder(last4, missing)

    blocks: list[Block] = [
        f"Estimado equipo de atención a clientes de {merchant}:",
        (
            f"Por medio del presente, yo, {name}, titular del servicio pagado con la tarjeta "
            f"con terminación {card}, solicito la cancelación definitiva de mi suscripción a "
            f"{merchant} y de cualquier cargo recurrente asociado a ella."
        ),
    ]
    details = [
        f"Titular: {name}",
        f"Tarjeta con terminación: {card}",
        f"Fecha efectiva de la cancelación: {_long_date(effective_date)}",
    ]
    if reference:
        details.append(f"Número de cliente o referencia: {reference.strip()}")
    blocks.append(details)
    blocks += [
        (
            f"Les pido que la cancelación surta efecto a más tardar el {_long_date(effective_date)} "
            "y que a partir de esa fecha no se realice ningún otro cargo a mi tarjeta."
        ),
        (
            "Asimismo, les solicito que me envíen una confirmación por escrito de la cancelación, "
            "con su número de folio, en respuesta a este correo."
        ),
        "Agradezco de antemano su atención.",
        f"Atentamente,\n{name}",
    ]
    return _email(f"Solicitud de cancelación de suscripción - {merchant}", blocks, missing)


def render_claim(
    merchant: str,
    charges: list[tuple[date, Decimal]],
    account_last4: str | None,
    reference: str | None,
    *,
    user_name: str | None = None,
) -> Email:
    """Formal claim asking ``merchant`` to reverse duplicated or improper charges.

    With 2+ charges the first one is treated as legitimate and the rest are
    claimed as duplicates; with a single charge the whole charge is claimed.
    """
    missing: list[str] = []
    name = _name_or_placeholder(user_name, missing)
    card = _last4_or_placeholder(account_last4, missing)
    rows = [(d, Decimal(a)) for d, a in charges]
    duplicated = len(rows) >= 2
    claimed_rows = rows[1:] if duplicated else rows
    claimed = sum((a for _, a in claimed_rows), Decimal(0))

    if duplicated:
        subject = f"Reclamo por cargo duplicado - {merchant}"
        intro = (
            f"Me dirijo a ustedes para presentar un reclamo por cargos duplicados de {merchant} "
            f"aplicados a mi tarjeta con terminación {card}."
        )
        request = (
            "Reconozco como válido solo uno de estos cargos. Solicito el reverso de los cargos "
            f"duplicados por un total de {_money(claimed)}."
        )
    else:
        subject = f"Reclamo por cargo no reconocido - {merchant}"
        intro = (
            f"Me dirijo a ustedes para presentar un reclamo por un cargo de {merchant} "
            f"aplicado a mi tarjeta con terminación {card} que no reconozco."
        )
        request = f"Solicito el reverso de este cargo por un total de {_money(claimed)}."

    blocks: list[Block] = [
        f"Estimado equipo de atención a clientes de {merchant}:",
        intro,
        "En mi estado de cuenta aparecen los siguientes cargos:",
        [f"{d.strftime('%d/%m/%Y')}: {_money(a)}" for d, a in rows] or ["(sin cargos)"],
    ]
    if reference:
        blocks.append(f"Referencia de la operación: {reference.strip()}")
    blocks += [
        request,
        (
            "Conforme a las disposiciones de la CONDUSEF, les pido que el reverso se aplique en un "
            "plazo no mayor a 10 días hábiles a partir de la recepción de este mensaje."
        ),
        (
            "Les solicito también que me confirmen por escrito la resolución de este reclamo, "
            "con su número de folio, en respuesta a este correo."
        ),
        "Agradezco de antemano su atención.",
        f"Atentamente,\n{name}",
    ]
    return _email(subject, blocks, missing)


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------

def _name_or_placeholder(name: str | None, missing: list[str]) -> str:
    cleaned = " ".join((name or "").split())
    if cleaned:
        return cleaned
    missing.append("user_name")
    return NAME_PLACEHOLDER


def _last4_or_placeholder(last4: str | None, missing: list[str]) -> str:
    """Only exactly 4 digits are accepted; anything else counts as missing.

    A longer number is never trimmed to its last 4: that would mean a full
    card number reached the template, which must not happen.
    """
    digits = re.sub(r"\D", "", last4 or "")
    if len(digits) == 4:
        return digits
    missing.append("last4")
    return LAST4_PLACEHOLDER


def _long_date(d: date) -> str:
    return f"{d.day} de {_MONTHS_ES[d.month - 1]} de {d.year}"


def _money(amount: Decimal) -> str:
    return f"${amount:,.2f} MXN"


def _email(subject: str, blocks: list[Block], missing: list[str]) -> Email:
    return Email(
        subject=subject,
        body_text=_to_text(blocks),
        body_html=_to_html(blocks),
        missing_fields=missing,
    )


def _to_text(blocks: list[Block]) -> str:
    parts = []
    for block in blocks:
        if isinstance(block, list):
            parts.append("\n".join(f"- {item}" for item in block))
        else:
            parts.append(block)
    return "\n\n".join(parts) + "\n"


def _to_html(blocks: list[Block]) -> str:
    parts = []
    for block in blocks:
        if isinstance(block, list):
            items = "".join(f"<li>{html.escape(item)}</li>" for item in block)
            parts.append(f"<ul>{items}</ul>")
        else:
            parts.append("<p>" + html.escape(block).replace("\n", "<br>") + "</p>")
    return "\n".join(parts)
