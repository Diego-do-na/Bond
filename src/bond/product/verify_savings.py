"""Verified savings: close the loop when a cancelled charge really disappears (T097).

After every run, each leak in ``sent`` or ``resolved`` is checked against the
workspace history:

* The previous runs' last charge for the merchant sets the expected date of the
  next one (one month later). Matching is by normalized merchant, positive amounts.
* If the new period covers that date plus ``TOLERANCE_DAYS`` and no charge falls
  inside ``expected ± TOLERANCE_DAYS``, the saving is recorded in
  ``savings_verification`` and the leak moves to ``resolved_verified``.
* If a new charge shows up, a proposal "la baja no se aplicó" is created
  (kind ``upcoming_charge``, key ``cancel_failed:<leak>:<expected>``).

Local and deterministic; no network, no transaction descriptions are stored or logged.
"""
from __future__ import annotations

import calendar
import logging
import unicodedata
from datetime import UTC, date, datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal
from uuid import uuid4

from bond.core import storage
from bond.product import leak_state, workspace as ws

logger = logging.getLogger(__name__)

TOLERANCE_DAYS = 5
CHECKED_STATES = frozenset({"sent", "resolved"})
_CENTS = Decimal("0.01")
_MONTHS_ES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre",
              "octubre", "noviembre", "diciembre"]

__all__ = ["verify", "on_run_finished", "TOLERANCE_DAYS"]


def _fold(text: str | None) -> str:
    text = unicodedata.normalize("NFKD", (text or "").casefold())
    return "".join(c for c in text if not unicodedata.combining(c)).strip()


def _add_month(day: date) -> date:
    year, month = (day.year, day.month + 1) if day.month < 12 else (day.year + 1, 1)
    return date(year, month, min(day.day, calendar.monthrange(year, month)[1]))


def _fmt(value: Decimal) -> str:
    value = value.quantize(_CENTS, ROUND_HALF_UP)
    return f"${value:,.0f}" if value == value.to_integral_value() else f"${value:,.2f}"


def _name(merchant: str) -> str:
    from bond.agents.consultant_query import safe_label

    return safe_label(merchant)


def _baseline_end(run_id: str | None) -> date | None:
    """Latest transaction date of the done runs other than ``run_id``."""
    latest: date | None = None
    for run in ws._done_runs():
        if run.id == run_id:
            continue
        for tx in storage.load_transactions(run.id):
            if latest is None or tx.date > latest:
                latest = tx.date
    return latest


def _already_verified(leak_id: str) -> bool:
    from bond.product.tables import SavingsVerificationRow

    with storage._transaction() as session:
        return session.get(SavingsVerificationRow, leak_id) is not None


def _record(leak, period: str, run_id: str | None, evidence: list[str], message: str) -> None:
    from bond.product.tables import SavingsVerificationRow

    with storage._transaction() as session:
        session.add(SavingsVerificationRow(
            leak_id=leak.id, verified_period=period, run_id=run_id,
            annual_amount=leak.annual_amount, evidence=evidence,
        ))
    leak_state.set_status(leak.id, "resolved_verified", by="agent:verifier", note=message, run_id=run_id)


def _propose_failure(leak, expected: date, charge, now: datetime) -> bool:
    from bond.api.v2.schemas import Proposal
    from bond.product import proposals
    from bond.product.tables import ProposalRow

    key = f"cancel_failed:{leak.id}:{expected.isoformat()}"
    if key in proposals._blocked_keys(now):
        return False
    name = _name(leak.merchant)
    proposal = Proposal(
        id=f"pr-{uuid4().hex[:10]}", kind="upcoming_charge",
        title=f"La baja de {name} no se aplicó",
        body=f"Te cobraron {_fmt(charge.amount)} el {charge.date.day} de {_MONTHS_ES[charge.date.month - 1]}. "
             "Vuelve a pedir la cancelación o reclama el cargo.",
        cta="Ver la fuga",
        payload={"leak_id": leak.id, "reason": "cancel_failed", "date": charge.date.isoformat(),
                 "amount": f"{charge.amount.quantize(_CENTS, ROUND_HALF_UP):.2f}",
                 "route": f"#/fugas/{leak.id}"},
        created_at=now,
    )
    with storage._transaction() as session:
        session.add(ProposalRow(id=proposal.id, kind=proposal.kind, key=key, status="open",
                                json=proposal.model_dump_json()))
    return True


def verify(run_id: str | None = None, *, now: datetime | None = None) -> dict[str, list[str]]:
    """Check sent/resolved leaks; returns ``{"verified": [leak ids], "failed": [leak ids]}``."""
    now = now or datetime.now(UTC)
    out: dict[str, list[str]] = {"verified": [], "failed": []}
    txs = ws.transactions()
    baseline = _baseline_end(run_id)
    if not txs or baseline is None:
        return out
    period_end = txs[-1].date
    charges: dict[str, list] = {}
    for tx in txs:
        if tx.amount > 0 and tx.merchant:
            charges.setdefault(_fold(tx.merchant), []).append(tx)
    tol = timedelta(days=TOLERANCE_DAYS)
    for leak, status in ws.leaks():
        if status not in CHECKED_STATES or not leak.merchant or leak.monthly_amount <= 0:
            continue
        try:
            if _already_verified(leak.id):
                continue
            history = charges.get(_fold(leak.merchant), [])
            before = [t for t in history if t.date <= baseline]
            if not before:
                continue
            last = before[-1]
            expected = _add_month(last.date)
            after = [t for t in history if t.date > baseline]
            if after:
                near = [t for t in after if abs(t.date - expected) <= tol] or after
                if _propose_failure(leak, expected, near[0], now):
                    out["failed"].append(leak.id)
                continue
            if period_end < expected + tol:
                continue  # the new period does not cover the expected date yet
            month = _MONTHS_ES[expected.month - 1]
            message = (f"{_name(leak.merchant)} no te cobró en {month}: "
                       f"ahorro confirmado de {_fmt(leak.annual_amount)} al año")
            _record(leak, f"{expected:%Y-%m}", run_id, [last.id], message)
            out["verified"].append(leak.id)
        except Exception as exc:  # one leak must not block the others
            logger.warning("Savings verification failed for a leak (%s)", type(exc).__name__)
    return out


def on_run_finished(run_id: str | None = None) -> dict[str, list[str]]:
    """Run hook; never raises."""
    try:
        return verify(run_id)
    except Exception as exc:
        logger.warning("Savings verification hook failed (%s)", type(exc).__name__)
        return {"verified": [], "failed": []}
