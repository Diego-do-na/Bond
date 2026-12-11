"""Auditor: specialist agent that detects, quantifies and explains money leaks.

``Auditor(bus, run_id)`` is an :class:`bond.agents.base.Agent` named
``"auditor"`` with two tools registered in this module by :func:`build_tools`:

* ``detect_leaks()``: runs :func:`bond.leaks.report.detect_all` on the run's
  redacted transactions and returns the detected leaks with stable 12-char ids.
* ``estimate_savings()``: runs :func:`bond.leaks.savings.compute_totals` and
  :func:`bond.leaks.savings.rank` on the detected leaks (avoiding double
  counting when a merchant has both a ``ghost_subscription`` and a
  ``price_increase``).

Input::

    {
        "run_id": str,                         # optional; defaults to agent.run_id
        "transactions": list[Transaction | dict],  # already redacted by privacy.pipeline
    }

Output::

    {
        "leaks": list[Leak],                   # ranked, with summary from leaks.explain
        "totals": Totals,                      # monthly, annual, by_kind
    }

Lifecycle of ``await auditor.run(input)``:

1. Emits ``started``.
2. Runs ``detect_leaks`` and ``estimate_savings`` (via ``dry_plan`` in ``dry``
   mode, or via ``llm.run_tool_loop`` with ``SYSTEM_PROMPT_ES`` in ``live``
   mode), emitting ``tool_call`` and ``tool_result`` for each tool.
3. For each detected leak, calls :func:`bond.leaks.explain.explain` (which
   falls back to ``leak.summary`` in ``dry`` mode or on ``LLMError``) and emits
   one ``decision`` event: ``"Detecté {kind} en {merchant}: ${monto}/año"``.
4. Emits ``finished`` and returns ``{"leaks": list[Leak], "totals": Totals}``.

Privacy: ``transactions`` must already come from ``bond.privacy.pipeline``.
Neither ``build_prompt`` nor any event logs raw transaction descriptions.
"""

from __future__ import annotations

import asyncio
from decimal import Decimal
from typing import Any

from bond.agents.base import Agent, AgentError, DryStep
from bond.agents.tools import Tool, ToolRegistry
from bond.core import llm
from bond.core.config import get_settings
from bond.core.events import EventBus
from bond.core.models import Leak, LeakKind, Transaction
from bond.leaks.explain import explain
from bond.leaks.fx_fees import detect_fx_fees, fx_fee_ids
from bond.leaks.overlap import detect_overlaps
from bond.leaks.recurrence import find_recurring
from bond.leaks.report import detect_all
from bond.leaks.trials import detect_free_trials
from bond.leaks.savings import Totals, compute_totals, rank

__all__ = ["SYSTEM_PROMPT_ES", "Auditor", "build_tools", "detect_with_v2"]

SYSTEM_PROMPT_ES = """\
Eres el auditor financiero de Bond. Tu trabajo es detectar fugas de dinero en
transacciones ya tachadas y calcular el ahorro mensual y anual sin doble conteo.

Instrucciones:
1. Llama primero a detect_leaks para encontrar todas las fugas.
2. Llama después a estimate_savings para calcular los totales de ahorro.
3. Termina con una breve conclusión en español de México indicando cuántas fugas
   encontraste y el ahorro anual estimado.

No inventes comercios, montos ni fechas; usa únicamente lo que devuelven las herramientas.
"""


class Auditor(Agent):
    """See the module docstring."""

    def __init__(self, bus: EventBus, run_id: str) -> None:
        self._all_tools = build_tools(self)
        super().__init__("auditor", SYSTEM_PROMPT_ES, self._all_tools, bus, run_id)
        self._reset({})

    async def run(self, input: dict) -> dict:
        """Run leak detection, savings estimation, and per-leak explanation."""
        self._reset(input)
        mode = get_settings().llm_mode
        await self.emit("started", f"{self.name} empezó", {"mode": mode})
        try:
            if mode == "live":
                output = await self._run_live(input)
            else:
                output = await self._run_dry(input)

            explained: list[Leak] = []
            for leak in output["leaks"]:
                explanation = await asyncio.to_thread(explain, leak, run_id=self.run_id)
                updated = leak.model_copy(update={"summary": explanation})
                explained.append(updated)
                await self.emit(
                    "decision",
                    _leak_decision_message(updated),
                    {
                        "leak_id": updated.id,
                        "kind": updated.kind.value,
                        "merchant": updated.merchant,
                        "monthly_amount": updated.monthly_amount,
                        "annual_amount": updated.annual_amount,
                        "confidence": updated.confidence,
                        "summary": updated.summary,
                    },
                )
            output = {"leaks": explained, "totals": output["totals"]}
        except AgentError:
            raise
        except Exception as exc:
            await self.emit(
                "error",
                f"{self.name} falló ({type(exc).__name__})",
                {"error": type(exc).__name__},
            )
            raise AgentError(self.name, f"{self.name} falló ({type(exc).__name__})") from exc

        await self.emit("finished", f"{self.name} terminó")
        return output

    # --- state for one run ---------------------------------------------------

    def _reset(self, input: dict) -> None:
        if input.get("run_id"):
            self.run_id = str(input["run_id"])
        raw_txs = input.get("transactions")
        if raw_txs is None:
            self._transactions: list[Transaction] | None = None
        else:
            self._transactions = [
                tx if isinstance(tx, Transaction) else Transaction.model_validate(tx)
                for tx in raw_txs
            ]
        self._leaks: list[Leak] | None = None
        self._totals: Totals | None = None

    def _require_transactions(self) -> list[Transaction]:
        if self._transactions is None:
            raise ValueError("falta transactions en la entrada del auditor")
        return self._transactions

    # --- tool bodies (sync: in live mode they run in a worker thread) --------

    def _detect_leaks(self) -> dict[str, Any]:
        txs = self._require_transactions()
        leaks = detect_with_v2(txs)
        self._leaks = leaks
        return {
            "count": len(leaks),
            "leaks": [leak.model_dump(mode="json") for leak in leaks],
        }

    def _estimate_savings(self) -> dict[str, Any]:
        if self._leaks is None:
            raise RuntimeError("primero ejecuta detect_leaks")
        totals = _supersede_by_ghost(self._leaks, compute_totals(self._leaks))
        self._leaks = rank(self._leaks)
        self._totals = totals
        return {
            "monthly": str(totals.monthly),
            "annual": str(totals.annual),
            "by_kind": {kind: str(amount) for kind, amount in totals.by_kind.items()},
        }

    # --- Agent hooks ---------------------------------------------------------

    def dry_plan(self, input: dict) -> list[DryStep]:
        self._require_transactions()
        return [
            DryStep("detect_leaks", {}),
            DryStep("estimate_savings", {}),
        ]

    def dry_output(self, input: dict, results: dict[str, Any]) -> dict:
        return self._output()

    def build_prompt(self, input: dict) -> str:
        txs = self._require_transactions()
        return (
            f"Analiza las {len(txs)} transacciones tachadas del run {self.run_id}. "
            "Llama a detect_leaks y después a estimate_savings para calcular el ahorro."
        )

    def parse_output(self, result: llm.LLMResult) -> dict:
        return self._output()

    def decision_message(self, output: dict) -> str:
        leaks = output.get("leaks") or []
        totals = output.get("totals")
        if isinstance(totals, Totals):
            return f"Detecté {len(leaks)} fugas por {_money(totals.annual)}/año"
        return f"Detecté {len(leaks)} fugas"

    def _output(self) -> dict[str, Any]:
        if self._leaks is None:
            self._detect_leaks()
        if self._totals is None:
            self._estimate_savings()
        return {
            "leaks": list(self._leaks or []),
            "totals": self._totals,
        }


def build_tools(auditor: Auditor) -> ToolRegistry:
    """The auditor's two tools, bound to ``auditor``'s current run."""
    return ToolRegistry([
        Tool(
            name="detect_leaks",
            description_es="Detecta suscripciones fantasma, aumentos de precio, cargos duplicados, comisiones evitables, pruebas gratis convertidas, comisiones por divisas y servicios duplicados.",
            schema={"type": "object", "properties": {}},
            fn=auditor._detect_leaks,
        ),
        Tool(
            name="estimate_savings",
            description_es="Calcula el ahorro mensual y anual sin doble conteo y ordena las fugas por impacto.",
            schema={"type": "object", "properties": {}},
            fn=auditor._estimate_savings,
        ),
    ])


# --- v2 detectors ------------------------------------------------------------

_GHOST_SUPERSEDES = frozenset({LeakKind.free_trial_converted, LeakKind.overlapping_service})


def detect_with_v2(txs: list[Transaction]) -> list[Leak]:
    """v1 leaks plus ``free_trial_converted``, ``fx_fee`` and ``overlapping_service``.

    A v1 ``avoidable_fee`` made only of conversion fee lines is dropped: the
    ``fx_fee`` leak already covers that money.
    """
    leaks = detect_all(txs)
    if not txs:
        return leaks
    fx = detect_fx_fees(txs)
    fee_ids = fx_fee_ids(fx)
    if fee_ids:
        leaks = [
            leak
            for leak in leaks
            if not (leak.kind == LeakKind.avoidable_fee and leak.evidence and set(leak.evidence) <= fee_ids)
        ]
    return [*leaks, *detect_free_trials(txs), *fx, *detect_overlaps(find_recurring(txs))]


def _supersede_by_ghost(leaks: list[Leak], totals: Totals) -> Totals:
    """Take trial/overlap leaks out of ``totals`` when their merchant is already a ghost.

    ``compute_totals`` has already run; the leak stays in the list with
    ``details["superseded_by"]`` set to the ghost leak id.
    """
    ghosts = {leak.merchant: leak.id for leak in leaks if leak.kind == LeakKind.ghost_subscription}
    monthly, annual, by_kind = totals.monthly, totals.annual, dict(totals.by_kind)
    for leak in leaks:
        if leak.kind in _GHOST_SUPERSEDES and leak.merchant in ghosts:
            leak.details["superseded_by"] = ghosts[leak.merchant]
            monthly -= leak.monthly_amount
            annual -= leak.annual_amount
            remaining = by_kind[leak.kind.value] - leak.annual_amount
            if remaining:
                by_kind[leak.kind.value] = remaining
            else:
                del by_kind[leak.kind.value]
    return Totals(monthly=monthly, annual=annual, by_kind=by_kind)


# --- helpers -----------------------------------------------------------------


def _money(amount: Decimal) -> str:
    return f"${amount:,.2f}"


def _leak_decision_message(leak: Leak) -> str:
    return f"Detecté {leak.kind.value} en {leak.merchant}: {_money(leak.annual_amount)}/año"
