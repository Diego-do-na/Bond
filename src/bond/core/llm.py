"""Adaptador único hacia Claude: tool-use, JSON Schema, modo dry y guardia anti-PII.

`complete` hace una llamada::

    from bond.core.llm import complete

    r = complete("Resume la fuga en una frase", already_redacted=True,
                 run_id="run-1", agent="auditor", tier="light")
    r.text         # str
    r.usage        # {"input_tokens", "output_tokens", "cached_tokens"}

    schema = {"type": "object",
              "properties": {"replaceable": {"type": "boolean"}},
              "required": ["replaceable"]}
    complete("¿Se puede reemplazar?", json_schema=schema).json  # dict

`run_tool_loop` ejecuta herramientas de Python hasta la respuesta final::

    from bond.core.llm import run_tool_loop

    def lookup_cancel_steps(merchant: str) -> list:
        \"\"\"Pasos para dar de baja un comercio.\"\"\"
        return ["Entra a tu cuenta", "Cancela el plan"]

    r = run_tool_loop("¿Cómo cancelo Canva?",
                      {"lookup_cancel_steps": lookup_cancel_steps},
                      on_step=print, run_id="run-1", agent="negotiator")
    r.text, r.tool_calls, r.stop_reason

El `input_schema` de cada herramienta se deduce de la firma de la función y la
descripción de su docstring. Para declararlos a mano (anidados, `enum`, etc.)
usa `tool_specs=[{"name", "description", "input_schema"}]`.

Las dos funciones son síncronas; desde código async usa `asyncio.to_thread`.

Guardia anti-PII
----------------
Con `already_redacted=False` (default), todo lo que saldría a la nube (prompt,
`system`, herramientas, schema y resultados de herramientas) se revisa y se
lanza `PIIGuardError`, sin llamar a la red, si contiene 10 o más dígitos
seguidos, un `@`, o un patrón RFC o CURP. La revisión aplica igual en modo dry.

`already_redacted=True` apaga la guardia por completo. Pásalo SOLO con texto que
salió de `bond.privacy.pipeline`. La guardia es una red de seguridad, no un
tachado: no detecta nombres ni números separados por espacios. También puede
dar falsos positivos (un float como 0.30000000000000004 o un id hexadecimal
con 10 dígitos seguidos); redondea o usa montos `Decimal` antes de enviar.

Modos y modelos
---------------
Modo avión (`BOND_AIRPLANE=1` o `bond.privacy.outbound.set_airplane(True)`):
`complete` responde como dry, emite un aviso en el log y nunca toca la red.
Cada llamada live deja una entrada en `outbound_log` (caracteres y vista
previa tachada de 120).

Sin `ANTHROPIC_API_KEY` el modo es `dry`: sin red y determinista. Con
`json_schema` devuelve un objeto de ejemplo que cumple el schema, más
`"stub": true`; si no, con `tools` devuelve `"[dry]"` y cero tool_calls; si no,
el prompt truncado.

En modo live el modelo depende de `tier`: `BOND_LLM_MODEL_LIGHT` (haiku),
`BOND_LLM_MODEL_STANDARD` (si falta, `BOND_LLM_MODEL`; sonnet) y
`BOND_LLM_MODEL_HEAVY` (opus). `max_tokens` incluye el razonamiento del modelo.

La salida estructurada exige objetos cerrados: un `{"type": "object"}` sin
`properties` solo puede regresar `{}`.
"""
from __future__ import annotations

import inspect
import json
import logging
import os
import re
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from typing import Any, get_origin

import anthropic

from bond.core.config import Settings, get_settings
from bond.core.ledger import Ledger
from bond.privacy import outbound

logger = logging.getLogger(__name__)

TIMEOUT_SECONDS = 60.0
MAX_RETRIES = 3
BACKOFF_SECONDS = 1.0
DRY_TEXT = "[dry]"
DRY_PROMPT_CHARS = 500
NO_RUN_ID = "no-run"

DEFAULT_MODELS = {
    "light": "claude-haiku-5-5",
    "standard": "claude-sonnet-5-5",
    "heavy": "claude-opus-5-5",
}

_MONTH_DAY = r"(?:0[1-9]|1[0-2])(?:0[1-9]|[12]\d|3[01])"
_PII_PATTERNS = (
    ("10+ dígitos seguidos", re.compile(r"\d{10,}")),
    ("correo o '@'", re.compile(r"@")),
    (
        "CURP",
        re.compile(rf"(?<![A-ZÑ0-9])[A-ZÑ]{{4}}\d{{2}}{_MONTH_DAY}[HMX][A-ZÑ]{{5}}[A-Z0-9]\d(?![A-Z0-9])", re.I),
    ),
    (
        "RFC",
        re.compile(rf"(?<![A-ZÑ&0-9])[A-ZÑ&]{{3,4}}-?\d{{2}}{_MONTH_DAY}-?[A-Z0-9]{{3}}(?![A-Z0-9])", re.I),
    ),
)


class PIIGuardError(ValueError):
    """El texto parece contener datos personales sin tachar. El mensaje no los repite."""


class LLMError(RuntimeError):
    """La llamada a Claude falló o no devolvió una respuesta utilizable."""


@dataclass
class LLMResult:
    text: str = ""
    json: Any = None
    tool_calls: list[dict] = field(default_factory=list)  # {"id", "name", "input"}
    usage: dict[str, int] = field(
        default_factory=lambda: {"input_tokens": 0, "output_tokens": 0, "cached_tokens": 0}
    )
    stop_reason: str = "end_turn"


def complete(
    prompt: str,
    *,
    system: str | None = None,
    tools: list[dict] | None = None,
    json_schema: dict | None = None,
    tier: str = "standard",
    already_redacted: bool = False,
    run_id: str | None = None,
    agent: str = "system",
    max_tokens: int = 2048,
) -> LLMResult:
    """Una llamada al modelo. Ver la docstring del módulo.

    Lanza `PIIGuardError` (guardia), `LLMError` (fallo de la API, o respuesta
    rechazada/truncada cuando se pidió `json_schema`) y `ValueError` (tier).
    """
    _check_tier(tier)
    if not already_redacted:
        _guard(prompt, system, tools, json_schema)
    result, _ = _call(
        [{"role": "user", "content": prompt}],
        system=system,
        tools=tools,
        json_schema=json_schema,
        tier=tier,
        run_id=run_id,
        agent=agent,
        max_tokens=max_tokens,
    )
    return result


def run_tool_loop(
    prompt: str,
    tools: Mapping[str, Callable[..., Any]],
    max_steps: int = 8,
    *,
    on_step: Callable[[dict], None] | None = None,
    tool_specs: list[dict] | None = None,
    system: str | None = None,
    tier: str = "standard",
    already_redacted: bool = False,
    run_id: str | None = None,
    agent: str = "system",
    max_tokens: int = 2048,
) -> LLMResult:
    """Ejecuta tool-use hasta que el modelo conteste sin pedir herramientas.

    `max_steps` es el máximo de llamadas al modelo. El resultado trae el texto
    final, todas las herramientas ejecutadas en `tool_calls` y el uso sumado.
    Si se agotan los pasos, `stop_reason == "max_steps"` y las herramientas
    pedidas en la última llamada no se ejecutan.

    `on_step` recibe dicts con `step` y `type`: `tool_call` (`name`, `input`),
    `tool_result` (`name`, `output`, `is_error`), `final` (`text`) o `max_steps`.

    Un error dentro de una herramienta se reporta al modelo solo con el nombre
    de la excepción. `PIIGuardError` siempre se propaga.
    """
    _check_tier(tier)
    if max_steps < 1:
        raise ValueError("max_steps debe ser al menos 1")
    specs = _tool_specs(tools, tool_specs)
    if not already_redacted:
        _guard(prompt, system, specs)

    emit = on_step or (lambda step: None)
    messages: list[dict] = [{"role": "user", "content": prompt}]
    executed: list[dict] = []
    usage = LLMResult().usage

    for step in range(1, max_steps + 1):
        result, content = _call(
            messages,
            system=system,
            tools=specs,
            json_schema=None,
            tier=tier,
            run_id=run_id,
            agent=agent,
            max_tokens=max_tokens,
        )
        for key, value in result.usage.items():
            usage[key] += value

        if result.stop_reason != "tool_use" or not result.tool_calls:
            emit({"step": step, "type": "final", "text": result.text})
            return LLMResult(result.text, None, executed, usage, result.stop_reason)
        if step == max_steps:
            break

        replies = []
        for call in result.tool_calls:
            emit({"step": step, "type": "tool_call", "name": call["name"], "input": call["input"]})
            output, is_error = _run_tool(tools, call)
            content_text = _serialize(output)
            if not already_redacted:
                _guard(content_text)
            executed.append(call)
            emit({"step": step, "type": "tool_result", "name": call["name"], "output": output, "is_error": is_error})
            replies.append(
                {"type": "tool_result", "tool_use_id": call["id"], "content": content_text, "is_error": is_error}
            )
        # El contenido del asistente se reenvía intacto (incluye bloques de razonamiento).
        messages = [*messages, {"role": "assistant", "content": content}, {"role": "user", "content": replies}]

    emit({"step": max_steps, "type": "max_steps"})
    return LLMResult(result.text, None, executed, usage, "max_steps")


# --- Guardia -----------------------------------------------------------------


def _guard(*parts: Any) -> None:
    for part in parts:
        if part is None:
            continue
        text = part if isinstance(part, str) else _serialize(part)
        for label, pattern in _PII_PATTERNS:
            if pattern.search(text):
                raise PIIGuardError(f"Texto sin tachar bloqueado antes de salir a internet ({label}).")


# --- Llamada -----------------------------------------------------------------


def _check_tier(tier: str) -> None:
    if tier not in DEFAULT_MODELS:
        raise ValueError(f"tier debe ser uno de {', '.join(DEFAULT_MODELS)}")


def _model_for(tier: str, settings: Settings) -> str:
    # get_settings() ya cargó .env en os.environ.
    chosen = os.environ.get(f"BOND_LLM_MODEL_{tier.upper()}", "").strip()
    if chosen:
        return chosen
    return settings.bond_llm_model if tier == "standard" else DEFAULT_MODELS[tier]


def _call(
    messages: list[dict],
    *,
    system: str | None,
    tools: list[dict] | None,
    json_schema: dict | None,
    tier: str,
    run_id: str | None,
    agent: str,
    max_tokens: int,
) -> tuple[LLMResult, list]:
    """Devuelve el resultado y los bloques de contenido del asistente."""
    settings = get_settings()
    airplane = outbound.is_airplane()
    if airplane and settings.anthropic_api_key:
        logger.warning("Modo avión activo: la llamada a Claude se atiende en modo dry y no sale a la red.")
    if airplane or settings.llm_mode == "dry":
        Ledger.get().record(run_id or NO_RUN_ID, agent, "dry", 0, 0)
        return _dry_result(messages[0]["content"], tools, json_schema), []

    model = _model_for(tier, settings)
    request: dict[str, Any] = {"model": model, "max_tokens": max_tokens, "messages": messages}
    if system:
        request["system"] = system
    if tools:
        request["tools"] = tools
    if json_schema is not None:
        # Salida estructurada: los modelos 5.5 no aceptan forzar tool_choice.
        request["output_config"] = {
            "format": {"type": "json_schema", "schema": anthropic.transform_schema(json_schema)}
        }

    sent = "\n".join(_serialize(part) for part in (system, messages, tools, json_schema) if part)
    outbound.record(agent, "claude", sent)
    response = _send(settings.anthropic_api_key, request)

    raw = response.usage
    cached = getattr(raw, "cache_read_input_tokens", None) or 0
    written = getattr(raw, "cache_creation_input_tokens", None) or 0
    usage = {"input_tokens": raw.input_tokens + written, "output_tokens": raw.output_tokens, "cached_tokens": cached}
    Ledger.get().record(run_id or NO_RUN_ID, agent, model, **usage)

    result = LLMResult(
        text="".join(block.text for block in response.content if block.type == "text"),
        tool_calls=[
            {"id": block.id, "name": block.name, "input": block.input}
            for block in response.content
            if block.type == "tool_use"
        ],
        usage=usage,
        stop_reason=response.stop_reason,
    )
    if json_schema is not None and result.stop_reason != "tool_use":
        if result.stop_reason in ("refusal", "max_tokens"):
            raise LLMError(f"Claude no completó el JSON (stop_reason={result.stop_reason}).")
        try:
            result.json = json.loads(result.text)
        except json.JSONDecodeError:
            raise LLMError("Claude devolvió un JSON inválido.") from None
    return result, response.content


def _send(api_key: str, request: dict) -> Any:
    """Llama a la API con hasta `MAX_RETRIES` reintentos y backoff exponencial."""
    client = anthropic.Anthropic(api_key=api_key, timeout=TIMEOUT_SECONDS, max_retries=0)
    for attempt in range(MAX_RETRIES + 1):
        try:
            return client.messages.create(**request)
        except anthropic.APIError as exc:
            status = getattr(exc, "status_code", None)
            retryable = isinstance(exc, anthropic.APIConnectionError) or (
                status is not None and (status in (408, 409, 429) or status >= 500)
            )
            if not retryable or attempt == MAX_RETRIES:
                detail = f"{type(exc).__name__}, status={status}"
                raise LLMError(f"Falló la llamada a Claude ({detail}).") from exc
            time.sleep(BACKOFF_SECONDS * 2**attempt)


# --- Modo dry ----------------------------------------------------------------


def _dry_result(prompt: str, tools: list[dict] | None, json_schema: dict | None) -> LLMResult:
    if json_schema is not None:
        value = _example(json_schema, json_schema)
        if isinstance(value, dict):
            value["stub"] = True
        return LLMResult(text=_serialize(value), json=value)
    return LLMResult(text=DRY_TEXT if tools else prompt[:DRY_PROMPT_CHARS])


def _example(schema: Any, root: dict, depth: int = 0) -> Any:
    """Valor de ejemplo determinista para el subconjunto usual de JSON Schema."""
    if not isinstance(schema, dict) or depth > 8:
        return None
    if "$ref" in schema:
        target: Any = root
        for key in schema["$ref"].lstrip("#/").split("/"):
            target = target[key]
        return _example(target, root, depth + 1)
    if "const" in schema:
        return schema["const"]
    if schema.get("enum"):
        return schema["enum"][0]
    for key in ("anyOf", "oneOf"):
        if schema.get(key):
            options = [o for o in schema[key] if o.get("type") != "null"] or schema[key]
            return _example(options[0], root, depth + 1)
    if schema.get("allOf"):
        merged: dict = {}
        for part in schema["allOf"]:
            value = _example(part, root, depth + 1)
            if not isinstance(value, dict):
                return value
            merged.update(value)
        return merged

    kind = schema.get("type")
    if isinstance(kind, list):
        kind = next((k for k in kind if k != "null"), "null")
    if kind == "object" or "properties" in schema:
        return {name: _example(sub, root, depth + 1) for name, sub in schema.get("properties", {}).items()}
    if kind == "array":
        item = schema.get("items", {})
        return [_example(item, root, depth + 1) for _ in range(max(1, schema.get("minItems", 1)))]
    if kind == "string":
        formats = {"date": "2026-01-01", "date-time": "2026-01-01T00:00:00Z"}
        text = formats.get(schema.get("format"), "ejemplo")
        return text.ljust(schema.get("minLength", 0), "x")[: schema.get("maxLength")]
    if kind in ("integer", "number"):
        return schema.get("minimum", min(0, schema.get("maximum", 0)))
    if kind == "boolean":
        return False
    return None


# --- Herramientas ------------------------------------------------------------

_JSON_TYPES = {str: "string", int: "integer", float: "number", bool: "boolean", list: "array", dict: "object"}


def _tool_specs(tools: Mapping[str, Callable], overrides: list[dict] | None) -> list[dict]:
    declared = {spec["name"]: spec for spec in overrides or []}
    unknown = declared.keys() - tools.keys()
    if unknown:
        raise ValueError(f"tool_specs sin función: {', '.join(sorted(unknown))}")
    return [declared.get(name) or _spec_from_function(name, fn) for name, fn in tools.items()]


def _spec_from_function(name: str, fn: Callable) -> dict:
    properties: dict[str, dict] = {}
    required: list[str] = []
    for param in inspect.signature(fn, eval_str=True).parameters.values():
        if param.kind in (param.VAR_POSITIONAL, param.VAR_KEYWORD):
            continue
        kind = _JSON_TYPES.get(get_origin(param.annotation) or param.annotation)
        properties[param.name] = {"type": kind} if kind else {}
        if param.default is param.empty:
            required.append(param.name)
    return {
        "name": name,
        "description": inspect.getdoc(fn) or name,
        "input_schema": {"type": "object", "properties": properties, "required": required},
    }


def _run_tool(tools: Mapping[str, Callable], call: dict) -> tuple[Any, bool]:
    fn = tools.get(call["name"])
    if fn is None:
        return "Herramienta desconocida.", True
    try:
        return fn(**call["input"]), False
    except PIIGuardError:
        raise
    except Exception as exc:  # el modelo puede corregir; el detalle podría traer datos
        return f"La herramienta falló ({type(exc).__name__}).", True


def _serialize(value: Any) -> str:
    if isinstance(value, str):
        return value
    return json.dumps(value, ensure_ascii=False, default=_jsonable)


def _jsonable(value: Any) -> Any:
    if hasattr(value, "model_dump"):
        return value.model_dump(mode="json")
    return str(value)
