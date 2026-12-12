# Contratos v2 (congelados)

Este documento es normativo para la API v2, los tipos compartidos y las tablas
nuevas. Lo complementa `docs/spec-v2.md` (producto) y lo implementan:

| Capa | Archivo |
|---|---|
| Esquemas Pydantic | `src/bond/api/v2/schemas.py` |
| Routers (uno por área) | `src/bond/api/v2/routes_*.py`, registrados en `bond.api.app` |
| Tablas ORM | `src/bond/product/tables.py` (sobre `bond.core.storage.Base`) |
| Enums de dominio | `src/bond/core/models.py` (`LeakKind`, `LeakStatus`) |
| Espejo TypeScript | `web/src/api/v2/types.ts` |
| Cliente real / falso | `web/src/api/v2/client.ts` / `web/src/api/v2/mock.ts` |
| Fixtures compartidas | `web/src/api/v2/fixtures/*.json` |
| Prueba del contrato | `tests/test_api_v2_contract.py` |

> **El contrato está congelado: cambios solo por una tarea nueva.** Si una
> implementación necesita otro campo, se deja anotado en el handoff y se pide
> una tarea de contrato; no se edita a mano ni el esquema, ni el espejo TS, ni
> las fixtures.

Mientras un área no se implementa, sus rutas responden
`501 {"error": {"code": "not_implemented", "message": "…"}}`. Quien la
implemente reemplaza `not_implemented()` por la lógica real y mantiene las
firmas.

## 1. Convenciones

- **Money**: cadena decimal con exactamente 2 lugares, `"1099.00"`. Positivo =
  cargo (sale dinero), negativo = abono/ingreso. En Python es `Decimal`
  (`schemas.Money`); rechaza `float` y cadenas sin 2 decimales.
- Fechas `YYYY-MM-DD`; fechas-hora ISO 8601 con zona (`2026-12-09T20:10:00-06:00`).
- Listas siempre envueltas: `{"items": [...]}`.
- IDs: fugas `LK-001`, conversaciones `cv-…`, turnos `cv-…-tN`, widgets
  `wg-…`, propuestas `pr-…`, agentes propios `ag-…`, apps `app-…`,
  anomalías `AN-…`. Agentes de Bond: `coordinator`, `auditor`, `negotiator`,
  `builder`, `consultor`.
- Texto al usuario en español de México. Ningún texto libre sin tachar sale
  del equipo (ver §6).
- Categorías (taxonomía fija, `Category`): Comida, Súper, Transporte,
  Servicios, Suscripciones, Entretenimiento, Salud, Compras, Educación,
  Comisiones, Transferencias, Ingresos, Otros.

### 1.1 Errores (formato v1)

```json
{"error": {"code": "not_found", "message": "La fuga no existe."}}
```

| HTTP | code | Cuándo |
|---|---|---|
| 400 | `bad_request` / `confirm_required` | solicitud mal formada; `DELETE /v2/data` sin `confirm=BORRAR` |
| 403 | `demo_disabled` | `/v2/demo/reset` sin `BOND_DEMO=1` |
| 404 | `not_found` | recurso inexistente (fuga, widget, agente, app, conversación…) |
| 404 | `no_data` | el periodo pedido no tiene movimientos |
| 409 | `invalid_transition` | cambio de estado de fuga no permitido (§3.2) |
| 409 | `builtin_agent` | borrar un agente de Bond |
| 422 | `validation_error` | cuerpo/query inválidos (mensaje en español, sin eco de la entrada) |
| 422 | `invalid_period` | `ref` no corresponde a `period` |
| 500 | `internal_server_error` | error inesperado; nunca incluye detalles |
| 501 | `not_implemented` | ruta del contrato aún sin implementar |

El cliente web (`client.ts` y `mock.ts`) convierte todo esto en
`BondApiError(message, status, code)`; un fallo de red es `status 0`,
`code "network_error"`.

## 2. Tipos

Los ejemplos completos y coherentes viven en `web/src/api/v2/fixtures/`; aquí
va la forma de cada tipo.

### Period

```json
{"kind": "month", "ref": "2026-11"}      // month   → "YYYY-MM"
{"kind": "quarter", "ref": "2026-Q4"}    // quarter → "YYYY-Qn"
{"kind": "year", "ref": "2026"}          // year    → "YYYY"
```

En query se manda como `?period=quarter&ref=2026-Q4`. Sin `period` se usa
`month`; sin `ref`, el periodo que contiene la transacción más reciente del
workspace.

### Explain (los 3 niveles de "¿Cómo lo calculé?")

```json
{
  "short": "Sumé 9 cargos de Comida de octubre y noviembre.",
  "detail": "Tomé los cargos con categoría Comida (corregida o del clasificador) del 1 de octubre al 30 de noviembre de 2026.",
  "method": "Interpreté la pregunta con reglas (intención + categoría + periodo) y sumé los movimientos.",
  "trace": [
    {"step": 1, "tool": "consultor.parse", "input": {"question": "…"}, "output_summary": "intent=spend_total", "ms": 3},
    {"step": 2, "tool": "workspace.query", "input": {"category": "Comida", "period": "quarter:2026-Q4"}, "output_summary": "9 movimientos", "ms": 6}
  ]
}
```

`trace[].input` nunca lleva texto libre sin tachar.

### Overview

```json
{
  "period": {"kind": "month", "ref": "2026-11"},
  "detected_annual": "29044.00",
  "detected_monthly": "2877.75",
  "confirmed_annual": "20863.00",
  "achieved_annual": "499.00",
  "leaks_open": 8,
  "actions_pending": 3,
  "next_avoidable": {"merchant": "Canva", "amount": "149.00", "date": "2026-12-14", "leak_id": "LK-003"}
}
```

- `detected_*`: fugas que no están `ignored`.
- `confirmed_annual`: `sent`, `resolved` y `resolved_verified`.
- `achieved_annual`: solo `resolved_verified` (ahorro conseguido).
- `leaks_open`: `detected` + `proposed` + `sent`. `actions_pending`: `proposed`.
- `next_avoidable`: el próximo cargo de una fuga abierta, o `null`.

(Las cifras exactas del ejemplo son las de `fixtures/overview.json`.)

### LeakStatus y LeakKind

`LeakStatus`: `detected → proposed → sent → resolved | ignored`, y
`resolved_verified` (solo lo pone el sistema cuando un estado de cuenta
posterior confirma que el cargo desapareció).

`LeakKind` = v1 (`ghost_subscription`, `price_increase`, `duplicate_charge`,
`avoidable_fee`) + v2 (`free_trial_converted`, `fx_fee`,
`overlapping_service`).

### LeakV2 = Leak v1 + estado

```json
{
  "id": "LK-009", "kind": "free_trial_converted", "merchant": "Duolingo",
  "monthly_amount": "229.00", "annual_amount": "2748.00", "confidence": 0.9,
  "evidence": ["<tx_id>", "<tx_id>"], "summary": "Tu prueba de Duolingo Super ($10.00 el 21 de septiembre) se convirtió en $229.00 al mes.",
  "details": {"trial_date": "2026-09-21", "trial_amount": "10.00", "first_full_date": "2026-10-05", "days": 14},
  "status": "detected", "status_changed_at": "2026-12-01T09:00:00-06:00",
  "calibrated_confidence": 0.87,
  "explain": {"short": "…", "detail": "…", "method": "Cargo ≤ $10 seguido de cargo completo del mismo comercio a 6–31 días.", "trace": []},
  "timeline": [{"date": "2026-10-05", "amount": "229.00", "tx_id": "<tx_id>"}],
  "ease": 1
}
```

`ease`: 1 = más fácil de resolver (cancelar en línea), 3 = más difícil
(negociar con el banco). `timeline` va en orden cronológico.

### AnswerBlock (unión discriminada por `type`)

```json
{"type": "text", "text": "Llevas $1,204.44 en comida este trimestre…", "tx_refs": ["<tx_id>"]}
{"type": "metric", "label": "Comida · 2026-T4", "value": "1204.44", "unit": "MXN", "delta": "-310.20", "delta_label": "contra 2026-T3", "tx_refs": ["<tx_id>"]}
{"type": "chart", "title": "Comida por mes", "kind": "bar", "unit": "MXN", "x": ["2026-10", "2026-11"], "series": [{"name": "Comida", "data": [186.13, 309.75]}]}
{"type": "table", "title": "Top comercios", "columns": [{"key": "comercio", "label": "Comercio", "format": "text"}, {"key": "monto", "label": "Total", "format": "money"}], "rows": [{"comercio": "Walmart", "monto": "15786.62"}], "tx_refs": []}
{"type": "leak", "leak_id": "LK-001", "kind": "ghost_subscription", "merchant": "Sports World", "annual_amount": "13188.00", "status": "sent", "summary": "…"}
{"type": "suggestion", "text": "¿Y el trimestre pasado?", "action": "ask", "value": "¿y el trimestre pasado?"}
```

- `metric.unit` y `chart.unit`: `MXN | count | pct`. `metric.value` es cadena
  numérica (Money si `MXN`).
- `chart.kind`: `bar | line | donut`; cada serie tiene un valor por etiqueta de
  `x` (números, no cadenas, para graficar directo).
- `table.columns[].format`: `text | money | date | count | pct`.
- `suggestion.action`: `ask` (value = pregunta), `open` (value = ruta hash),
  `create_agent` (value = texto para `/v2/agents/draft`), `pin`.
- `tx_refs` alimenta el `[N mov.]` con hover.

### WidgetQuery, Widget, WidgetData

```json
{"intent": "spend_total", "slots": {"metric": "spend", "category": "Comida", "merchant": null, "period": {"kind": "quarter", "ref": "2026-Q4"}}}
```

- `intent`: `spend_total | spend_by_category | spend_trend | top_merchants |
  income_total | balance | leaks_summary | upcoming_charges`.
- `slots.metric`: `spend | income | balance | leaks_annual | tx_count`.

`Widget {id, title, query, created_at}`;
`WidgetData {widget_id, computed_at, blocks: AnswerBlock[], explain}`.

### Answer y conversación

```json
{
  "conversation_id": "cv-001", "turn_id": "cv-001-t2",
  "blocks": [ /* AnswerBlock[] */ ],
  "explain": { /* Explain */ },
  "pinnable": {"intent": "spend_total", "slots": {"metric": "spend", "category": "Comida", "merchant": null, "period": {"kind": "quarter", "ref": "2026-Q3"}}},
  "tx_refs": ["<tx_id>"]
}
```

`pinnable` es `null` si la respuesta no tiene consulta estructurada.
`ConversationTurn {turn_id, question, answer, created_at}`;
`Conversation {id, title, created_at, updated_at, turns}`;
`ConversationSummary {id, title, updated_at, turns_count, last_question}`.

**Preguntas encadenadas**: el backend guarda el contexto estructurado del
último turno (`conversation_turn.context = {intent, slots}`). Si la pregunta
nueva no trae intención, categoría o periodo, se heredan del turno anterior;
"pasado/anterior" mueve el periodo uno hacia atrás en su mismo tipo.

### Proposal

```json
{"id": "pr-001", "kind": "upcoming_charge", "title": "Mañana se cobra Alegra: $449.00", "body": "…", "cta": "Ver la fuga", "payload": {"leak_id": "LK-008", "date": "2026-12-12", "amount": "449.00"}, "created_at": "2026-12-11T08:00:00-06:00"}
```

`kind`: `upcoming_charge | anomaly | new_leak | create_agent | budget`.
`ProposalResult {proposal_id, status: accepted|dismissed, result}`; en
`accept`, `result.route` es la ruta hash a abrir (y `result.agent_id` si se
creó algo).

### AgentInfo

```json
{
  "id": "auditor", "name": "Auditor", "role": "Detecta fugas en tus movimientos", "builtin": true,
  "status": "idle", "tools": ["leaks.recurrence", "leaks.ghost"], "permissions": ["read"],
  "budget_tokens": 200000, "used_tokens": 58900,
  "metrics": {"decisions": 61, "leaks_found": 11, "money_detected": "29994.00"},
  "last_decisions": [{"ts": "2026-12-09T09:00:52-06:00", "summary": "Detectó prueba convertida de Duolingo", "ref": "LK-009"}],
  "spec": null
}
```

`status`: `idle | working | paused`. `last_decisions`: máximo 3, más reciente
primero. `spec`: solo en agentes propios (`CustomAgentSpec`).

### CustomAgentSpec

```json
{
  "name": "Vigía del súper", "goal": "Avisarme si el súper pasa de $4,000 al mes",
  "trigger": "on_upload",
  "condition": {"metric": "category_spend", "target": "Súper", "op": "gt", "threshold": "4000.00", "window": "month"},
  "effect": "notify", "permissions": ["read"]
}
```

- `trigger`: `on_upload | weekly | on_leak`.
- `condition.metric`: `category_spend | merchant_spend | new_leak_kind |
  anomaly | subscription_price`; `target` = categoría, comercio o tipo de
  fuga según la métrica; `op`: `gt | gte | lt`; `threshold`: Money (o `null`
  para `new_leak_kind`); `window`: `month | quarter`.
- `effect`: `notify | propose`. `permissions` ⊆ `[read, propose]`: los agentes
  propios **nunca** ejecutan acciones.

`AgentDraft {spec, yaml, explain, warnings[]}`.

### BacktestResult

```json
{"hits": [{"period": "2026-10", "value": "4961.10", "would_fire": true}], "fired_count": 3}
```

### Apps

- `AppCard {id, name, description, family, version, url|null, source_leak_id|null, saas_replaced|null, saas_annual: Money|null, created_at, updated_at}`
- `AppTemplate {family, name, description, fields_preview[], saas_examples[], uses_categories}`
- `AppVersion {version, created_at, summary, author: builder|user}`
- `SpecDiffText {from, to, unified}` (en Python el campo es `from_` con alias `from`)
- `Compare {saas, saas_annual, app_annual, covers[], missing[]}`
- `family`: `cotizador | inventario | agenda | gastos_compartidos | suscripciones | presupuesto`.

```json
{"from": 2, "to": 3, "unified": "--- cotizador v2\n+++ cotizador v3\n@@ tables.clientes.fields @@\n+  - name: descuento\n…"}
{"saas": "Alegra", "saas_annual": "5388.00", "app_annual": "0.00", "covers": ["Clientes y conceptos", "IVA y descuentos"], "missing": ["Facturación electrónica (CFDI)"]}
```

### Dinero

- `MoneySummary {period, income, expenses, balance, savings_rate, by_category: CategoryAmount[], top_merchants: MerchantAmount[], explain}`
  - `CategoryAmount {category, amount, share (0–1), tx_count, delta_pct|null}`
  - `MerchantAmount {merchant, amount, tx_count, variants[]}`
- `MoneyTrend {period, points: [{period: "YYYY-MM", income, expenses, balance}], explain}`
- `MoneyUpcoming {items: [{date, merchant, amount, category, leak_id|null, confidence}], projected_balance: [{date, balance}], explain}` (ingresos esperados con monto negativo)
- `MoneyForecast {metric: expenses|income|balance, category|null, points: [{period, actual|null, forecast|null, low|null, high|null}], explain}` (intervalo 80 %)
- `Anomaly {id, date, merchant, category, amount, expected, z, tx_id, explain}`
- `Habit {category, changed_at: "YYYY-MM", before_monthly, after_monthly, direction: up|down, explain}`
- `Source {run_id, filename, bank|null, period_start, period_end, transactions, loaded_at, origin: upload|watch_dir|demo, status}`; `SourceList {items, watch_dir, watching}`
- `CategoryInfo {name, tx_count, amount}`; `CategoryPatchResult {tx_id, category, previous_category|null, learned, similar_updated}`

### Privacidad y MCP

```json
{"ts": "2026-12-09T09:00:45-06:00", "agent": "auditor", "destination": "claude", "chars": 2240, "redacted": true, "preview": "Movimientos tachados (25): …"}
```

- `OutboundEntry {ts, agent, destination: claude|mcp_client, chars, redacted: true, preview (≤ 200, ya tachado)}`
- `PrivacySummary {mode: dry|live, airplane, local_model|null, local_model_available, redacted: {names, clabes, cards, emails, phones, rfcs}, redacted_total, outbound_count, outbound_chars, last_outbound_at|null, stored_runs, stored_transactions, sample: [{before, after}] (≤ 3; before parcialmente enmascarado)}`
- `AirplaneState {airplane, mode}`; `DataDeleted {deleted: {tabla: filas}}`
- `McpStatus {available, running, read_only: true, transport: "stdio", command, tools[], clients_seen, last_call_at|null, config_snippet}`
- `DemoResetResult {status: "ok", seeded: {…: n}}`

## 3. Endpoints

Todas las rutas cuelgan de `/v2`. "Errores" lista los propios de cada ruta,
además de `422 validation_error`, `500` y `501` que aplican a todas.

### 3.1 Inicio

| | |
|---|---|
| `GET /v2/overview` | query `period`, `ref` → `Overview` |
| Errores | `422 invalid_period`, `404 no_data` |

### 3.2 Fugas

| Método | Ruta | Query / cuerpo | Respuesta |
|---|---|---|---|
| GET | `/v2/leaks` | `status?`, `kind?`, `sort=amount\|easy` | `LeakList {items: LeakV2[], counts: {status: n}}` |
| GET | `/v2/leaks/{id}` | — | `LeakV2` |
| PATCH | `/v2/leaks/{id}` | `LeakPatch {status, note?}` | `LeakV2` |

`counts` siempre cuenta todas las fugas, sin filtros. Errores: `404
not_found`; `409 invalid_transition` si se pide `resolved_verified` a mano o
se sale de `resolved_verified`.

```http
PATCH /v2/leaks/LK-002
{"status": "ignored"}
```

### 3.3 Dinero

| Método | Ruta | Query | Respuesta |
|---|---|---|---|
| GET | `/v2/money/summary` | `period`, `ref` | `MoneySummary` |
| GET | `/v2/money/trend` | `period`, `ref` (puntos mensuales dentro del periodo; `year` por defecto en la UI) | `MoneyTrend` |
| GET | `/v2/money/upcoming` | `days` (1–120, 30) | `MoneyUpcoming` |
| GET | `/v2/money/forecast` | `metric=expenses\|income\|balance`, `category?` | `MoneyForecast` |
| GET | `/v2/money/anomalies` | `period`, `ref` | `AnomalyList` |
| GET | `/v2/money/habits` | — | `HabitList` |
| GET | `/v2/money/sources` | — | `SourceList` |

Errores: `422 invalid_period`, `404 no_data`.

### 3.4 Categorías

| Método | Ruta | Cuerpo | Respuesta |
|---|---|---|---|
| GET | `/v2/categories` | query `period`, `ref` | `CategoryList` (las 13, aunque estén en 0) |
| PATCH | `/v2/transactions/{tx_id}/category` | `{"category": "Comida"}` | `CategoryPatchResult` |

La corrección se guarda en `category_override` y entrena el clasificador;
`similar_updated` cuenta los movimientos del mismo comercio recategorizados.
Errores: `404 not_found`.

### 3.5 Consultor

**`POST /v2/ask`** — cuerpo `AskRequest {question (1–500), conversation_id?, period?}`.
Responde `200 text/event-stream`:

```text
event: step
data: {"agent": "consultor", "tool": "consultor.parse", "summary": "Entendí: gasto en Comida · 3.er trimestre 2026"}

event: step
data: {"agent": "consultor", "tool": "workspace.query", "summary": "Revisé 14 movimientos"}

event: answer
data: {"conversation_id": "cv-001", "turn_id": "cv-001-t2", "blocks": [...], "explain": {...}, "pinnable": {...}, "tx_refs": [...]}

event: done
data: {}
```

- 1+ `step`, exactamente un `answer`, y `done` al final.
- Si falla a medio camino: `event: error` con `{"error": {"code", "message"}}`
  y después `done`. Errores antes de abrir el stream (`404 not_found` de
  `conversation_id`, `422`) llegan como JSON normal.
- Sin `conversation_id` se crea una conversación nueva.

| Método | Ruta | Respuesta |
|---|---|---|
| GET | `/v2/conversations` | `ConversationList` (más reciente primero) |
| GET | `/v2/conversations/{id}` | `Conversation` · `404 not_found` |

### 3.6 Widgets

| Método | Ruta | Cuerpo | Respuesta |
|---|---|---|---|
| GET | `/v2/widgets` | — | `WidgetList` |
| POST | `/v2/widgets` | `WidgetCreate {title (1–80), query: WidgetQuery}` | `201 Widget` |
| DELETE | `/v2/widgets/{id}` | — | `204` · `404 not_found` |
| GET | `/v2/widgets/{id}/data` | — | `WidgetData` recalculado con los datos actuales · `404 not_found` |
| PATCH | `/v2/widgets/order` | `{ids: [str] (≤100)}` | `WidgetList` con esos widgets primero, en ese orden (añadida por T095) |

### 3.7 Propuestas ("Bond notó" y campana)

| Método | Ruta | Respuesta |
|---|---|---|
| GET | `/v2/proposals` | `ProposalList` (abiertas, más reciente primero) |
| POST | `/v2/proposals/{id}/accept` | `ProposalResult` · `404 not_found` |
| POST | `/v2/proposals/{id}/dismiss` | `ProposalResult`; su `key` queda en `proposal_suppression` · `404 not_found` |

### 3.8 Agentes

| Método | Ruta | Query / cuerpo | Respuesta |
|---|---|---|---|
| GET | `/v2/agents` | — | `AgentList` (5 de Bond + propios) |
| POST | `/v2/agents` | `CustomAgentSpec` | `201 AgentInfo` |
| GET | `/v2/agents/activity` | `agent?`, `limit` (1–500, 50) | `ActivityList {items: [{ts, agent, type, message, run_id}]}` |
| POST | `/v2/agents/draft` | `{"text": "Avísame si gasto más de 4000 en súper"}` | `AgentDraft` |
| PATCH | `/v2/agents/{id}` | `AgentPatch {paused?, budget_tokens?}` | `AgentInfo` |
| DELETE | `/v2/agents/{id}` | — | `204` |
| POST | `/v2/agents/{id}/backtest` | opcional `{"spec": CustomAgentSpec}` | `BacktestResult` |

`ActivityEntry.type`: `started | tool_call | tool_result | decision | finished
| error | budget`. Errores: `404 not_found`; `409 builtin_agent` al borrar un
agente de Bond; `422 validation_error` si la spec pide permisos fuera de
`read|propose`. Al agotarse `budget_tokens` el agente pasa a dry y deja una
entrada `budget` en la actividad.

### 3.9 Apps

| Método | Ruta | Query / cuerpo | Respuesta |
|---|---|---|---|
| GET | `/v2/apps` | — | `AppList` |
| GET | `/v2/apps/templates` | — | `AppTemplateList` |
| POST | `/v2/apps/from-template` | `{"family": "inventario", "name": null}` | `201 AppCard` |
| GET | `/v2/apps/{id}/versions` | — | `AppVersionList` |
| GET | `/v2/apps/{id}/diff` | `from?`, `to?` (por defecto las dos últimas versiones) | `SpecDiffText` |
| GET | `/v2/apps/compare/{family}` | — | `Compare` |

Editar con lenguaje natural sigue siendo v1 `POST /apps/{spec_id}/edit`; la UI
muestra `GET /v2/apps/{id}/diff` antes de aplicar. Errores: `404 not_found`.

### 3.10 Privacidad

| Método | Ruta | Query / cuerpo | Respuesta |
|---|---|---|---|
| GET | `/v2/privacy/summary` | — | `PrivacySummary` |
| GET | `/v2/privacy/outbound` | `limit` (1–1000, 100) | `OutboundList` (más reciente primero) |
| POST | `/v2/privacy/airplane` | `{"enabled": true}` | `AirplaneState` |
| DELETE | `/v2/data` | `confirm=BORRAR` | `DataDeleted` · `400 confirm_required` |

### 3.11 MCP

`GET /v2/mcp/status` → `McpStatus`.

### 3.12 Demo

`POST /v2/demo/reset` → `DemoResetResult`. Solo con `BOND_DEMO=1`; si no,
`403 demo_disabled`.

## 4. Configuración nueva

| Variable | Default | Efecto |
|---|---|---|
| `BOND_WATCH_DIR` | `./bandeja` | carpeta vigilada |
| `BOND_REANALYZE_MINUTES` | `30` | reanálisis periódico (entero ≥ 1) |
| `BOND_AIRPLANE` | `0` | `1` fuerza `llm_mode == "dry"` aunque haya clave |
| `BOND_DEMO` | `0` | habilita `/v2/demo/reset` |
| `BOND_AGENT_BUDGET_TOKENS` | `200000` | presupuesto mensual por agente |

En `Settings`: `bond_watch_dir`, `bond_reanalyze_minutes`, `bond_airplane`,
`bond_demo`, `bond_agent_budget_tokens`.

## 5. Tablas v2 (`bond.product.tables`)

Todas sobre `storage.Base`; `storage.init_db()` importa el módulo antes de
`create_all`, así que existen en cualquier base inicializada.

| Tabla | PK | Columnas |
|---|---|---|
| `leak_state` | `leak_id` | `status`, `status_changed_at`, `run_id`, `history` (JSON), `note` |
| `category_override` | `tx_id` | `category`, `previous_category`, `merchant_key`, `created_at` |
| `conversation` | `id` | `title`, `created_at`, `updated_at` |
| `conversation_turn` | `id` | `conversation_id`, `position`, `question`, `answer_json`, `context` (JSON), `created_at` |
| `widget` | `id` | `title`, `query` (JSON), `position`, `created_at` |
| `proposal` | `id` | `kind`, `key`, `status` (open/accepted/dismissed), `json`, `created_at` |
| `proposal_suppression` | `key` | `kind`, `until`, `created_at` |
| `agent_config` | `agent_id` | `paused`, `budget_tokens`, `used_tokens`, `budget_month`, `updated_at` |
| `custom_agent` | `id` | `spec_json`, `spec_yaml`, `status`, `active`, `created_at`, `last_fired_at` |
| `outbound_log` | `id` (auto) | `ts`, `agent`, `destination`, `chars`, `redacted`, `preview` |
| `savings_verification` | `leak_id` | `verified_at`, `verified_period`, `run_id`, `annual_amount`, `evidence` (JSON) |

## 6. Privacidad del contrato

- Preguntas, previews y textos de respuesta solo contienen texto que salió de
  `bond.privacy.pipeline` o agregados numéricos.
- `outbound_log.preview` ≤ 200 caracteres ya tachados; `redacted` siempre `true`.
- `PrivacySummary.sample[].before` nunca muestra el valor original completo.
- Ningún log imprime descripciones de transacciones.

## 7. Fixtures y mock

`web/src/api/v2/fixtures/*.json` son los cuerpos de respuesta (o mapas
`id → cuerpo`) del workspace de demo: los 6 meses de `data/synthetic` más los
agregados de spec-v2 §7 (Alegra, prueba gratis de Duolingo, Adobe en USD con
comisión, Apple Music + Spotify, honorarios freelance, recibo de CFE anómalo).
Contienen 11 fugas (todas las `LeakKind`), 3 widgets, 5 agentes de Bond + 1
propio, 3 apps, 6 propuestas (todas las `kind`), 10 entradas de salida y 4
conversaciones con los 6 tipos de bloque (dos encadenadas).

| Fixture | Esquema |
|---|---|
| `overview.json` | `Overview` |
| `leaks.json` | `LeakList` |
| `money_summary.json` | `{"month:2026-06" … "quarter:2026-Q4" … "year:2026": MoneySummary}` |
| `money_trend.json` / `money_upcoming.json` / `money_forecast.json` | `MoneyTrend` / `MoneyUpcoming` / `MoneyForecast` |
| `money_anomalies.json` / `money_habits.json` / `money_sources.json` | `AnomalyList` / `HabitList` / `SourceList` |
| `categories.json` | `CategoryList` |
| `transactions.json` | `{"items": Transaction[]}` (v1, ya tachadas) |
| `conversations.json` | `{"items": Conversation[]}` |
| `widgets.json` / `widget_data.json` | `WidgetList` / `{widget_id: WidgetData}` |
| `proposals.json` | `ProposalList` |
| `agents.json` / `agent_activity.json` / `agent_draft.json` / `backtest.json` | `AgentList` / `ActivityList` / `AgentDraft` / `BacktestResult` |
| `apps.json` / `app_templates.json` | `AppList` / `AppTemplateList` |
| `app_versions.json` / `app_diffs.json` / `app_compare.json` | `{app_id: AppVersionList}` / `{app_id: SpecDiffText[]}` / `{family: Compare}` |
| `outbound.json` / `privacy_summary.json` / `mcp_status.json` | `OutboundList` / `PrivacySummary` / `McpStatus` |

`tests/test_api_v2_contract.py` valida cada fixture contra su esquema.

En la web, `import { api } from "src/api/v2"` usa el mock con
`VITE_BOND_MOCK=1` y el cliente real si no. El mock simula latencia (250 ms),
transmite los pasos de `ask` (350 ms entre pasos) y responde preguntas
encadenadas simples reutilizando intención, categoría y periodo del turno
anterior ("¿Cuánto gasté en comida este trimestre?" → "¿y el trimestre
pasado?" → "¿y en súper?").
