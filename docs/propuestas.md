# Propuestas: "Bond notó"

Bond revisa tus movimientos, tus fugas y tus preguntas, y te deja propuestas en la
campana. Todo se calcula en tu equipo (modo `dry` funciona sin red ni claves) y
ninguna propuesta guarda descripciones de movimientos.

Código: `src/bond/product/proposals.py`. API: `src/bond/api/v2/routes_proposals.py`.

## Cuándo se generan

- Al terminar un run (`proposals.on_run_finished(run_id, leaks_found)`).
- Cada semana, en el scheduler (`weekly`). El callback solo se registra mientras haya
  movimientos en el espacio de trabajo (`proposals.sync_weekly()`).
- Al abrir `GET /v2/proposals` (regenera antes de responder; nunca falla).

## Tipos

| Tipo | Aparece cuando | `key` | `payload` |
|---|---|---|---|
| `upcoming_charge` | una fuga abierta (`detected`, `proposed` o `sent`) se cobra en ≤ 7 días, contando hoy | `upcoming_charge:{leak_id}:{fecha}` | `leak_id`, `date`, `amount`, `route` |
| `anomaly` | hay cargos atípicos (z robusto) en el mes del último movimiento; máximo 3 | `anomaly:{tx_id}` | `tx_id`, `merchant`, `date`, `amount`, `expected`, `route` |
| `new_leak` | el último run encontró una fuga abierta que ningún run anterior tenía; máximo 3, las de mayor monto anual | `new_leak:{kind}:{comercio}` | `leak_id`, `kind`, `monthly_amount`, `annual_amount`, `route` |
| `budget` | un agente (de Bond o propio) usó ≥ 80 % de su presupuesto de tokens del mes | `budget:{agent_id}:{YYYY-MM}` | `agent_id`, `used_pct`, `route` |
| `create_agent` | la misma intención + comercio/categoría se preguntó 3 veces o más en 14 días | `create_agent:{merchant\|category}:{nombre}` | `spec` (prellenada), `target`, `threshold`, `asked` |

"Hoy" para `upcoming_charge` y `anomaly` es la fecha del último movimiento, así los
resultados son reproducibles con un estado de cuenta fijo.

### `create_agent`

Ejemplo: "Veo que preguntas seguido por Uber. ¿Creo un agente que te avise si pasa de
$1,500.00?". El umbral es el percentil 75 del gasto mensual de ese comercio o categoría,
redondeado a la centena más cercana (mínimo $100). La `spec` es un `CustomAgentSpec`
con `trigger: on_upload`, `effect: notify` y permisos `["read"]`. Si ya existe un agente
propio con ese mismo objetivo, no se propone otro.

## Aceptar

`POST /v2/proposals/{id}/accept` responde `ProposalResult` con `result.route` y:

| Tipo | `result` |
|---|---|
| `upcoming_charge`, `new_leak` | `action: open_leak`, `leak_id`; abre `#/fugas/{leak_id}` |
| `anomaly` | `action: open_anomaly`, `tx_id`; abre `#/dinero` |
| `budget` | `action: open_agent`, `agent_id`; abre `#/agentes/{id}` |
| `create_agent` | `action: agent_created`, `agent_id`, `paused: true`; el agente queda **en pausa** hasta que lo reanudes en la UI (`PATCH /v2/agents/{id} {"paused": false}`) |

Una propuesta que ya no está abierta responde `409 invalid_transition`; un id inexistente
`404 not_found`.

## Descartar y suprimir

`POST /v2/proposals/{id}/dismiss` con cuerpo opcional `{"suppress": bool}`:

- `suppress: false` (por defecto): la propuesta se cierra y su `key` se pospone 7 días
  (contados desde que se creó). Pasado ese tiempo puede volver a aparecer si la
  condición sigue cumpliéndose.
- `suppress: true` ("no vuelvas a sugerir"): se guarda la `key` en
  `proposal_suppression` y esa propuesta no se genera nunca más.

Las propuestas abiertas o aceptadas también bloquean su `key`: no hay duplicados.
