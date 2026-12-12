"""Servidor MCP de solo lectura (stdio) para conectar Bond a otros agentes.

Herramientas: ``resumen_dinero``, ``gasto``, ``listar_fugas``, ``proximos_cargos``
y ``preguntar``. Ninguna escribe ni ejecuta acciones. Cada resultado se tacha con
``bond.privacy.regex_redact``, se comprueba con ``bond.privacy.verify`` y se
registra en el monitor de salida con destino ``mcp_client``.

Las funciones de ``TOOLS`` son Python puro (devuelven ``str``); ``build_server``
las expone con el SDK oficial ``mcp``, que se importa solo al construir el servidor.
"""
from __future__ import annotations

import json
import re
import sys
from typing import Any, Callable

from bond.agents import consultant
from bond.agents import consultant_query as cq
from bond.privacy import outbound, regex_redact, verify

SERVER_NAME = "bond"
DESTINATION = "mcp_client"
AGENT_PREFIX = "mcp"
MAX_ITEMS = 25

_MONTH = re.compile(r"^\d{4}-(0[1-9]|1[0-2])$")
_QUARTER = re.compile(r"^\d{4}-Q[1-4]$", re.I)
_YEAR = re.compile(r"^\d{4}$")


def parse_periodo(periodo: str | None) -> Any:
    """``None`` | ``"2026-11"`` | ``"2026-Q3"`` | ``"2026"`` | ``"month:2026-11"`` -> valor para el motor."""
    if periodo is None or not str(periodo).strip():
        return None
    text = str(periodo).strip()
    if ":" in text:
        return text
    if _MONTH.match(text):
        return f"month:{text}"
    if _QUARTER.match(text):
        return f"quarter:{text.upper()}"
    if _YEAR.match(text):
        return f"year:{text}"
    raise ValueError("periodo inválido: usa AAAA-MM, AAAA-Qn o AAAA")


def _safe_text(text: str) -> str:
    """Tacha y verifica; si algo sobrevive, el texto completo se reemplaza."""
    redacted, _counts = regex_redact.redact(text)
    return verify.enforce(redacted)


def _deliver(tool: str, text: str) -> str:
    safe = _safe_text(text)
    outbound.record(f"{AGENT_PREFIX}:{tool}", DESTINATION, safe)
    return safe


def _dump(data: dict) -> str:
    data = {k: v for k, v in data.items() if k != "tx_refs"}
    return json.dumps(data, ensure_ascii=False, indent=2, default=str)


def _error(tool: str, message: str) -> str:
    return _deliver(tool, json.dumps({"error": message}, ensure_ascii=False))


def _no_data(engine: cq.QueryEngine) -> bool:
    return not engine.has_data


def resumen_dinero(periodo: str | None = None) -> str:
    """Ingresos, gastos, balance y fugas abiertas del periodo (por omisión, el mes más reciente)."""
    try:
        per = parse_periodo(periodo)
        engine = cq.QueryEngine()
        if _no_data(engine):
            return _error("resumen_dinero", "Todavía no hay movimientos cargados.")
        gastos = engine.spend("spend", period=per)
        ingresos = engine.spend("income", period=per)
        balance = engine.spend("balance", period=per)
        fugas = engine.leaks_summary("open")
    except (ValueError, KeyError) as exc:
        return _error("resumen_dinero", str(exc))
    return _deliver("resumen_dinero", _dump({
        "periodo": gastos["period"],
        "ingresos": ingresos["total"],
        "gastos": gastos["total"],
        "balance": balance["total"],
        "gastos_periodo_anterior": gastos["previous"]["total"],
        "fugas_abiertas": fugas["open_count"],
        "fugas_abiertas_anual": fugas["open_annual_total"],
    }))


def gasto(categoria: str | None = None, comercio: str | None = None, periodo: str | None = None) -> str:
    """Gasto total de una categoría o de un comercio en el periodo."""
    if bool(categoria) == bool(comercio):
        return _error("gasto", "Indica una categoría o un comercio, no ambos.")
    try:
        engine = cq.QueryEngine()
        if _no_data(engine):
            return _error("gasto", "Todavía no hay movimientos cargados.")
        out = engine.spend("spend", category=categoria or None, merchant=comercio or None,
                           period=parse_periodo(periodo))
    except (ValueError, KeyError) as exc:
        return _error("gasto", str(exc))
    return _deliver("gasto", _dump({
        "periodo": out["period"],
        "categoria": out["category"],
        "comercio": cq.safe_label(out["merchant"]) if out["merchant"] else None,
        "total": out["total"],
        "movimientos": out["count"],
        "periodo_anterior": out["previous"],
        "por_mes": out["by_month"],
    }))


def listar_fugas(estado: str | None = None) -> str:
    """Fugas de dinero detectadas; ``estado`` opcional (``open`` o un estado de fuga)."""
    try:
        engine = cq.QueryEngine()
        out = engine.leaks_summary(estado or None)
    except (ValueError, KeyError) as exc:
        return _error("listar_fugas", str(exc))
    items = [{k: v for k, v in i.items() if k != "tx_refs"} for i in out["items"][:MAX_ITEMS]]
    return _deliver("listar_fugas", _dump({
        "estado": out["status"], "total": out["count"], "abiertas": out["open_count"],
        "monto_anual": out["annual_total"], "monto_anual_abiertas": out["open_annual_total"], "fugas": items,
    }))


def proximos_cargos(dias: int = 30) -> str:
    """Cargos recurrentes esperados en los próximos ``dias`` días (1 a 120)."""
    try:
        engine = cq.QueryEngine()
        if _no_data(engine):
            return _error("proximos_cargos", "Todavía no hay movimientos cargados.")
        out = engine.upcoming(int(dias))
    except (ValueError, TypeError, KeyError) as exc:
        return _error("proximos_cargos", str(exc))
    items = [{k: v for k, v in i.items() if k != "leak_id"} for i in out["items"][:MAX_ITEMS]]
    return _deliver("proximos_cargos", _dump({
        "dias": out["days"], "desde": out["from"], "cargos": out["charges_count"],
        "total_cargos": out["charges_total"], "margen_mas_bajo": out["lowest_margin"], "movimientos": items,
    }))


def _block_text(block: Any) -> str:
    kind = getattr(block, "type", "")
    if kind == "text":
        return block.text
    if kind == "metric":
        delta = f" ({block.delta}{' ' + block.delta_label if block.delta_label else ''})" if block.delta else ""
        return f"{block.label}: {block.value}{delta}"
    if kind == "table":
        lines = [block.title] if block.title else []
        keys = [c.key for c in block.columns]
        lines.append(" | ".join(c.label for c in block.columns))
        lines += [" | ".join(str(r.get(k, "")) for k in keys) for r in block.rows]
        return "\n".join(lines)
    if kind == "chart":
        return f"{block.title}: " + ", ".join(
            f"{x} = {v}" for x, v in zip(block.x, block.series[0].data)) if block.series else block.title
    if kind == "leak":
        return f"Fuga {block.leak_id} · {block.merchant}: {block.summary} ({block.annual_amount} al año)"
    return ""  # sugerencias: no aportan al otro agente


def preguntar(pregunta: str) -> str:
    """Hace una pregunta en español al Consultor de Bond y devuelve el texto de sus bloques."""
    if not pregunta or not pregunta.strip():
        return _error("preguntar", "La pregunta está vacía.")
    try:
        answer = consultant.ask(pregunta.strip())
    except consultant.ConsultorPaused:
        return _error("preguntar", "El Consultor está en pausa.")
    text = "\n".join(t for t in (_block_text(b) for b in answer.blocks) if t)
    return _deliver("preguntar", text or "Sin respuesta.")


TOOLS: dict[str, Callable[..., str]] = {
    "resumen_dinero": resumen_dinero,
    "gasto": gasto,
    "listar_fugas": listar_fugas,
    "proximos_cargos": proximos_cargos,
    "preguntar": preguntar,
}
TOOL_NAMES = tuple(TOOLS)
COMMAND = f"{sys.executable} -m bond.mcp"


def build_server():
    """FastMCP con las herramientas de solo lectura (importa el SDK ``mcp`` aquí)."""
    from mcp.server.fastmcp import FastMCP

    server = FastMCP(SERVER_NAME)
    for name, fn in TOOLS.items():
        server.tool(name=name, description=(fn.__doc__ or "").strip())(fn)
    return server


def main() -> None:
    build_server().run(transport="stdio")


if __name__ == "__main__":
    main()
