# Agentes

Bond reparte el trabajo de un run entre agentes: el coordinador, el auditor (detecta y explica fugas), el negociador (decide y redacta correos) y el constructor (evalúa y publica mini-apps). Todos heredan de la misma clase base.

## Base

`bond.agents.base.Agent` y `bond.agents.tools` dan a cada agente lo mismo: herramientas registradas, el bucle de tool-use con Claude, eventos para el panel y un modo `dry` sin red.

### Ciclo de vida

`await agent.run(input)` hace siempre lo mismo:

1. Publica `started`, con `data = {"mode": "dry" | "live"}`.
2. Hace el trabajo:
   - **live** (hay `ANTHROPIC_API_KEY`): llama a `llm.run_tool_loop` con su `system_prompt_es`, sus herramientas y `already_redacted=True`, hasta 8 llamadas al modelo (`max_steps`).
   - **dry** (no hay clave): ejecuta el plan fijo de `dry_plan(input)`, paso por paso, sin red. Así la demo da siempre el mismo resultado.
3. Publica `decision` con la conclusión (`data = {"output": ...}`).
4. Publica `finished` y devuelve el `dict` de salida.

Si algo falla, publica `error` y lanza `AgentError`; la excepción original queda en `__cause__`. Ni el evento ni el `AgentError` repiten el texto de la excepción, que podría traer datos: solo su tipo y la herramienta.

### Eventos

Todos son `AgentEvent` del run, con `agent` igual al nombre del agente.

| Evento | Cuándo | `data` |
|---|---|---|
| `started` | al empezar | `{"mode"}` |
| `tool_call` | antes de cada herramienta | `{"tool", "input"}` (en live también `"step"`) |
| `tool_result` | después de cada herramienta | `{"tool", "output"}` (en live también `"is_error"`, `"step"`) |
| `decision` | al terminar el trabajo | `{"output"}` |
| `finished` | al final | `{}` |
| `error` | si algo falla (no se publica `finished`) | `{"error"}` y, si falló una herramienta en dry, `{"tool"}` |

Orden en un run sin fallas: `started`, (`tool_call`, `tool_result`) por cada herramienta, `decision`, `finished`.

`data` siempre es JSON: los `Decimal` se vuelven texto (`"1.50"`), las fechas ISO y los modelos Pydantic su `model_dump`. Si un valor mide más de 4000 caracteres, se reemplaza por `{"truncated": true, "chars": n}`.

En live, si una herramienta falla, `llm.run_tool_loop` le avisa al modelo para que corrija: se publica `tool_result` con `is_error: true` y el run sigue.

### Cómo un especialista registra sus herramientas

Las herramientas de negocio viven en el archivo de cada especialista, no en `base.py`. Una herramienta es una función síncrona que recibe argumentos con nombre y devuelve datos ya tachados:

```python
from bond.agents.base import Agent, DryStep
from bond.agents.tools import Tool, ToolRegistry


def lookup_cancel_steps(merchant: str) -> list[str]:
    return ["Entra a tu cuenta", "Ve a Suscripción", "Cancela el plan"]


TOOLS = ToolRegistry([
    Tool(
        name="lookup_cancel_steps",
        description_es="Pasos para dar de baja un comercio conocido.",
        schema={
            "type": "object",
            "properties": {"merchant": {"type": "string"}},
            "required": ["merchant"],
        },
        fn=lookup_cancel_steps,
    ),
])


class Negotiator(Agent):
    def dry_plan(self, input):
        return [DryStep("lookup_cancel_steps", {"merchant": input["merchant"]})]

    def dry_output(self, input, results):
        return {"text": f"Propongo cancelar {input['merchant']}", "steps": results["lookup_cancel_steps"]}


agent = Negotiator("negotiator", "Eres el negociador de Bond...", TOOLS, bus, run_id)
output = await agent.run({"merchant": "Canva"})
```

Reglas:

- `name` solo usa letras, dígitos, `_` y `-` (máximo 64), y no se repite en el registro.
- `schema` es un JSON Schema de tipo `object`. `ToolRegistry.to_llm_tools()` lo entrega al modelo como `{"name", "description", "input_schema"}`.
- Las funciones son síncronas: en live corren en un hilo de trabajo. Una función `async` se rechaza al crear la `Tool`.
- Un paso del plan dry puede depender de uno anterior: `DryStep("draft", lambda results: {"steps": results["lookup_cancel_steps"]})`.

Otros métodos que un especialista puede sobrescribir:

| Método | Para qué | Por omisión |
|---|---|---|
| `dry_plan(input)` | pasos del modo dry | obligatorio |
| `dry_output(input, results)` | salida del modo dry | `{"results": {herramienta: salida}}` |
| `build_prompt(input)` | mensaje para el modelo en live | el `input` como JSON |
| `parse_output(result)` | salida del modo live | `{"text", "tool_calls", "stop_reason"}` |
| `decision_message(output)` | frase del evento `decision` | `output["text"]` (máx. 280) |

Los atributos de clase `max_steps` (8) y `tier` (`"standard"`) también se pueden cambiar.

### Privacidad

En live, `run` manda el prompt al modelo con la guardia anti-PII apagada (`already_redacted=True`). Por eso el `input` de un agente y lo que devuelven sus herramientas deben ser datos del run que ya pasaron por `bond.privacy.pipeline` (transacciones tachadas, fugas, reportes), nunca líneas crudas del estado de cuenta.

## Registro, pausa y presupuesto

`bond.product.agents_registry` es el registro de los agentes de Bond (`coordinator`, `auditor`, `negotiator`, `builder` y `consultor`). `Agent.run` lo consulta antes de empezar y le avisa de cada evento que publica.

### Estado y métricas

- `status`: `idle`, `working` o `paused`. Se deriva de los eventos: `started` pone al agente en `working`; `finished`, `error`, `paused` y `budget_exhausted` lo regresan a `idle`. Un agente en pausa siempre aparece como `paused`.
- Métricas: número de decisiones, fugas encontradas y dinero detectado (suma de `annual_amount` de las fugas que traen las decisiones). `last_decisions` trae las 3 más recientes.
- La configuración (pausa y presupuesto) se guarda en la tabla `agent_config`. Los eventos recientes viven en memoria del proceso, y la actividad también incluye los eventos guardados en la tabla `events`.

### Pausa

`PATCH /v2/agents/{id}` con `{"paused": true}` pausa al agente; con `false` lo reanuda. Si un agente en pausa recibe un `run`, publica un evento `paused`, devuelve `{"skipped": "paused"}` y no hace nada más: el resto del run sigue. Un id desconocido responde `404 not_found`.

### Presupuesto de tokens

Cada agente tiene un presupuesto mensual, por omisión `BOND_AGENT_BUDGET_TOKENS` (200000), editable con `PATCH /v2/agents/{id}` y `{"budget_tokens": n}`. El uso sale del ledger (`bond.core.ledger`): tokens de entrada, salida y caché sumados de todos los runs del proceso. Al cambiar de mes el contador vuelve a cero. Cuando el uso alcanza el presupuesto, el agente publica `budget_exhausted` y corre en modo dry aunque haya clave; el run no se interrumpe.

### Actividad

`GET /v2/agents/activity?agent=&run_id=&limit=&offset=` devuelve los eventos de todas las corridas, los más recientes primero. `limit` va de 1 a 500 (50 por omisión) y `offset` pagina. Como `ActivityEntry.type` es parte del contrato congelado, `budget_exhausted` se muestra como `budget` y `paused` como `finished`; el mensaje dice que el agente se omitió.
