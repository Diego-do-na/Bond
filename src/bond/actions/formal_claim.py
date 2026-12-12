"""Formal complaint templates (UNE bank unit & PROFECO) — strictly dry-only.

Generates formal Mexican Spanish complaint drafts for duplicate charges
(``duplicate_charge``) and unrecognized/avoidable bank fees (``avoidable_fee``):

* **UNE (Unidad Especializada de Atención a Usuarios)** of the user's bank,
  with reference to CONDUSEF.
* **PROFECO (Procuraduría Federal del Consumidor / Concilianet)** for
  improper or duplicate merchant charges.

Both templates are rendered from ``Leak`` metadata and the user's profile
(merchant, charge dates, amounts, card last 4 digits, user name, and optional
bank name / operation reference). Missing profile fields keep explicit
placeholders (``[TU NOMBRE]``, ``[ÚLTIMOS 4 DÍGITOS]``) and are listed in
``missing_fields``; full card numbers are never truncated or echoed.

Output is written as a local Markdown file under ``outbox/formal/``. Formal
claims are **never** sent by e-mail and carry no recipient (``to`` is never
present in the payload).
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any, NoReturn

from bond.actions.cancel_email import UserProfile
from bond.actions.templates import (
    LAST4_PLACEHOLDER,
    NAME_PLACEHOLDER,
    _last4_or_placeholder,
    _long_date,
    _money,
    _name_or_placeholder,
)
from bond.agents.narrate import money as narrate_money
from bond.core.models import Leak, LeakKind, Transaction

__all__ = [
    "BANK_PLACEHOLDER",
    "FORMAL_CLAIM_KIND",
    "FORMAL_CLAIM_LEAK_KINDS",
    "FORMAL_OUTBOX_DIR",
    "LEGAL_DISCLAIMER_ES",
    "FormalClaimDocument",
    "build_formal_claim",
    "explain_formal_claim",
    "is_eligible",
    "reject_send",
    "render_formal_markdown",
    "render_profeco_claim",
    "render_une_claim",
    "write_formal_markdown",
]

FORMAL_CLAIM_KIND = "formal_claim"
FORMAL_OUTBOX_DIR = Path("outbox") / "formal"
FORMAL_CLAIM_LEAK_KINDS: frozenset[LeakKind] = frozenset(
    {LeakKind.duplicate_charge, LeakKind.avoidable_fee}
)

BANK_PLACEHOLDER = "[NOMBRE DE TU BANCO]"

LEGAL_DISCLAIMER_ES = (
    "Aviso: este documento es un borrador informativo generado localmente por Bond "
    "para facilitar tu gestión. No constituye asesoría legal ni sustituye la "
    "orientación de un abogado o de la autoridad competente. Bond nunca envía "
    "reclamos formales por ti."
)

_FILING_STEPS_ES: tuple[str, ...] = (
    "Verifica y completa cualquier marcador pendiente ([TU NOMBRE], [ÚLTIMOS 4 DÍGITOS], [NOMBRE DE TU BANCO]).",
    "Adjunta copia de tu estado de cuenta donde aparezcan los cargos y, si aplica, tu identificación oficial.",
    "Presenta el escrito de UNE en el portal o correo oficial de aclaraciones de tu banco y conserva el número de folio.",
    "Si no obtienes respuesta favorable, puedes presentar el escrito de PROFECO en Concilianet o acudir a CONDUSEF según corresponda.",
)


@dataclass(frozen=True)
class FormalClaimDocument:
    """Rendered dry-only formal claim bundle (UNE + PROFECO + Markdown)."""

    leak_id: str
    merchant: str
    une_text: str
    profeco_text: str
    markdown: str
    markdown_path: Path | None = None
    missing_fields: list[str] = field(default_factory=list)
    disclaimer: str = LEGAL_DISCLAIMER_ES
    kind: str = FORMAL_CLAIM_KIND
    dry_only: bool = True
    sendable: bool = False


def is_eligible(leak: Leak) -> bool:
    """Return True when ``leak`` warrants a secondary formal claim draft."""
    return leak.kind in FORMAL_CLAIM_LEAK_KINDS


def reject_send(*_args: Any, **_kwargs: Any) -> NoReturn:
    """Explicit guard: formal claims have no send path and can never be emailed."""
    raise ValueError(
        "Los reclamos formales son borradores locales (solo dry) y nunca se envían por correo."
    )


def explain_formal_claim(leak: Leak) -> dict[str, Any]:
    """Return a 3-level ``Explain`` dict for proposing a formal claim draft."""
    monthly = narrate_money(leak.monthly_amount)
    annual = narrate_money(leak.annual_amount)
    merchant = leak.merchant

    if leak.kind == LeakKind.duplicate_charge:
        short = (
            f"Dejé listo un borrador de reclamo formal (UNE y PROFECO) por el cargo "
            f"duplicado de {merchant} ({monthly}); es solo local y nunca se envía."
        )
        detail = (
            f"Además del correo de aclaración, preparé los escritos formales ante la UNE "
            f"de tu banco y ante PROFECO por el cargo repetido de {monthly} en {merchant}. "
            "Se guardan como archivo local en outbox/formal/ para que tú decidas si presentarlos."
        )
        rule_id = "formal_claim.duplicate_charge"
    else:
        fee_label = merchant.split(": ")[-1]
        short = (
            f"Dejé listo un borrador de reclamo formal (UNE y PROFECO) por la comisión "
            f"de {fee_label} ({annual} al año); es solo local y nunca se envía."
        )
        detail = (
            f"Preparé los escritos formales ante la UNE de tu banco y ante PROFECO por "
            f"la comisión ({fee_label}) que suma {annual} al año. "
            "Se guardan como archivo local en outbox/formal/ para que revises y presentes manualmente."
        )
        rule_id = "formal_claim.avoidable_fee"

    return {
        "short": short,
        "detail": detail,
        "method": (
            "Para cargos duplicados y comisiones bancarias genero borradores locales "
            "(UNE y PROFECO) en outbox/formal/ sin destinatario ni ruta de envío."
        ),
        "trace": [
            {
                "step": 1,
                "tool": "formal_claim.build",
                "input": {
                    "leak_id": leak.id,
                    "kind": leak.kind.value,
                    "rule": rule_id,
                    "dry_only": True,
                },
                "output_summary": "borrador UNE y PROFECO generado localmente",
                "ms": 0,
            }
        ],
    }


def render_une_claim(
    merchant: str,
    charges: Sequence[tuple[date, Decimal]],
    account_last4: str | None,
    reference: str | None = None,
    *,
    user_name: str | None = None,
    bank_name: str | None = None,
    leak_kind: LeakKind = LeakKind.duplicate_charge,
    issue_date: date | None = None,
) -> tuple[str, list[str]]:
    """Render a formal es-MX complaint addressed to the bank's UNE."""
    missing: list[str] = []
    name = _name_or_placeholder(user_name, missing)
    card = _last4_or_placeholder(account_last4, missing)
    bank = _bank_or_placeholder(bank_name)
    today = issue_date or date.today()
    rows = [(d, Decimal(a)) for d, a in charges]
    claimed = _claimed_total(rows, leak_kind)

    is_dup = leak_kind == LeakKind.duplicate_charge and len(rows) >= 2
    if is_dup:
        subject = f"Aclaración y queja formal por cargo duplicado — {merchant}"
        facts = (
            f"En mi estado de cuenta aparecen cargos duplicados del comercio {merchant} "
            f"aplicados a mi tarjeta con terminación {card}. Reconozco únicamente uno de "
            f"dichos cargos y no reconozco el cobro repetido por {_money(claimed)}."
        )
    elif leak_kind == LeakKind.avoidable_fee:
        subject = f"Queja formal por comisión no reconocida — {merchant}"
        facts = (
            f"En mi estado de cuenta aparece el cobro de comisión «{merchant}» aplicado a "
            f"mi cuenta/tarjeta con terminación {card}, por un total reclamado de "
            f"{_money(claimed)}, el cual no reconozco o considero improcedente conforme a "
            "las condiciones contratadas."
        )
    else:
        subject = f"Queja formal por cargo no reconocido — {merchant}"
        facts = (
            f"En mi estado de cuenta aparece un cargo de {merchant} aplicado a mi tarjeta "
            f"con terminación {card} por {_money(claimed)}, el cual no reconozco."
        )

    charge_lines = [f"- {d.strftime('%d/%m/%Y')}: {_money(a)}" for d, a in rows] or [
        "- (Adjuntar relación de cargos del estado de cuenta)"
    ]

    blocks: list[str] = [
        f"Fecha: {_long_date(today)}",
        f"A la Unidad Especializada de Atención a Usuarios (UNE) de {bank}",
        f"Asunto: {subject}",
        "PRESENTE.",
        (
            f"Yo, {name}, titular de la cuenta/tarjeta con terminación {card}, acudo ante "
            "esta Unidad Especializada para presentar una queja y solicitud formal de "
            "aclaración en los términos siguientes:"
        ),
        f"1. HECHOS\n{facts}",
        "2. CARGOS OBJETO DE RECLAMACIÓN\n" + "\n".join(charge_lines),
    ]
    if reference:
        blocks.append(f"Referencia de operación / folio interno: {reference.strip()}")
    blocks += [
        (
            "3. PETICIÓN\n"
            f"Solicito el reverso y bonificación de {_money(claimed)}, así como la "
            "cancelación de cualquier interés o comisión accesoria derivada de este cobro. "
            "Pido que se me proporcione número de folio y resolución por escrito dentro "
            "de los plazos previstos por las disposiciones aplicables y la CONDUSEF."
        ),
        (
            "4. DOCUMENTOS QUE SE ADJUNTAN\n"
            "- Copia del estado de cuenta donde constan los cargos señalados.\n"
            "- Copia de identificación oficial vigente."
        ),
        f"Atentamente,\n{name}\nTarjeta/cuenta terminación: {card}",
        LEGAL_DISCLAIMER_ES,
    ]
    return "\n\n".join(blocks) + "\n", missing


def render_profeco_claim(
    merchant: str,
    charges: Sequence[tuple[date, Decimal]],
    account_last4: str | None,
    reference: str | None = None,
    *,
    user_name: str | None = None,
    leak_kind: LeakKind = LeakKind.duplicate_charge,
    issue_date: date | None = None,
) -> tuple[str, list[str]]:
    """Render a formal es-MX complaint addressed to PROFECO / Concilianet."""
    missing: list[str] = []
    name = _name_or_placeholder(user_name, missing)
    card = _last4_or_placeholder(account_last4, missing)
    today = issue_date or date.today()
    rows = [(d, Decimal(a)) for d, a in charges]
    claimed = _claimed_total(rows, leak_kind)

    is_dup = leak_kind == LeakKind.duplicate_charge and len(rows) >= 2
    if is_dup:
        motive = "Cobro duplicado no reconocido"
        facts = (
            f"El proveedor {merchant} realizó cargos duplicados a mi tarjeta con "
            f"terminación {card}. Reconozco únicamente un cargo y reclamo la devolución "
            f"del cobro duplicado por {_money(claimed)}."
        )
    elif leak_kind == LeakKind.avoidable_fee:
        motive = "Comisión o cargo adicional no reconocido"
        facts = (
            f"Se registró el cobro de «{merchant}» en mi cuenta/tarjeta con terminación "
            f"{card} por un monto reclamado de {_money(claimed)}, sin que exista "
            "autorización clara o contraprestación justificada."
        )
    else:
        motive = "Cargo indebido o no reconocido"
        facts = (
            f"El proveedor {merchant} aplicó un cargo a mi tarjeta con terminación {card} "
            f"por {_money(claimed)} que no reconozco."
        )

    charge_lines = [f"- {d.strftime('%d/%m/%Y')}: {_money(a)}" for d, a in rows] or [
        "- (Adjuntar relación de cargos del estado de cuenta)"
    ]

    blocks: list[str] = [
        f"Fecha: {_long_date(today)}",
        "Procuraduría Federal del Consumidor (PROFECO) / Concilianet",
        f"Asunto: Queja contra {merchant} — {motive}",
        "PRESENTE.",
        (
            "1. DATOS DEL CONSUMIDOR\n"
            f"- Nombre: {name}\n"
            f"- Medio de pago: tarjeta con terminación {card}"
        ),
        (
            "2. DATOS DEL PROVEEDOR\n"
            f"- Proveedor / comercio: {merchant}\n"
            f"- Monto reclamado: {_money(claimed)}"
        ),
        f"3. RELACIÓN DE HECHOS\n{facts}",
        "4. CARGOS REGISTRADOS EN ESTADO DE CUENTA\n" + "\n".join(charge_lines),
    ]
    if reference:
        blocks.append(f"Referencia de operación: {reference.strip()}")
    blocks += [
        (
            "5. PETICIÓN\n"
            f"Con fundamento en la Ley Federal de Protección al Consumidor, solicito se "
            f"admita esta queja y se gestione la devolución o bonificación de {_money(claimed)} "
            "a mi favor, así como constancia escrita de la resolución."
        ),
        f"Atentamente,\n{name}",
        LEGAL_DISCLAIMER_ES,
    ]
    return "\n\n".join(blocks) + "\n", missing


def render_formal_markdown(
    *,
    leak: Leak,
    une_text: str,
    profeco_text: str,
    missing_fields: Sequence[str],
    issue_date: date | None = None,
) -> str:
    """Combine UNE and PROFECO drafts into a single local Markdown document."""
    today = issue_date or date.today()
    pending = ", ".join(missing_fields) if missing_fields else "ninguno"
    steps_md = "\n".join(f"{idx}. {step}" for idx, step in enumerate(_FILING_STEPS_ES, start=1))

    return (
        f"# Reclamo formal (borrador local) — {leak.merchant}\n\n"
        f"- **Fuga:** `{leak.id}` (`{leak.kind.value}`)\n"
        f"- **Fecha de generación:** {today.isoformat()}\n"
        f"- **Modo:** solo borrador local (`dry`), sin destinatario y sin envío automático\n"
        f"- **Datos pendientes por completar:** {pending}\n\n"
        f"> {LEGAL_DISCLAIMER_ES}\n\n"
        "---\n\n"
        "## 1. Queja ante la Unidad Especializada del Banco (UNE)\n\n"
        f"{une_text.strip()}\n\n"
        "---\n\n"
        "## 2. Queja ante PROFECO\n\n"
        f"{profeco_text.strip()}\n\n"
        "---\n\n"
        "## Cómo presentarlo\n\n"
        f"{steps_md}\n"
    )


def write_formal_markdown(
    markdown: str,
    *,
    merchant: str,
    leak_id: str,
    outbox_dir: Path | None = None,
) -> Path:
    """Write the formal claim Markdown file under ``outbox/formal/``."""
    target_dir = outbox_dir if outbox_dir is not None else FORMAL_OUTBOX_DIR
    target_dir.mkdir(parents=True, exist_ok=True)
    slug = _slug(merchant)
    safe_id = _slug(leak_id) or "fuga"
    path = target_dir / f"{slug}_{safe_id}.md"
    path.write_text(markdown, encoding="utf-8")
    return path


def build_formal_claim(
    leak: Leak,
    user: UserProfile | Mapping[str, Any] | None = None,
    *,
    transactions: Sequence[Transaction] | None = None,
    reference: str | None = None,
    bank_name: str | None = None,
    issue_date: date | None = None,
    write_file: bool = True,
    outbox_dir: Path | None = None,
) -> dict[str, Any]:
    """Build the dry-only formal claim payload (UNE + PROFECO) and optional ``.md`` file.

    Never populates a ``to`` field and never sends anything over the network.
    """
    user_name, last4, profile_bank = _unpack_user(user)
    resolved_bank = bank_name or profile_bank or _bank_from_leak(leak)
    charges = _extract_charges(leak, transactions=transactions)
    ref = _resolve_reference(leak, reference)
    today = issue_date or date.today()

    une_text, missing_une = render_une_claim(
        merchant=leak.merchant,
        charges=charges,
        account_last4=last4,
        reference=ref,
        user_name=user_name,
        bank_name=resolved_bank,
        leak_kind=leak.kind,
        issue_date=today,
    )
    profeco_text, missing_profeco = render_profeco_claim(
        merchant=leak.merchant,
        charges=charges,
        account_last4=last4,
        reference=ref,
        user_name=user_name,
        leak_kind=leak.kind,
        issue_date=today,
    )

    missing_fields = list(dict.fromkeys([*missing_une, *missing_profeco]))
    markdown = render_formal_markdown(
        leak=leak,
        une_text=une_text,
        profeco_text=profeco_text,
        missing_fields=missing_fields,
        issue_date=today,
    )

    md_path: Path | None = None
    if write_file:
        md_path = write_formal_markdown(
            markdown,
            merchant=leak.merchant,
            leak_id=leak.id,
            outbox_dir=outbox_dir,
        )

    explain = explain_formal_claim(leak)

    return {
        "kind": FORMAL_CLAIM_KIND,
        "dry_only": True,
        "sendable": False,
        "leak_id": leak.id,
        "merchant": leak.merchant,
        "authorities": ["UNE", "PROFECO"],
        "une_text": une_text,
        "profeco_text": profeco_text,
        "markdown": markdown,
        "markdown_path": str(md_path) if md_path is not None else None,
        "missing_fields": missing_fields,
        "disclaimer": LEGAL_DISCLAIMER_ES,
        "explain": explain,
    }


# --- helpers -----------------------------------------------------------------


def _unpack_user(
    user: UserProfile | Mapping[str, Any] | None,
) -> tuple[str | None, str | None, str | None]:
    if isinstance(user, UserProfile):
        return user.name, user.last4, None
    if isinstance(user, Mapping):
        name = user.get("name") or user.get("user_name")
        last4 = user.get("last4") or user.get("account_last4")
        bank = user.get("bank") or user.get("bank_name")
        return (
            str(name) if name is not None else None,
            str(last4) if last4 is not None else None,
            str(bank) if bank is not None else None,
        )
    return None, None, None


def _bank_from_leak(leak: Leak) -> str | None:
    raw = leak.details.get("bank") or leak.details.get("bank_name")
    if isinstance(raw, str) and raw.strip():
        return raw.strip()
    return None


def _bank_or_placeholder(bank_name: str | None) -> str:
    cleaned = " ".join((bank_name or "").split())
    return cleaned if cleaned else BANK_PLACEHOLDER


def _claimed_total(rows: Sequence[tuple[date, Decimal]], leak_kind: LeakKind) -> Decimal:
    if not rows:
        return Decimal("0.00")
    if leak_kind == LeakKind.duplicate_charge and len(rows) >= 2:
        return sum((amount for _, amount in rows[1:]), Decimal("0.00"))
    return sum((amount for _, amount in rows), Decimal("0.00"))


def _extract_charges(
    leak: Leak,
    *,
    transactions: Sequence[Transaction] | None = None,
) -> list[tuple[date, Decimal]]:
    if transactions and leak.evidence:
        evidence_set = set(leak.evidence)
        matched = sorted(
            (tx for tx in transactions if tx.id in evidence_set),
            key=lambda tx: (tx.date, tx.id),
        )
        if matched:
            return [(tx.date, Decimal(tx.amount)) for tx in matched]

    dates = _extract_dates(leak.details)
    raw_amounts = leak.details.get("amounts")
    if isinstance(raw_amounts, (list, tuple)) and len(raw_amounts) == len(dates):
        amounts = [Decimal(str(a)) for a in raw_amounts]
    else:
        default_amount = Decimal(leak.monthly_amount)
        amounts = [default_amount for _ in dates]
    return list(zip(dates, amounts, strict=True))


def _extract_dates(details: Mapping[str, Any]) -> list[date]:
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


def _slug(text: str) -> str:
    ascii_text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode("ascii")
    slug = re.sub(r"[^a-zA-Z0-9]+", "-", ascii_text).strip("-").lower()
    return (slug[:48] or "reclamo")
