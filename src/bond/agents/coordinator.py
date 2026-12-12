"""Coordinator: orchestrates Auditor -> (Negotiator || Builder) with visible decisions.

Sequence diagram (contract with the live panel and SSE stream)
--------------------------------------------------------------

::

    Caller / runs.py      Coordinator          Auditor          Evaluator / Negotiator       Builder          Storage + EventBus
           |                   |                  |                       |                     |                     |
           |--run_coordinator->|                  |                       |                     |                     |
           |                   |--started-------->|-----------------------|---------------------|-------------------->| (SSE + DB)
           |                   |--decision(plan)->|-----------------------|---------------------|-------------------->| (SSE + DB)
           |                   |                  |                       |                     |                     |
           |                   |--run(txs)------->|                       |                     |                     |
           |                   |                  |--started/tools------->|---------------------|-------------------->|
           |                   |                  |--decision (per leak)->|---------------------|-------------------->|
           |                   |                  |--finished------------>|---------------------|-------------------->|
           |                   |<--leaks, totals--|                       |                     |                     |
           |                   |--save_leaks------------------------------------------------------------------------->|
           |                   |                                          |                     |                     |
           |                   |==== asyncio.gather (Semaphore = 3) per leak ========================================|
           |                   |--[if software] evaluate(leak)----------->|                     |                     |
           |                   |--Negotiator.run(leak, feasibility, user)>|                     |                     |
           |                   |                                          |--started/tools----->|-------------------->|
           |                   |                                          |--save_action------->|-------------------->|
           |                   |                                          |--decision/finished->|-------------------->|
           |                   |<--Action(status="proposed")--------------|                     |                     |
           |                   |                                          |                     |                     |
           |                   |--[if kind == replace_with_miniapp]---------------------------->|                     |
           |                   |   Builder.run(leak, user, business_context) [propose only]     |--started/tools----->|
           |                   |                                                                |--save_spec--------->|
           |                   |                                                                |--decision/finished->|
           |                   |<--spec_id (updates Action.payload["app_spec_id"])--------------|                     |
           |                   |--decision("{merchant}: {kind} porque {rationale}")--------------------------------->|
           |                   |=====================================================================================|
           |                   |                                                                                      |
           |                   |--save_run(status="done")------------------------------------------------------------>|
           |                   |--finished(total_annual, actions_by_kind, ledger)------------------------------------>|
           |<--CoordinatorResult(report, actions, specs)

Live-panel event contract (``AgentEvent``)
------------------------------------------

Every event emitted during ``run_coordinator`` (both ``agent="coordinator"`` and
the specialists ``"auditor"``, ``"negotiator"``, ``"builder"``) is persisted via
``store.append_event(event)`` and published to ``bus.publish(event)``:

1. **Coordinator started**
   - ``agent``: ``"coordinator"``
   - ``type``: ``"started"``
   - ``message``: ``"Coordinador inició análisis de {N} movimientos"``
   - ``data``: ``{"mode": "dry" | "live", "transactions_count": int}``

2. **Coordinator plan decision**
   - ``agent``: ``"coordinator"``
   - ``type``: ``"decision"``
   - ``message``: ``PLAN_MESSAGE_ES`` (a sentence, not a numbered list)
   - ``data``: ``{"stage": "plan", "steps": ["auditar", "decidir por fuga", "construir reemplazos"], "explain": Explain}``

3. **Auditor events** (``agent="auditor"``)
   - ``started`` -> ``tool_call`` / ``tool_result`` (``detect_leaks``,
     ``estimate_savings``) -> one ``decision`` per leak
     (``"Detecté {kind} en {merchant}: ${annual}/año"``) -> ``finished``.

4. **Negotiator & Builder events** (``agent="negotiator"`` / ``"builder"``, up to 3 leaks in parallel)
   - ``Negotiator``: ``started`` -> optional ``tool_call`` / ``tool_result``
     (``lookup_cancel_steps``, ``draft_cancel_email``, ``draft_claim_email``) ->
     ``decision`` -> ``finished``. Persists ``Action(status="proposed")``.
   - ``Builder`` (only when ``Action.kind == "replace_with_miniapp"``; never publishes):
     ``started`` -> ``tool_call`` / ``tool_result`` (``evaluate_replacement``,
     ``propose_miniapp``) -> ``decision`` -> ``finished``. Persists ``MiniAppSpec``.

5. **Coordinator per-leak decision summary**
   - ``agent``: ``"coordinator"``
   - ``type``: ``"decision"``
   - ``message``: ``explain.short`` (``bond.agents.narrate``), e.g. ``"Cancela Sports World: pagas $1,099 al mes y no hay señales de uso que lo justifiquen."``
   - ``data``: ``{"explain": Explain, "leak_id": str, "merchant": str, "kind": str, "action_kind": str, "action_id": str, "rationale": str, "confidence": float, "annual_amount": str, "app_spec_id": str | None}``

6. **Specialist error (non-fatal)**
   - ``agent``: ``"auditor" | "negotiator" | "builder"``
   - ``type``: ``"error"``
   - ``message``: ``"{agent} falló ({ExcType})"`` (never includes exception text or PII)
   - ``data``: ``{"error": str, ...}``
   - Specialist failures never abort ``run_coordinator``: the error event is
     emitted and remaining leaks continue.

7. **Coordinator finished**
   - ``agent``: ``"coordinator"``
   - ``type``: ``"finished"``
   - ``message``: ``"Análisis terminado: ahorro anual estimado ${total_annual} MXN, {N} acciones propuestas."``
   - ``data``: ``{"leaks_count": int, "actions_count": int, "specs_count": int, "total_monthly": str, "total_annual": str, "actions_by_kind": dict[str, int], "ledger": {"by_agent": dict, "total_tokens": int, "estimated_usd": float}, "total_tokens": int, "estimated_usd": float}``
   - Emitted right after ``store.save_run(run_id, status="done", ...)`` so the
     report and actions endpoints are immediately readable when the UI receives
     ``finished``. ``bus.close(run_id)`` is left to the outer runner (``runs.py``).
"""

from __future__ import annotations

import asyncio
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Any

from bond.actions import formal_claim
from bond.actions.cancel_email import UserProfile
from bond.agents import narrate
from bond.agents.auditor import Auditor
from bond.agents.base import AgentName, EventType, _event_data
from bond.agents.builder import Builder
from bond.agents.negotiator import Negotiator
from bond.core import storage
from bond.core.config import get_settings
from bond.core.events import EventBus, get_bus
from bond.core.ledger import Ledger
from bond.core.models import (
    Action,
    ActionKind,
    AgentEvent,
    Leak,
    LeakKind,
    MiniAppSpec,
    Report,
    Transaction,
)
from bond.ingest.merchants import classify
from bond.leaks.savings import Totals, compute_totals
from bond.privacy.verify import assert_clean
from bond.replace.evaluator import Feasibility, evaluate

__all__ = [
    "CONCURRENCY_LIMIT",
    "PLAN_MESSAGE_ES",
    "CoordinatorResult",
    "run_coordinator",
]

CONCURRENCY_LIMIT = 3
PLAN_MESSAGE_ES = (
    "Reviso tus movimientos, decido qué hacer con cada fuga y preparo los reemplazos que convengan."
)
_PLAN_STEPS = ["auditar", "decidir por fuga", "construir reemplazos"]
_PLAN_EXPLAIN = {
    "short": PLAN_MESSAGE_ES,
    "detail": (
        "Primero busco fugas en tus movimientos ya tachados. Luego decido por cada una si cancelar, "
        "reclamar, reemplazar, ignorar o solo avisarte. Al final armo las mini-apps que sustituyen servicios."
    ),
    "method": "Plan fijo de tres pasos: auditar, decidir por fuga con reglas, construir reemplazos.",
    "trace": [],
}


@dataclass
class CoordinatorResult:
    """Output of :func:`run_coordinator`."""

    report: Report
    actions: list[Action] = field(default_factory=list)
    specs: list[MiniAppSpec] = field(default_factory=list)
    formal_claims: list[dict[str, Any]] = field(default_factory=list)


class _RecordingBus:
    """Forwards events to ``bus``, persists them in ``store``, and tracks ``error`` events."""

    def __init__(self, bus: EventBus, store: Any) -> None:
        self._bus = bus
        self._store = store
        self.emitted_error = False

    async def publish(self, event: AgentEvent) -> None:
        if event.type == "error":
            self.emitted_error = True
        if hasattr(self._store, "append_event"):
            self._store.append_event(event)
        await self._bus.publish(event)

    def __getattr__(self, name: str) -> Any:
        return getattr(self._bus, name)


async def run_coordinator(
    run_id: str,
    transactions_redacted: Sequence[Transaction | dict[str, Any]],
    user: UserProfile | dict[str, Any] | None = None,
    *,
    bus: EventBus | None = None,
    store: Any = storage,
) -> CoordinatorResult:
    """Orchestrate ``Auditor -> (Negotiator || Builder)`` for ``run_id``.

    Persists leaks, proposed actions, mini-app specs, all ``AgentEvent`` records,
    and marks ``Run.status = "done"`` in ``store``. Specialist failures emit an
    ``error`` event without aborting the run.
    """
    active_bus = bus if bus is not None else get_bus()
    active_store = store if store is not None else storage
    coordinator_bus = _RecordingBus(active_bus, active_store)

    parsed_txs = [
        tx if isinstance(tx, Transaction) else Transaction.model_validate(tx)
        for tx in transactions_redacted
    ]
    transactions = assert_clean(parsed_txs)

    period_start, period_end = _resolve_period(run_id, transactions, active_store)
    if hasattr(active_store, "save_run"):
        active_store.save_run(
            run_id,
            status="running",
            period_start=period_start if transactions else None,
            period_end=period_end if transactions else None,
        )
    if (
        transactions
        and hasattr(active_store, "load_transactions")
        and hasattr(active_store, "save_transactions")
        and not active_store.load_transactions(run_id)
    ):
        active_store.save_transactions(run_id, transactions)

    mode = get_settings().llm_mode
    await _emit(
        coordinator_bus,
        run_id,
        "started",
        f"Coordinador inició análisis de {len(transactions)} movimientos",
        {"mode": mode, "transactions_count": len(transactions)},
    )
    await _emit(
        coordinator_bus,
        run_id,
        "decision",
        PLAN_MESSAGE_ES,
        {"stage": "plan", "steps": list(_PLAN_STEPS), "explain": _PLAN_EXPLAIN},
    )

    # 1) Audit redacted transactions
    leaks: list[Leak] = []
    totals = Totals(monthly=Decimal("0.00"), annual=Decimal("0.00"), by_kind={})
    auditor_bus = _RecordingBus(active_bus, active_store)
    try:
        auditor_out = await Auditor(auditor_bus, run_id).run(
            {"run_id": run_id, "transactions": transactions}
        )
        leaks = [
            item if isinstance(item, Leak) else Leak.model_validate(item)
            for item in (auditor_out.get("leaks") or [])
        ]
        raw_totals = auditor_out.get("totals")
        totals = raw_totals if isinstance(raw_totals, Totals) else compute_totals(leaks)
    except Exception as exc:
        if not auditor_bus.emitted_error:
            await _emit_specialist_error(
                coordinator_bus,
                run_id,
                agent="auditor",
                exc=exc,
            )

    if hasattr(active_store, "save_leaks"):
        active_store.save_leaks(run_id, leaks)

    # 2) Decide per leak & 3) Build mini-app replacements in parallel (semaphore 3)
    semaphore = asyncio.Semaphore(CONCURRENCY_LIMIT)

    async def _process_leak(
        leak: Leak,
    ) -> tuple[Action | None, MiniAppSpec | None, dict[str, Any] | None]:
        async with semaphore:
            normalized_leak = _ensure_category(leak)
            feasibility: Feasibility | None = None
            if _is_software_leak(normalized_leak):
                try:
                    feasibility = await asyncio.to_thread(
                        evaluate, normalized_leak, run_id=run_id
                    )
                except Exception as exc:
                    await _emit_specialist_error(
                        coordinator_bus,
                        run_id,
                        agent="builder",
                        exc=exc,
                        extra={
                            "leak_id": normalized_leak.id,
                            "merchant": normalized_leak.merchant,
                            "stage": "evaluate",
                        },
                    )

            neg_bus = _RecordingBus(active_bus, active_store)
            try:
                neg_out = await Negotiator(neg_bus, run_id).run(
                    {
                        "leak": normalized_leak,
                        "feasibility": feasibility,
                        "user": user,
                    }
                )
                action = Action.model_validate(neg_out["action"])
            except Exception as exc:
                if not neg_bus.emitted_error:
                    await _emit_specialist_error(
                        coordinator_bus,
                        run_id,
                        agent="negotiator",
                        exc=exc,
                        extra={
                            "leak_id": normalized_leak.id,
                            "merchant": normalized_leak.merchant,
                        },
                    )
                return None, None, None

            if active_store is not storage and hasattr(active_store, "save_action"):
                active_store.save_action(run_id, action)

            spec: MiniAppSpec | None = None
            if action.kind == ActionKind.replace_with_miniapp:
                builder_bus = _RecordingBus(active_bus, active_store)
                try:
                    builder_out = await Builder(builder_bus, run_id).run(
                        {
                            "leak": normalized_leak,
                            "user": _builder_user_dict(user),
                            "business_context": _extract_business_context(user),
                        }
                    )
                    spec_id = builder_out.get("spec_id")
                    if isinstance(spec_id, str) and spec_id:
                        spec = storage.load_spec(spec_id)
                        if spec is None and hasattr(active_store, "load_spec"):
                            spec = active_store.load_spec(spec_id)
                        if (
                            spec is not None
                            and active_store is not storage
                            and hasattr(active_store, "save_spec")
                        ):
                            active_store.save_spec(spec, run_id=run_id)

                        updated_payload = {**action.payload, "app_spec_id": spec_id}
                        action = action.model_copy(update={"payload": updated_payload})
                        if hasattr(active_store, "save_action"):
                            active_store.save_action(run_id, action)
                        if active_store is not storage:
                            storage.save_action(run_id, action)
                except Exception as exc:
                    if not builder_bus.emitted_error:
                        await _emit_specialist_error(
                            coordinator_bus,
                            run_id,
                            agent="builder",
                            exc=exc,
                            extra={
                                "leak_id": normalized_leak.id,
                                "merchant": normalized_leak.merchant,
                            },
                        )

            formal_record: dict[str, Any] | None = None
            if formal_claim.is_eligible(normalized_leak):
                try:
                    formal_payload = await asyncio.to_thread(
                        formal_claim.build_formal_claim,
                        normalized_leak,
                        user,
                        transactions=transactions,
                        write_file=True,
                    )
                    updated_payload = {**action.payload, "formal_claim": formal_payload}
                    action = action.model_copy(update={"payload": updated_payload})
                    if hasattr(active_store, "save_action"):
                        active_store.save_action(run_id, action)
                    if active_store is not storage:
                        storage.save_action(run_id, action)
                    formal_record = {
                        "id": f"{action.id}-formal",
                        "leak_id": normalized_leak.id,
                        "kind": formal_claim.FORMAL_CLAIM_KIND,
                        "status": "proposed",
                        "dry_only": True,
                        "sendable": False,
                        "rationale": formal_payload["explain"]["short"],
                        "explain": formal_payload["explain"],
                        "payload": formal_payload,
                    }
                except Exception as exc:
                    await _emit_specialist_error(
                        coordinator_bus,
                        run_id,
                        agent="negotiator",
                        exc=exc,
                        extra={
                            "leak_id": normalized_leak.id,
                            "merchant": normalized_leak.merchant,
                            "stage": "formal_claim",
                        },
                    )

            explain = neg_out.get("explain") or narrate.explain_action(
                normalized_leak, action, feasibility
            )
            decision_data: dict[str, Any] = {
                "explain": explain,
                "leak_id": normalized_leak.id,
                "merchant": normalized_leak.merchant,
                "kind": action.kind.value,
                "action_kind": action.kind.value,
                "action_id": action.id,
                "rationale": action.rationale,
                "confidence": neg_out.get("confidence", normalized_leak.confidence),
                "annual_amount": normalized_leak.annual_amount,
                "app_spec_id": action.payload.get("app_spec_id"),
            }
            if formal_record is not None:
                decision_data["formal_claim"] = {
                    "id": formal_record["id"],
                    "kind": formal_record["kind"],
                    "dry_only": True,
                    "sendable": False,
                    "markdown_path": formal_record["payload"].get("markdown_path"),
                    "missing_fields": formal_record["payload"].get("missing_fields", []),
                    "explain": formal_record["explain"],
                }
            await _emit(
                coordinator_bus,
                run_id,
                "decision",
                explain["short"],
                decision_data,
            )
            return action, spec, formal_record

    outcomes = await asyncio.gather(*(_process_leak(leak) for leak in leaks))
    actions = [action for action, _, _ in outcomes if action is not None]
    specs = [spec for _, spec, _ in outcomes if spec is not None]
    formal_claims = [fc for _, _, fc in outcomes if fc is not None]

    report = Report(
        run_id=run_id,
        period_start=period_start,
        period_end=period_end,
        leaks=leaks,
        total_monthly=totals.monthly,
        total_annual=totals.annual,
        transactions_count=len(transactions),
    )

    actions_by_kind: dict[str, int] = dict(Counter(action.kind.value for action in actions))
    ledger_summary = Ledger.get().summary(run_id)

    if hasattr(active_store, "save_run"):
        active_store.save_run(
            run_id,
            status="done",
            period_start=period_start,
            period_end=period_end,
        )

    await _emit(
        coordinator_bus,
        run_id,
        "finished",
        (
            f"Análisis terminado: ahorro anual estimado ${report.total_annual:,.2f} MXN, "
            f"{len(actions)} acciones propuestas."
        ),
        {
            "leaks_count": len(report.leaks),
            "actions_count": len(actions),
            "specs_count": len(specs),
            "total_monthly": report.total_monthly,
            "total_annual": report.total_annual,
            "actions_by_kind": actions_by_kind,
            "ledger": ledger_summary,
            "total_tokens": ledger_summary["total_tokens"],
            "estimated_usd": ledger_summary["estimated_usd"],
        },
    )

    return CoordinatorResult(
        report=report,
        actions=actions,
        specs=specs,
        formal_claims=formal_claims,
    )


# --- helpers -----------------------------------------------------------------


async def _emit(
    pbus: _RecordingBus,
    run_id: str,
    event_type: EventType,
    message: str,
    data: dict[str, Any] | None = None,
) -> None:
    await pbus.publish(
        AgentEvent(
            run_id=run_id,
            ts=datetime.now(UTC),
            agent="coordinator",
            type=event_type,
            message=message,
            data=_event_data(data or {}),
        )
    )


async def _emit_specialist_error(
    pbus: _RecordingBus,
    run_id: str,
    *,
    agent: AgentName,
    exc: Exception,
    extra: dict[str, Any] | None = None,
) -> None:
    payload: dict[str, Any] = {"error": type(exc).__name__}
    if extra:
        payload.update(extra)
    await pbus.publish(
        AgentEvent(
            run_id=run_id,
            ts=datetime.now(UTC),
            agent=agent,
            type="error",
            message=f"{agent} falló ({type(exc).__name__})",
            data=_event_data(payload),
        )
    )


def _resolve_period(
    run_id: str,
    transactions: list[Transaction],
    store: Any,
) -> tuple[date, date]:
    if transactions:
        return min(tx.date for tx in transactions), max(tx.date for tx in transactions)
    existing = store.load_run(run_id) if hasattr(store, "load_run") else None
    if existing is not None and existing.period_start and existing.period_end:
        return existing.period_start, existing.period_end
    today = date.today()
    return today, today


def _ensure_category(leak: Leak) -> Leak:
    if "category" in leak.details or leak.kind != LeakKind.ghost_subscription:
        return leak
    inferred = classify(leak.merchant)[1]
    if inferred == "other":
        return leak
    return leak.model_copy(update={"details": {**leak.details, "category": inferred}})


def _is_software_leak(leak: Leak) -> bool:
    category = leak.details.get("category")
    if isinstance(category, str) and category:
        return category == "software"
    if "category" in leak.details:
        return False
    return classify(leak.merchant)[1] == "software"


def _builder_user_dict(user: UserProfile | dict[str, Any] | None) -> dict[str, Any]:
    if isinstance(user, dict):
        return dict(user)
    return {}


def _extract_business_context(user: UserProfile | dict[str, Any] | None) -> Any:
    if not isinstance(user, dict):
        return None
    if "business_context" in user:
        return user["business_context"]
    if any(key in user for key in ("business", "giro", "notes")):
        return {
            "business": user.get("business") or user.get("giro"),
            "notes": user.get("notes"),
        }
    return None
