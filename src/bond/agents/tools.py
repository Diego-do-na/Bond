"""Typed tools for Bond's agents and the registry that hands them to the model.

A specialist (auditor, negotiator, builder) defines its business tools in its
own module and registers them; this module only holds the plumbing::

    from bond.agents.tools import Tool, ToolRegistry

    def lookup_cancel_steps(merchant: str) -> list[str]:
        return ["Entra a tu cuenta", "Cancela el plan"]

    registry = ToolRegistry()
    registry.register(Tool(
        name="lookup_cancel_steps",
        description_es="Pasos para dar de baja un comercio conocido.",
        schema={"type": "object",
                "properties": {"merchant": {"type": "string"}},
                "required": ["merchant"]},
        fn=lookup_cancel_steps,
    ))
    registry.to_llm_tools()   # [{"name", "description", "input_schema"}]

Tool functions are synchronous and receive the model's input as keyword
arguments (``fn(**input)``). They run inside ``llm.run_tool_loop`` in a worker
thread, so they must not touch the event loop. Everything they return goes
back to the model and into ``AgentEvent.data``: return only redacted data.
"""

from __future__ import annotations

import inspect
import re
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from typing import Any

__all__ = ["Tool", "ToolRegistry"]

# Anthropic tool-use name rule.
_NAME_RE = re.compile(r"^[a-zA-Z0-9_-]{1,64}$")


@dataclass(frozen=True)
class Tool:
    """One callable the model may use.

    ``schema`` is the JSON Schema of the input object. It defaults to an
    object with no properties (a tool without arguments).
    """

    name: str
    description_es: str
    schema: dict = field(default_factory=lambda: {"type": "object", "properties": {}})
    fn: Callable[..., Any] | None = None

    def __post_init__(self) -> None:
        if not _NAME_RE.fullmatch(self.name):
            raise ValueError(f"nombre de herramienta inválido: {self.name!r} (solo letras, dígitos, _ y -; máx. 64)")
        if not self.description_es.strip():
            raise ValueError(f"la herramienta {self.name} necesita descripción")
        if self.schema.get("type") != "object":
            raise ValueError(f"el schema de {self.name} debe ser de tipo 'object'")
        if self.fn is None or not callable(self.fn):
            raise ValueError(f"la herramienta {self.name} necesita una función")
        if inspect.iscoroutinefunction(self.fn):
            raise ValueError(f"la herramienta {self.name} debe ser síncrona (corre en un hilo de trabajo)")

    def __call__(self, **kwargs: Any) -> Any:
        return self.fn(**kwargs)  # type: ignore[misc]

    def to_llm_tool(self) -> dict:
        """Anthropic tool-use spec: ``{"name", "description", "input_schema"}``."""
        return {"name": self.name, "description": self.description_es, "input_schema": self.schema}


class ToolRegistry:
    """Ordered set of tools, keyed by name."""

    def __init__(self, tools: list[Tool] | None = None) -> None:
        self._tools: dict[str, Tool] = {}
        for tool in tools or []:
            self.register(tool)

    def register(self, tool: Tool) -> Tool:
        """Add ``tool``; a second tool with the same name is an error."""
        if tool.name in self._tools:
            raise ValueError(f"herramienta duplicada: {tool.name}")
        self._tools[tool.name] = tool
        return tool

    def get(self, name: str) -> Tool:
        """The tool called ``name``; ``KeyError`` if it is not registered."""
        try:
            return self._tools[name]
        except KeyError:
            raise KeyError(f"herramienta no registrada: {name}") from None

    def names(self) -> list[str]:
        return list(self._tools)

    def functions(self) -> dict[str, Callable[..., Any]]:
        """``{name: fn}`` as ``llm.run_tool_loop`` expects it."""
        return {name: tool.fn for name, tool in self._tools.items()}  # type: ignore[misc]

    def to_llm_tools(self) -> list[dict]:
        """Specs in Anthropic tool-use format, in registration order."""
        return [tool.to_llm_tool() for tool in self._tools.values()]

    def __contains__(self, name: object) -> bool:
        return name in self._tools

    def __iter__(self) -> Iterator[Tool]:
        return iter(self._tools.values())

    def __len__(self) -> int:
        return len(self._tools)
