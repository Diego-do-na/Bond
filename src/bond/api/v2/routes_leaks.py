"""Leak inbox and state (docs/contratos-v2.md §3.2).

- `GET   /v2/leaks?status=&kind=&sort=amount|ease` -> `LeakList`
- `GET   /v2/leaks/{leak_id}`                      -> `LeakV2`
- `PATCH /v2/leaks/{leak_id}`                      -> `LeakV2` (body `LeakPatch`)

Examples::

    GET /v2/leaks?status=detected&sort=ease
    -> {"items": [{"id": "ab12...", "kind": "ghost_subscription", "status": "detected",
                   "confidence": 0.9, "calibrated_confidence": 0.56, "ease": 1,
                   "timeline": [{"date": "2026-10-05", "amount": "199.00", "tx_id": "..."}],
                   "explain": {"short": "...", "detail": "Confianza original 90%, calibrada a
                               56% con 3 decisiones tuyas en este rango.", "method": "...",
                               "trace": [{"step": 1, "tool": "action", ...}]}, ...}],
        "counts": {"detected": 5, "proposed": 0, "sent": 0, "resolved": 0,
                   "resolved_verified": 0, "ignored": 0}}

    PATCH /v2/leaks/ab12...   {"status": "ignored", "note": "lo uso"}   -> 200 LeakV2
    PATCH /v2/leaks/ab12...   {"status": "resolved"}  (from detected)   -> 409 invalid_transition
    PATCH /v2/leaks/ab12...   {"status": "resolved_verified"}           -> 409 invalid_transition
    GET   /v2/leaks/nope                                                -> 404 not_found

Rules:
- `sort=amount` (default): annual amount, highest first. `sort=ease` (alias
  `easy`): `ease` ascending, then amount. `ease` is 1 with an `email_contact`
  in the merchant's cancel steps, 2 with web steps, 3 otherwise.
- `calibrated_confidence` comes from `bond.insights.calibration` using the
  user's resolved/ignored decisions.
- The action associated to the leak (if any) shows up as a `tool="action"`
  step in `explain.trace`, since `LeakV2` has no action field.
- `counts` always counts every leak, without filters.
"""
from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal
from typing import Literal

from fastapi import APIRouter
from fastapi.responses import JSONResponse
from sqlalchemy import select

from bond.actions.steps import lookup
from bond.api.errors import error_body
from bond.api.v2 import NOT_IMPLEMENTED
from bond.api.v2.schemas import Explain, LeakList, LeakPatch, LeakV2, TimelinePoint, TraceStep
from bond.core import storage
from bond.core.models import Action, Leak, LeakKind, LeakStatus, Transaction
from bond.insights import calibration
from bond.product import leak_state, workspace

router = APIRouter(prefix="/v2", tags=["v2"], responses=NOT_IMPLEMENTED)

_ACCEPTED = {"resolved", "resolved_verified"}
_METHOD = {
    "ghost_subscription": "Cargos mensuales repetidos del mismo comercio sin señales de uso.",
    "price_creep": "Aumentos de precio entre cargos consecutivos del mismo comercio.",
    "duplicate_charge": "Cargos idénticos muy cercanos en fecha.",
    "hidden_fee": "Comisiones recurrentes sobre el mismo concepto.",
    "free_trial_converted": "Prueba gratis que pasó a cobro al terminar.",
    "fx_fee": "Comisión por conversión de divisas en cargos en USD.",
    "overlapping_service": "Dos servicios similares activos al mismo tiempo.",
}


def _error(status: int, code: str, message: str) -> JSONResponse:
    return JSONResponse(status_code=status, content=error_body(code, message))


def _ease(leak: Leak) -> int:
    steps = lookup(leak.merchant)
    if steps.email_contact.strip():
        return 1
    if not steps.is_generic and steps.steps:
        return 2
    return 3


def _decisions(items: list[tuple[Leak, str]]) -> list[calibration.Decision]:
    out: list[calibration.Decision] = []
    for leak, status in items:
        if status in _ACCEPTED:
            out.append((leak.confidence, True))
        elif status == "ignored":
            out.append((leak.confidence, False))
    return out


def _actions_by_leak() -> dict[str, Action]:
    with storage._transaction() as session:
        rows = list(session.scalars(select(storage.ActionRow).order_by(storage.ActionRow.position)))
        found = {r.leak_id: Action.model_validate_json(r.json) for r in rows}
    return found


def _build(
    leak: Leak,
    status: str,
    changed_at: datetime | None,
    decisions: list[calibration.Decision],
    txs: dict[str, Transaction],
    action: Action | None,
) -> LeakV2:
    cal = calibration.calibrate(leak.confidence, decisions)
    timeline = sorted(
        (
            TimelinePoint(date=txs[i].date, amount=txs[i].amount.quantize(Decimal("0.01")), tx_id=i)
            for i in leak.evidence
            if i in txs
        ),
        key=lambda p: (p.date, p.tx_id),
    )
    trace = [
        TraceStep(
            step=1,
            tool="detect",
            input={"kind": leak.kind.value},
            output_summary=f"{len(timeline)} cargos de evidencia.",
            ms=0,
        )
    ]
    if action is not None:
        trace.append(
            TraceStep(
                step=2,
                tool="action",
                input={"action_id": action.id},
                output_summary=f"{action.kind.value}: {action.status}",
                ms=0,
            )
        )
    explain = Explain(
        short=leak.summary,
        detail=calibration.explain(cal, leak.confidence),
        method=_METHOD.get(leak.kind.value, "Detección determinista sobre tus estados de cuenta."),
        trace=trace,
    )
    return LeakV2(
        **leak.model_dump(),
        status=LeakStatus(status),
        status_changed_at=changed_at or datetime.now(timezone.utc),
        calibrated_confidence=cal.confidence,
        explain=explain,
        timeline=timeline,
        ease=_ease(leak),
    )


def _all() -> list[LeakV2]:
    items = workspace.leaks()
    decisions = _decisions(items)
    states = leak_state.get_states()
    txs = {t.id: t for t in workspace.transactions()}
    actions = _actions_by_leak()
    return [
        _build(leak, status, states[leak.id][1] if leak.id in states else None, decisions, txs, actions.get(leak.id))
        for leak, status in items
    ]


@router.get("/leaks", response_model=LeakList)
def list_leaks(
    status: LeakStatus | None = None,
    kind: LeakKind | None = None,
    sort: Literal["amount", "ease", "easy"] = "amount",
):
    everything = _all()
    counts = {s: 0 for s in LeakStatus}
    for item in everything:
        counts[item.status] += 1
    items = [i for i in everything if (status is None or i.status == status) and (kind is None or i.kind == kind)]
    if sort == "amount":
        items.sort(key=lambda i: (-i.annual_amount, i.id))
    else:
        items.sort(key=lambda i: (i.ease, -i.annual_amount, i.id))
    return LeakList(items=items, counts=counts)


@router.get("/leaks/{leak_id}", response_model=LeakV2)
def get_leak(leak_id: str):
    for item in _all():
        if item.id == leak_id:
            return item
    return _error(404, "not_found", "La fuga no existe.")


@router.patch("/leaks/{leak_id}", response_model=LeakV2)
def patch_leak(leak_id: str, body: LeakPatch):
    if not any(leak.id == leak_id for leak, _ in workspace.leaks()):
        return _error(404, "not_found", "La fuga no existe.")
    try:
        leak_state.set_status(leak_id, body.status, by="user", note=body.note)
    except leak_state.InvalidTransition:
        return _error(409, "invalid_transition", "Ese cambio de estado no está permitido para esta fuga.")
    for item in _all():
        if item.id == leak_id:
            return item
    return _error(404, "not_found", "La fuga no existe.")
