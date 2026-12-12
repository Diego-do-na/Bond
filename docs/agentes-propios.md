# Agentes propios

Un agente propio es una regla declarativa (`CustomAgentSpec`, ver
`docs/contratos-v2.md`) con un **disparador**, **una condición** sobre una métrica
permitida y un **efecto**. Nunca ejecuta acciones: solo avisa (`notify`) o deja una
propuesta en «Bond notó» (`propose`). Enviar correos sigue requiriendo
`confirm_token`.

Código: `src/bond/product/custom_agents.py`. Rutas: `src/bond/api/v2/routes_agents.py`.

## Flujo

1. `POST /v2/agents/draft {"text": "…"}` → `AgentDraft {spec, yaml, explain, warnings}`.
2. `POST /v2/agents/{id}/backtest {"spec": …}` prueba la spec contra el historial
   (sirve con una spec sin guardar; el `id` puede ser cualquiera).
3. `POST /v2/agents` con la spec (o `{"spec": …}`) → `201 AgentInfo` con id `ag-…`.
4. El agente aparece en `GET /v2/agents`, se pausa o cambia de presupuesto con
   `PATCH /v2/agents/{id}` y deja su bitácora en `GET /v2/agents/activity?agent=ag-…`.
5. `DELETE /v2/agents/{id}` → `204` (`409 builtin_agent` para los agentes de Bond).

## Validación estricta

`422 validation_error` si:

- `effect` no es `notify` o `propose`, o hay campos extra (`action`, etc.);
- `permissions` no es ⊆ `[read, propose]`, falta `read`, o `effect: propose` sin
  el permiso `propose`;
- la métrica no es una de `category_spend | merchant_spend | new_leak_kind |
  anomaly | subscription_price`;
- `category_spend` con una categoría fuera de la taxonomía, `new_leak_kind` con
  un tipo de fuga desconocido, `merchant_spend` sin comercio, o una métrica de
  gasto sin `threshold`; montos negativos.

## Métricas

La ventana es el mes calendario, o el trimestre calendario hasta ese mes
(`window: quarter`).

| Métrica | `target` | Valor |
|---|---|---|
| `category_spend` | categoría o `null` (todo) | suma de cargos de la categoría |
| `merchant_spend` | comercio | suma de cargos cuyo comercio o descripción contiene el texto (sin mayúsculas ni acentos) |
| `subscription_price` | comercio o `null` | mayor subida mes contra mes de un cargo recurrente |
| `anomaly` | comercio, categoría o `null` | suma de cargos con z robusto > 3.5 |
| `new_leak_kind` | tipo de fuga o `null` | suma mensual de fugas nuevas; con `threshold: null` basta con una |

## Disparadores

- `on_upload`: al terminar cada run (hook al final de `agents/runs.py`).
- `on_leak`: al terminar un run que encontró fugas. «Nueva» = que el agente no
  ha reportado todavía.
- `weekly`: callback `weekly` del scheduler (`product/scheduler.py`), registrado
  mientras exista algún agente semanal activo.

En vivo se evalúa el mes de la transacción más reciente. Cada agente dispara una
vez por periodo (y por semana en `weekly`): las propuestas se deduplican por
`key = custom:{id}:{periodo}`. Los agentes pausados no corren.

## Gramática soportada (modo dry)

Sin clave ni red, el borrador sale de plantillas por regex, en este orden:

| Frase (ejemplo) | Resultado |
|---|---|
| «Negocia retención con Netflix si sube» | `subscription_price`, target `Netflix`, `propose` |
| «Alerta si hay una fuga nueva» / «… por comisiones» | `on_leak`, `new_leak_kind`, target `null` / `avoidable_fee` |
| «Mándame un resumen semanal» | `weekly`, `category_spend` total `gte 0.00` |
| «Vigila mis suscripciones y avísame si sube alguna» | `subscription_price`, `gt 0.00` |
| «Avísame si hay un cargo raro en Comida» | `anomaly` |
| «Avísame si gasto en Uber pasa de $1,500 al mes» | `merchant_spend` Uber `gt 1500.00` |
| «Avísame si gasto más de 4000 en súper» | `category_spend` Súper `gt 4000.00` |

- Montos: `$1,500`, `1500.50`, `4 mil`, `3k`.
- Operador: «menos de / baja de» → `lt`; «al menos / o más» → `gte`; si no, `gt`.
- Ventana: «trimestre» → `quarter`; si no, `month`.
- «negocia / retención / propón» → `effect: propose` con permisos `[read, propose]`.
- Categorías: súper, despensa, comida, restaurantes, transporte, gasolina,
  servicios, luz, suscripciones, salud, farmacia, compras, educación, comisiones…
  Cualquier otra palabra después de «en» se toma como comercio.

Si nada coincide, `422` con ejemplos. En modo live el texto pasa por
`bond.privacy.pipeline` y va a Claude con `json_schema`; la respuesta se valida
igual y, si falla, se usan las plantillas.

## Ejemplos YAML

```yaml
# Agente propio de Bond: solo lee y avisa o propone, nunca ejecuta acciones.
name: "Vigía de Uber"
goal: "Avisarme si el gasto en Uber pasa de $1,500.00 al mes"
trigger: on_upload
condition:
  metric: merchant_spend
  target: "Uber"
  op: gt
  threshold: "1500.00"
  window: month
effect: notify
permissions: [read]
```

```yaml
name: "Negociador de Netflix"
goal: "Proponer negociar retención si Netflix sube de precio"
trigger: on_upload
condition:
  metric: subscription_price
  target: "Netflix"
  op: gt
  threshold: "0.00"
  window: month
effect: propose
permissions: [read, propose]
```

```yaml
name: "Alerta de fugas nuevas"
goal: "Avisarme si aparece una fuga nueva"
trigger: on_leak
condition:
  metric: new_leak_kind
  target: null
  op: gte
  threshold: null
  window: month
effect: notify
permissions: [read]
```

## Prueba contra el historial

`backtest(spec)` recorre cada mes del workspace y devuelve
`{"hits": [{"period": "2026-07", "value": "1600.00", "would_fire": true}], "fired_count": 3}`.
En `new_leak_kind` una fuga cuenta en el mes de su primera evidencia.

## Efectos

- `propose`: fila en `proposal` (`kind`: `budget` para gasto, `anomaly`,
  `new_leak` para suscripciones y fugas), `payload` con `agent_id`, `period`,
  `metric`, `target`, `value`, `threshold` (y `leak_ids`).
- `notify`: notificación en memoria (`custom_agents.notifications()`) más una
  entrada `decision` en la actividad del agente.

Los mensajes solo llevan el comercio o categoría que escribió el usuario, montos
y periodos; nunca descripciones de movimientos.
