# Referencia de la API v2

La API v2 se sirve bajo `/v2`; la API v1 sigue disponible sin cambios. Los
routers son la fuente del detalle de cada operación y
`bond.api.v2.schemas` define los cuerpos y respuestas. Las listas usan
`{"items": [...]}`. Los montos viajan como cadenas con dos decimales (`"1099.00"`)
y las fechas como `YYYY-MM-DD`; un cargo es positivo y un abono es negativo.
Los errores siguen el formato `{"error": {"code": "...", "message": "..."}}`.

## Inicio y fugas

| Método y ruta | Solicitud | Respuesta y errores |
|---|---|---|
| `GET /v2/overview?period=&ref=` | `period`: `month`, `quarter` o `year`; `ref`: por ejemplo `2026-11`, `2026-Q4` o `2026`. Si se omite, usa el periodo de la transacción más reciente. | `Overview`; 404 `no_data`, 422 `invalid_period`. Las fugas son condiciones vigentes y no se filtran por periodo. |
| `GET /v2/leaks?status=&kind=&sort=` | Filtros opcionales de estado y tipo. `sort`: `amount` (predeterminado), `ease` o `easy`. | `LeakList`, con `items` y conteos de todos los estados. |
| `GET /v2/leaks/{leak_id}` | — | `LeakV2`; 404 `not_found`. |
| `PATCH /v2/leaks/{leak_id}` | `LeakPatch`: `status` requerido y `note` opcional. | `LeakV2`; 404 `not_found`, 409 `invalid_transition` si el cambio no está permitido. |

`LeakV2` añade al modelo de fuga el estado, fecha de cambio, confianza
calibrada, línea de tiempo, facilidad de resolución y `explain` (resumen,
detalle, método y traza). `sort=ease` ordena primero las fugas más fáciles.

## Dinero y categorías

| Método y ruta | Solicitud | Respuesta y errores |
|---|---|---|
| `GET /v2/money/summary?period=&ref=` | Periodo opcional; por defecto, el más reciente. | `MoneySummary`: ingresos, gastos, balance, categorías con participación y cambio, principales comercios, `tx_refs` y `explain`. |
| `GET /v2/money/trend?period=&ref=` | Periodo opcional. | `MoneyTrend`: últimos seis meses hasta el periodo, pronóstico del siguiente mes con intervalo del 80 %, `tx_refs` y `explain`. |
| `GET /v2/money/upcoming?days=` | `days`: 1–120; predeterminado 30. | `MoneyUpcoming`, `tx_refs` y `explain`; los ingresos esperados llevan monto negativo. |
| `GET /v2/money/forecast?metric=&category=` | `metric`: `expenses`, `income` o `balance` (predeterminado `expenses`); categoría opcional. | `MoneyForecast`, `tx_refs` y `explain`. Gastos/ingresos proyectan tres meses; balance proyecta 30 días e incluye `lowest`. |
| `GET /v2/money/anomalies?period=&ref=` | Periodo opcional. | `AnomalyList`, `tx_refs` y `explain`. |
| `GET /v2/money/habits` | — | `HabitList`, `tx_refs` y `explain`. |
| `GET /v2/money/sources` | — | `SourceList`: corridas, archivo, periodo, movimientos, origen y estado, más el estado de la carpeta vigilada. |
| `GET /v2/categories?period=&ref=` | Periodo opcional. | `CategoryList`, con cantidad y suma con signo por categoría; 404 `no_data`, 422 `invalid_period`. |
| `PATCH /v2/transactions/{tx_id}/category` | `CategoryPatch`: `category`; `apply_to_merchant` opcional y predeterminado `true`. | `CategoryPatchResult`; 404 `not_found` si el movimiento no existe. |

Los endpoints de periodo de Dinero responden 404 `no_data` cuando no hay datos
para inferir el periodo y 422 `invalid_period` ante un periodo inválido.
`income` es el opuesto de la suma de créditos. Los estados de cuenta no guardan
saldo corriente; el pronóstico de saldo parte de `"0.00"` y lo explica.

## Consultor y conversaciones

| Método y ruta | Solicitud | Respuesta y errores |
|---|---|---|
| `POST /v2/ask` | `AskRequest`: `question` (1–500 caracteres), `conversation_id` opcional y `period` opcional. | Flujo SSE `text/event-stream`: cero o más eventos `step` (`AskStep`), seguido de `answer` (`Answer`) y `done` (`{}`). En error: `error` (`ErrorBody`) y `done`. |
| `GET /v2/conversations` | — | `ConversationList`, más recientes primero. |
| `GET /v2/conversations/{conversation_id}` | — | `Conversation`; 404 `not_found`. |

Un identificador de conversación desconocido en `POST /ask` produce 404
`not_found` antes de abrir el flujo; una solicitud inválida produce 422. Si el
Consultor está en pausa, el flujo informa `agent_paused`. `Answer` incluye
bloques, explicación, referencias de movimientos y `pinnable` cuando la
consulta estructurada se puede fijar como widget. Los turnos posteriores
pueden reutilizar la categoría, comercio o periodo del contexto.

## Widgets

| Método y ruta | Solicitud | Respuesta y errores |
|---|---|---|
| `GET /v2/widgets` | — | `WidgetList`, en orden del tablero. |
| `POST /v2/widgets` | `WidgetCreate`: `title` y consulta estructurada `query`. | `201 Widget`. |
| `PATCH /v2/widgets/order` | `{"ids": [...]}`; hasta 100 IDs, los indicados van primero en ese orden. | `WidgetList`; 404 `not_found` para un ID desconocido. |
| `DELETE /v2/widgets/{widget_id}` | — | `204`; 404 `not_found`. |
| `GET /v2/widgets/{widget_id}/data` | — | `WidgetData`, recalculado con los datos actuales; 404 `not_found`. |

La consulta del widget describe intención, métrica, categoría o comercio y
periodo. Una consulta fijada al periodo actual avanza al periodo actual al
llegar nuevos datos; una consulta con periodo explícito se conserva.

## Propuestas

| Método y ruta | Solicitud | Respuesta y errores |
|---|---|---|
| `GET /v2/proposals` | — | `ProposalList` con propuestas abiertas, recientes primero; actualiza propuestas antes de listar. |
| `POST /v2/proposals/{proposal_id}/accept` | — | `ProposalResult`; 404 `not_found`, 409 `invalid_transition` si ya fue atendida. |
| `POST /v2/proposals/{proposal_id}/dismiss` | `{"suppress": bool}` opcional; predeterminado `false`. | `ProposalResult`; 404 `not_found`, 409 `invalid_transition`. |

Aceptar puede devolver una ruta, abrir una fuga o crear un agente en pausa.
Descartar sin supresión pospone la propuesta una semana; con `suppress: true`
no se vuelve a proponer.

## Agentes propios

| Método y ruta | Solicitud | Respuesta y errores |
|---|---|---|
| `GET /v2/agents` | — | `AgentList`: agentes integrados y propios. |
| `POST /v2/agents` | `CustomAgentSpec` directo o `{"spec": CustomAgentSpec}`. | `201 AgentInfo`; 422 `validation_error` ante permisos o spec no permitidos. |
| `POST /v2/agents/draft` | `AgentDraftRequest`: texto de 1–500 caracteres. | `AgentDraft` con spec declarativa, YAML, explicación y advertencias; 422 `validation_error` si no se puede interpretar. |
| `POST /v2/agents/{agent_id}/backtest` | `BacktestRequest` opcional; `spec` opcional para probar una spec sin guardar. | `BacktestResult`; 404 `not_found` si no se encuentra el agente ni se envía spec. |
| `PATCH /v2/agents/{agent_id}` | `AgentPatch`: `paused` y/o `budget_tokens`. | `AgentInfo`; 404 `not_found`. |
| `DELETE /v2/agents/{agent_id}` | — | `204`; 404 `not_found`, 409 `builtin_agent` para agentes integrados. |
| `GET /v2/agents/activity?agent=&run_id=&limit=&offset=` | Filtros opcionales; `limit` 1–500 (predeterminado 50), `offset` ≥ 0 (predeterminado 0). | `ActivityList`, más recientes primero. |

Los agentes propios solo pueden notificar o proponer y sus permisos se limitan a
`read` y `propose`; no ejecutan acciones. Las rutas estáticas `/activity` y
`/draft` se distinguen de las rutas con `{agent_id}`.

## Mini-apps

| Método y ruta | Solicitud | Respuesta y errores |
|---|---|---|
| `GET /v2/apps` | — | `AppList`. |
| `GET /v2/apps/templates` | — | `AppTemplateList`. |
| `POST /v2/apps/from-template` | `FromTemplateRequest`: familia y nombre opcional. | `201 AppCard`; 502 `publish_failed`. |
| `GET /v2/apps/compare/{family}` | Familia de app. | `Compare`. |
| `GET /v2/apps/{app_id}/versions` | — | `AppVersionList`; 404 `not_found`. |
| `GET /v2/apps/{app_id}/diff?from=&to=` | Versiones opcionales, ≥ 1. | `SpecDiffText`; 404 `not_found`. |

La edición de una mini-app sigue usando la ruta v1 `POST /apps/{spec_id}/edit`.

## Privacidad, MCP y demo

| Método y ruta | Solicitud | Respuesta y errores |
|---|---|---|
| `GET /v2/privacy/summary` | — | `PrivacySummary`, además de `llm_used` y `pii_leaked`. |
| `GET /v2/privacy/outbound?limit=` | `limit`: 1–1000; predeterminado 100. | `OutboundList`, con vista previa ya tachada. |
| `POST /v2/privacy/airplane` | `AirplaneRequest`: `{"enabled": bool}`. | `AirplaneState`; el modo queda en `dry` mientras el modo avión está activo. |
| `DELETE /v2/data?confirm=BORRAR` | Confirmación requerida. | `DataDeleted`, con conteos por tabla/ubicación; 400 `confirm_required` si falta o no coincide. |
| `GET /v2/mcp/status` | — | `McpStatus`: disponibilidad, actividad reciente, transporte, herramientas y fragmento de configuración. |
| `GET /v2/demo/status` | Sin cuerpo. | `{"enabled": bool}`. Solo lectura: la web lo usa para mostrar «Presentar» sin reiniciar la demo. |
| `POST /v2/demo/reset` | Sin cuerpo. | `DemoResetResult`; 403 `demo_disabled` si `BOND_DEMO` no está habilitado, 500 `demo_reset_failed` si no se puede sembrar. |

El servidor MCP es aparte de la API HTTP: se inicia con `python -m bond.mcp`
por stdio y solo expone herramientas de lectura (`resumen_dinero`, `gasto`,
`listar_fugas`, `proximos_cargos`, `preguntar`). Cada respuesta se tacha,
verifica y registra en el monitor de salida. El reset de demo limpia estado y
deja el CSV de noviembre en el directorio de drop configurado.
