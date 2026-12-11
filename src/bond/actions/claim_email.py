"""Build ``Action.payload`` for duplicate or improper charge claim emails.

Uses :func:`bond.actions.templates.render_claim` with the charge dates from
``leak.details["dates"]`` (falling back to ``leak.details["date"]`` or today)
and transaction references from ``leak.evidence``.

Claims are filed with the user's bank rather than emailed directly to the
merchant, so ``to`` is always ``user.email`` with ``to_is_user=True``: the user
receives the draft to forward to their bank or paste into the bank's portal.

Exact ``Action.payload`` format (consumed by the frontend and ``executor``)::

    {
        "to": str,                 # Always user.email (user forwards/pastes to bank)
        "to_is_user": bool,        # Always True for claims
        "subject": str,            # Formal es-MX claim subject
        "body_text": str,          # Plain-text es-MX body listing charges and CONDUSEF deadline
        "body_html": str,          # HTML es-MX body matching body_text
        "steps": list[str],        # es-MX instructions to submit the claim to the bank
        "missing_fields": list[str],  # Keys the user must complete before sending ("last4", "user_name", "email")
    }

Before calling ``bond.actions.sender.send``, the executor must verify
``missing_fields`` is empty and construct ``sender.Email`` explicitly from
``to``, ``subject``, ``body_text`` and ``body_html``.
"""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Any

from bond.actions.cancel_email import UserProfile
from bond.actions.templates import render_claim
from bond.core.models import Leak

__all__ = ["CLAIM_STEPS", "UserProfile", "build_claim"]

CLAIM_STEPS: tuple[str, ...] = (
    "Revisa que los últimos 4 dígitos de tu tarjeta y tu nombre estén completos en el correo.",
    "Reenvía este correo al área de aclaraciones de tu banco o pega el texto en su app o portal en línea.",
    "Guarda el número de folio de tu aclaración y da seguimiento en un plazo máximo de 10 días hábiles.",
)


def build_claim(
    leak: Leak,
    user: UserProfile,
    *,
    reference: str | None = None,
) -> dict[str, Any]:
    """Build the ``Action.payload`` dict to claim charges reported in ``leak``.

    Args:
        leak: Detected leak (typically ``duplicate_charge`` or ``avoidable_fee``).
            Reads charge dates from ``leak.details["dates"]`` (or ``"date"``)
            and uses ``leak.evidence`` as operation reference when no explicit
            ``reference`` is supplied.
        user: User profile providing name, email, and optional card ``last4``.
        reference: Optional operation reference; falls back to
            ``leak.details.get("reference")`` and then ``", ".join(leak.evidence)``.

    Returns:
        JSON-serializable ``dict`` with keys ``to``, ``to_is_user``,
        ``subject``, ``body_text``, ``body_html``, ``steps``, and
        ``missing_fields``.
    """
    charges = _extract_charges(leak)
    ref = _resolve_reference(leak, reference)

    email = render_claim(
        merchant=leak.merchant,
        charges=charges,
        account_last4=user.last4,
        reference=ref,
        user_name=user.name,
    )

    to = user.email.strip()
    missing_fields = list(email.missing_fields)
    if not to and "email" not in missing_fields:
        missing_fields.append("email")

    return {
        "to": to,
        "to_is_user": True,
        "subject": email.subject,
        "body_text": email.body_text,
        "body_html": email.body_html,
        "steps": list(CLAIM_STEPS),
        "missing_fields": missing_fields,
    }


def _extract_charges(leak: Leak) -> list[tuple[date, Decimal]]:
    dates = _extract_dates(leak.details)
    raw_amounts = leak.details.get("amounts")
    if isinstance(raw_amounts, (list, tuple)) and len(raw_amounts) == len(dates):
        amounts = [Decimal(str(a)) for a in raw_amounts]
    else:
        default_amount = Decimal(leak.monthly_amount)
        amounts = [default_amount for _ in dates]
    return list(zip(dates, amounts, strict=True))


def _extract_dates(details: dict[str, Any]) -> list[date]:
    raw_dates = details.get("dates")
    if isinstance(raw_dates, (list, tuple)) and raw_dates:
        parsed = [_parse_date(item) for item in raw_dates]
        valid = [d for d in parsed if d is not None]
        if valid:
            return valid

    for key in ("date", "since"):
        single = _parse_date(details.get(key))
        if single is not None:
            return [single]

    return [date.today()]


def _parse_date(value: Any) -> date | None:
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    if isinstance(value, str):
        text = value.strip()
        if not text:
            return None
        try:
            return date.fromisoformat(text[:10])
        except ValueError:
            return None
    return None


def _resolve_reference(leak: Leak, explicit: str | None) -> str | None:
    if explicit and explicit.strip():
        return explicit.strip()
    raw = leak.details.get("reference")
    if isinstance(raw, str) and raw.strip():
        return raw.strip()
    if leak.evidence:
        cleaned = [str(item).strip() for item in leak.evidence if str(item).strip()]
        if cleaned:
            return ", ".join(cleaned)
    return None
