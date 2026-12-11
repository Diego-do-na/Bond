"""Base class for Bond's agents: tool loop, events and a deterministic dry mode.

Life cycle of ``await agent.run(input)``:

1. ``started``.
2. The work:

   * **live** (``ANTHROPIC_API_KEY`` set): ``llm.run_tool_loop`` with the
     agent's ``system_prompt_es`` and tools, ``already_redacted=True``, at most
     ``max_steps`` model calls. Every tool the model asks for gives a
     ``tool_call`` and a ``tool_result`` event, in order.
   * **dry** (no key): the fixed plan from ``dry_plan(input)`` runs step by step,
     with the same ``tool_call`` / ``tool_result`` events, so the demo is
     deterministic and needs no network.

3. ``decision``: the agent's conclusion (``output``), in both modes.
4. ``finished``, and ``run`` returns the output dict.

Before step 1 the registry (``bond.product.agents_registry``) is consulted: a
paused agent emits ``paused`` and returns ``{"skipped": "paused"}`` without
running; an agent over its monthly token budget emits ``budget_exhausted`` and
runs in dry mode.

If anything fails, an ``error`` event is published and ``AgentError`` is raised
(the original exception is its ``__cause__``). Event messages never include the
exception text, which could carry data; only its type and the tool name.

Subclasses set ``name`` (an ``AgentEvent.agent`` value) and override:

* ``dry_plan(input) -> list[DryStep]`` (required for dry mode);
* ``dry_output(input, results) -> dict`` (default: the step results by tool);
* ``build_prompt(input) -> str`` (default: the input as JSON);
* ``parse_output(result) -> dict`` (default: text, tools used, stop reason).

Privacy: ``run`` sends ``build_prompt(input)`` to the model with the PII guard
off. Inputs must be data from the run that already went through
``bond.privacy.pipeline`` (redacted transactions, leaks, reports): never raw
statement lines.
"""

from __future__ import annotations

import asyncio
import json
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from decimal import Decimal
from enum import Enum
from typing import Any, Literal

from bond.agents.tools import ToolRegistry
from bond.core import llm
from bond.core.config import get_settings
from bond.core.events import EventBus
from bond.core.models import AgentEvent
from bond.product import agents_registry

__all__ = ["Agent", "AgentError", "AgentName", "DryStep"]

AgentName = Literal["coordinator", "auditor", "negotiator", "builder", "privacy"]
EventType = Literal[
    "started", "tool_call", "tool_result", "decision", "finished", "error", "paused", "budget_exhausted"
]

MAX_EVENT_DATA_CHARS = 4000


class AgentError(RuntimeError):
    """An agent run failed. ``__cause__`` holds the original exception."""

    def __init__(self, agent: str, message: str, tool: str | None = None) -> None:
        super().__init__(message)
        self.agent = agent
        self.tool = tool


@dataclass(frozen=True)
class DryStep:
    """One step of a dry plan: call ``tool`` with ``input``.

    ``input`` may be a dict or a function of the results so far
    (``{tool_name: output}``), for steps that depend on an earlier one.
    """

    tool: str
    input: dict | Callable[[dict[str, Any]], dict] = field(default_factory=dict)


class Agent:
    """See the module docstring."""

    max_steps: int = 8
    tier: str = "standard"

    def __init__(
        self,
        name: AgentName,
        system_prompt_es: str,
        tools: ToolRegistry,
        bus: EventBus,
        run_id: str,
    ) -> None:
        self.name = name
        self.system_prompt_es = system_prompt_es
        self.tools = tools
        self.bus = bus
        self.run_id = run_id

    # --- public ------------------------------------------------------------

    async def run(self, input: dict) -> dict:
        """Run the agent once; see the module docstring for the event order."""
        mode = get_settings().llm_mode
        gate = agents_registry.check_gate(self.name)
        if gate == "paused":
            await self.emit("paused", f"{self.name} está en pausa y se omitió")
            return {"skipped": "paused"}
        if gate == "budget_exhausted":
            mode = "dry"
            await self.emit("budget_exhausted", f"{self.name} agotó su presupuesto de tokens; corre en modo dry")
        await self.emit("started", f"{self.name} empezó", {"mode": mode})
        try:
            if mode == "live":
                output = await self._run_live(input)
            else:
                output = await self._run_dry(input)
        except AgentError:
            raise
        except Exception as exc:
            await self.emit("error", f"{self.name} falló ({type(exc).__name__})", {"error": type(exc).__name__})
            raise AgentError(self.name, f"{self.name} falló ({type(exc).__name__})") from exc
        await self.emit("decision", self.decision_message(output), {"output": output})
        await self.emit("finished", f"{self.name} terminó")
        return output

    async def emit(self, type: EventType, message: str, data: dict | None = None) -> None:
        """Publish one ``AgentEvent`` for this agent and run."""
        fields = {
            "run_id": self.run_id,
            "ts": datetime.now(UTC),
            "agent": self.name,
            "type": type,
            "message": message,
            "data": _event_data(data or {}),
        }
        if type in ("paused", "budget_exhausted"):
            # the frozen AgentEvent.type Literal does not list these two: skip validation
            event = AgentEvent.model_construct(**fields)
        else:
            event = AgentEvent(**fields)
        agents_registry.record_event(event)
        await self.bus.publish(event)

    # --- hooks for subclasses ---------------------------------------------

    def dry_plan(self, input: dict) -> list[DryStep]:
        """The fixed sequence of tool calls for dry mode."""
        raise NotImplementedError(f"{type(self).__name__} no define dry_plan")

    def dry_output(self, input: dict, results: dict[str, Any]) -> dict:
        """The output of a dry run; ``results`` maps each tool to its last output."""
        return {"results": results}

    def build_prompt(self, input: dict) -> str:
        """The user message for live mode (input already redacted)."""
        return json.dumps(_jsonable(input), ensure_ascii=False)

    def parse_output(self, result: llm.LLMResult) -> dict:
        """Turn the final model answer into the agent's output dict."""
        return {
            "text": result.text,
            "tool_calls": [{"name": c["name"], "input": c["input"]} for c in result.tool_calls],
            "stop_reason": result.stop_reason,
        }

    def decision_message(self, output: dict) -> str:
        """One-line, Spanish summary for the ``decision`` event."""
        text = output.get("text") if isinstance(output, dict) else None
        if isinstance(text, str) and text.strip():
            return text.strip()[:280]
        return f"{self.name} concluyó"

    # --- modes ---------------------------------------------------------------

    async def _run_dry(self, input: dict) -> dict:
        results: dict[str, Any] = {}
        for step in self.dry_plan(input):
            args = step.input(results) if callable(step.input) else dict(step.input)
            tool = self.tools.get(step.tool)
            await self.emit("tool_call", f"{self.name} usa {tool.name}", {"tool": tool.name, "input": args})
            try:
                output = tool(**args)
            except Exception as exc:
                await self.emit(
                    "error",
                    f"{tool.name} falló ({type(exc).__name__})",
                    {"tool": tool.name, "error": type(exc).__name__},
                )
                raise AgentError(self.name, f"{tool.name} falló ({type(exc).__name__})", tool=tool.name) from exc
            results[tool.name] = output
            await self.emit("tool_result", f"{tool.name} respondió", {"tool": tool.name, "output": output})
        return self.dry_output(input, results)

    async def _run_live(self, input: dict) -> dict:
        loop = asyncio.get_running_loop()

        def on_step(step: dict) -> None:
            # Runs in the worker thread: hand the event to the loop and wait,
            # so events keep the order of the steps.
            event = _step_event(self.name, step)
            if event is not None:
                asyncio.run_coroutine_threadsafe(self.emit(*event), loop).result()

        result = await asyncio.to_thread(
            llm.run_tool_loop,
            self.build_prompt(input),
            self.tools.functions(),
            self.max_steps,
            on_step=on_step,
            tool_specs=self.tools.to_llm_tools(),
            system=self.system_prompt_es,
            tier=self.tier,
            already_redacted=True,
            run_id=self.run_id,
            agent=self.name,
        )
        return self.parse_output(result)


def _step_event(agent: str, step: dict) -> tuple[EventType, str, dict] | None:
    kind = step.get("type")
    name = step.get("name")
    if kind == "tool_call":
        return "tool_call", f"{agent} usa {name}", {"tool": name, "input": step.get("input"), "step": step.get("step")}
    if kind == "tool_result":
        message = f"{name} falló" if step.get("is_error") else f"{name} respondió"
        return "tool_result", message, {
            "tool": name,
            "output": step.get("output"),
            "is_error": bool(step.get("is_error")),
            "step": step.get("step"),
        }
    return None  # "final" and "max_steps" are covered by the decision event


def _event_data(data: dict) -> dict:
    """JSON-safe copy of ``data``; big payloads are replaced by their size."""
    safe = _jsonable(data)
    for key, value in list(safe.items()):
        size = len(json.dumps(value, ensure_ascii=False))
        if size > MAX_EVENT_DATA_CHARS:
            safe[key] = {"truncated": True, "chars": size}
    return safe


def _jsonable(value: Any) -> Any:
    if hasattr(value, "model_dump"):
        return value.model_dump(mode="json")
    if isinstance(value, dict):
        return {str(k): _jsonable(v) for k, v in value.items()}
    if isinstance(value, list | tuple | set | frozenset):
        return [_jsonable(v) for v in value]
    if isinstance(value, Enum):
        return value.value
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, datetime | date):
        return value.isoformat()
    if value is None or isinstance(value, bool | int | float | str):
        return value
    return str(value)
