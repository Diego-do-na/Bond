"""Registro de tokens y costo estimado por llamada, agente y run (SPEC 5.1).

`Ledger` es un singleton por proceso y thread-safe. Cada llamada al modelo
llama a `record(...)`; el panel de agentes lee `summary(run_id)`.

Formato de `summary(run_id)`:

    {
        "by_agent": {
            "<agente>": {
                "calls": int,
                "input_tokens": int,
                "output_tokens": int,
                "cached_tokens": int,
                "total_tokens": int,      # input + output + cached
                "estimated_usd": float,   # redondeado a 6 decimales
            },
            ...
        },
        "total_tokens": int,              # suma de todos los agentes del run
        "estimated_usd": float,           # suma de todos los agentes del run
    }

Un run desconocido devuelve `by_agent == {}` y ceros. `to_json(run_id)` agrega
`"run_id"` y serializa el mismo resumen.

Los costos son ESTIMACIONES: `MODEL_PRICES` tiene precios aproximados en USD por
millón de tokens. Verificarlos contra la página de precios de Anthropic antes de
usarlos para facturar. Un modelo sin entrada en la tabla registra tokens pero
costo 0. Los registros no guardan texto de prompts ni de transacciones.
"""
from __future__ import annotations

import json
import threading
from collections import defaultdict
from dataclasses import dataclass
from decimal import Decimal

_MILLION = Decimal(1_000_000)
_USD_QUANT = Decimal("0.000001")


@dataclass(frozen=True)
class ModelPrice:
    """Precio en USD por millón de tokens. ESTIMACIÓN aproximada."""

    input_per_mtok: Decimal
    output_per_mtok: Decimal
    cached_per_mtok: Decimal


# Tabla editable. Valores aproximados (estimación), no precios oficiales.
MODEL_PRICES: dict[str, ModelPrice] = {
    "claude-fable-5-2": ModelPrice(Decimal("15"), Decimal("75"), Decimal("1.50")),
    "claude-opus-5-5": ModelPrice(Decimal("15"), Decimal("75"), Decimal("1.50")),
    "claude-sonnet-5-5": ModelPrice(Decimal("3"), Decimal("15"), Decimal("0.30")),
    "claude-haiku-5-5": ModelPrice(Decimal("1"), Decimal("5"), Decimal("0.10")),
    # Ollama corre en la máquina local: sin costo de nube.
    "qwen3.5:9b": ModelPrice(Decimal("0"), Decimal("0"), Decimal("0")),
}


def estimate_cost(model: str, input_tokens: int, output_tokens: int, cached_tokens: int = 0) -> Decimal:
    """Costo estimado en USD de una llamada. Modelo sin precio ⇒ 0."""
    price = MODEL_PRICES.get(model)
    if price is None:
        return Decimal("0")
    cost = (
        Decimal(input_tokens) * price.input_per_mtok
        + Decimal(output_tokens) * price.output_per_mtok
        + Decimal(cached_tokens) * price.cached_per_mtok
    )
    return cost / _MILLION


@dataclass
class _Agg:
    calls: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    cached_tokens: int = 0
    usd: Decimal = Decimal("0")


class Ledger:
    """Singleton por proceso. `Ledger()` y `Ledger.get()` devuelven la misma instancia."""

    _instance: "Ledger | None" = None
    _instance_lock = threading.Lock()

    def __new__(cls) -> "Ledger":
        with cls._instance_lock:
            if cls._instance is None:
                inst = super().__new__(cls)
                inst._lock = threading.Lock()
                inst._runs: dict[str, dict[str, _Agg]] = defaultdict(dict)
                cls._instance = inst
            return cls._instance

    @classmethod
    def get(cls) -> "Ledger":
        return cls()

    def record(
        self,
        run_id: str,
        agent: str,
        model: str,
        input_tokens: int,
        output_tokens: int,
        cached_tokens: int = 0,
    ) -> None:
        """Suma una llamada al agente dentro del run. Tokens negativos ⇒ ValueError."""
        if min(input_tokens, output_tokens, cached_tokens) < 0:
            raise ValueError("los tokens no pueden ser negativos")
        usd = estimate_cost(model, input_tokens, output_tokens, cached_tokens)
        with self._lock:
            agg = self._runs[run_id].setdefault(agent, _Agg())
            agg.calls += 1
            agg.input_tokens += input_tokens
            agg.output_tokens += output_tokens
            agg.cached_tokens += cached_tokens
            agg.usd += usd

    def summary(self, run_id: str) -> dict:
        """Resumen del run con el formato de la docstring del módulo."""
        with self._lock:
            aggs = dict(self._runs.get(run_id, {}))
        by_agent: dict[str, dict] = {}
        total_tokens = 0
        total_usd = Decimal("0")
        for agent, agg in aggs.items():
            tokens = agg.input_tokens + agg.output_tokens + agg.cached_tokens
            by_agent[agent] = {
                "calls": agg.calls,
                "input_tokens": agg.input_tokens,
                "output_tokens": agg.output_tokens,
                "cached_tokens": agg.cached_tokens,
                "total_tokens": tokens,
                "estimated_usd": float(agg.usd.quantize(_USD_QUANT)),
            }
            total_tokens += tokens
            total_usd += agg.usd
        return {
            "by_agent": by_agent,
            "total_tokens": total_tokens,
            "estimated_usd": float(total_usd.quantize(_USD_QUANT)),
        }

    def to_json(self, run_id: str) -> str:
        """Resumen del run como JSON, con `run_id`."""
        return json.dumps({"run_id": run_id, **self.summary(run_id)}, ensure_ascii=False, sort_keys=True)

    def reset(self) -> None:
        """Borra todos los registros. Pensado para tests."""
        with self._lock:
            self._runs.clear()
