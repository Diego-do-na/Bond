"""Build ``Action.payload`` for subscription cancellation emails.

Combines :func:`bond.actions.templates.render_cancel` and
:func:`bond.actions.steps.lookup` to produce the JSON-serializable ``payload``
dict stored on an :class:`bond.core.models.Action` of kind ``cancel_email``.

Exact ``Action.payload`` format (consumed by the frontend and ``executor``)::

    {
        "to": str,                 # Merchant email_contact if available, else user.email
        "to_is_user": bool,        # True when 'to' fell back to user.email (user forwards it)
        "subject": str,            # Formal es-MX cancellation subject
        "body_text": str,          # Plain-text es-MX body (may contain placeholders)
        "body_html": str,          # HTML es-MX body matching body_text
        "steps": list[str],        # Merchant-specific (or generic) cancellation steps in es-MX
        "url_cancel": str,         # Direct cancellation portal URL, or "" if none
        "notes": str,              # Extra es-MX notes from the steps catalog, or ""
        "missing_fields": list[str],  # Keys the user must complete before sending ("last4", "user_name", "email")
    }

Before calling ``bond.actions.sender.send``, the executor must verify
``missing_fields`` is empty and construct ``sender.Email`` explicitly from
``to``, ``subject``, ``body_text`` and ``body_html``.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Any

from bond.actions.steps import lookup
from bond.actions.templates import render_cancel
from bond.core.models import Leak

__all__ = ["UserProfile", "build_cancel"]


@dataclass(frozen=True)
class UserProfile:
    """User contact details used to address and sign action emails.

    ``last4`` is optional and must never be inferred from redacted statements;
    when omitted, templates keep ``[ÚLTIMOS 4 DÍGITOS]`` and flag ``"last4"``
    in ``missing_fields``.
    """

    name: str
    email: str
    last4: str | None = None


def build_cancel(
    leak: Leak,
    user: UserProfile,
    *,
    effective_date: date | None = None,
    reference: str | None = None,
) -> dict[str, Any]:
    """Build the ``Action.payload`` dict to cancel the subscription in ``leak``.

    Args:
        leak: Detected leak (e.g. ``ghost_subscription`` or ``price_increase``).
        user: User profile providing name, email, and optional card ``last4``.
        effective_date: Requested cancellation date; defaults to today.
        reference: Optional customer/account reference; falls back to
            ``leak.details.get("reference")`` when present.

    Returns:
        JSON-serializable ``dict`` with keys ``to``, ``to_is_user``,
        ``subject``, ``body_text``, ``body_html``, ``steps``, ``url_cancel``,
        ``notes``, and ``missing_fields``.
    """
    eff_date = effective_date or date.today()
    ref = _resolve_reference(leak, reference)

    email = render_cancel(
        merchant=leak.merchant,
        user_name=user.name,
        last4=user.last4,
        effective_date=eff_date,
        reference=ref,
    )
    cancel_steps = lookup(leak.merchant)

    contact = cancel_steps.email_contact.strip()
    if contact:
        to = contact
        to_is_user = False
    else:
        to = user.email.strip()
        to_is_user = True

    missing_fields = list(email.missing_fields)
    if not to and "email" not in missing_fields:
        missing_fields.append("email")

    return {
        "to": to,
        "to_is_user": to_is_user,
        "subject": email.subject,
        "body_text": email.body_text,
        "body_html": email.body_html,
        "steps": list(cancel_steps.steps),
        "url_cancel": cancel_steps.url_cancel,
        "notes": cancel_steps.notes,
        "missing_fields": missing_fields,
    }


def _resolve_reference(leak: Leak, explicit: str | None) -> str | None:
    if explicit and explicit.strip():
        return explicit.strip()
    raw = leak.details.get("reference")
    if isinstance(raw, str) and raw.strip():
        return raw.strip()
    return None
