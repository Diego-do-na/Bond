# Consultor: preguntas sobre tu dinero

El Consultor responde preguntas en español sobre tus movimientos con
herramientas locales. Vive en `src/bond/agents/consultant.py` (parser, respuesta,
conversaciones) y `src/bond/agents/consultant_query.py` (motor de consultas). La
API está en `src/bond/api/v2/routes_ask.py` (contrato: `docs/contratos-v2.md` §3.5).

## Cómo responde

1. La pregunta pasa por `bond.privacy.pipeline` y por un tachado local de
   nombres (2 o más palabras con mayúscula que no son comercios, categorías,
   meses ni palabras de la pregunta). Esa versión tachada es la única que se
   interpreta, se guarda y, en modo live, se envía.
2. **Modo dry** (por defecto, sin clave): un parser de reglas llena los *slots*
   (intención, métrica, categoría, comercio, periodo) y el motor calcula con
   herramientas locales. Es determinista y no usa red.
3. **Modo live** (con `ANTHROPIC_API_KEY`): Claude usa `run_tool_loop` con las
   mismas herramientas y redacta el texto. Las cifras, tablas y gráficas se
   reconstruyen localmente a partir de su última herramienta, así que ningún
   número sale del modelo. Si Claude falla, si hay modo avión o si el
   Consultor agotó su presupuesto, responde en dry. Ollama nunca se usa para
   responder (solo, opcionalmente, para tachar nombres).
4. La respuesta trae bloques (texto, métrica, gráfica o tabla según el caso,
   tarjetas de fuga abierta, sugerencias), `explain` en 3 niveles, `tx_refs` y
   `pinnable` (`WidgetQuery`) cuando la consulta es estructurada.

### Herramientas (`QueryEngine`)

| Herramienta | Qué devuelve |
|---|---|
| `spend(metric, category?, merchant?, period?)` | total de `spend`, `income`, `balance` o `tx_count`; periodo anterior y desglose mensual |
| `compare(period_a, period_b, by, category?, merchant?)` | gasto de A contra B, en total o por categoría/comercio |
| `top_merchants(period?, n, category?)` | comercios con más gasto (variantes agrupadas) |
| `income(period?)` | ingresos por fuente |
| `leaks_summary(status?)` | fugas y su estado (`open` = detected, proposed, sent) |
| `upcoming(days)` | cargos recurrentes esperados y día de menor margen |
| `forecast(metric, category?)` | pronóstico Holt a 3 meses con intervalo de 80 % |
| `anomalies(period?)` | cargos fuera de lo normal (z robusto) |
| `transactions(filters, limit≤20)` | movimientos con descripción **tachada** |

Todas devuelven montos como cadenas de 2 decimales, ids de movimientos y nombres
de comercio del catálogo; cualquier otro nombre pasa por `safe_label` (regex de
privacidad y, si puede ser un nombre de persona, `[TACHADO]`).

## Preguntas soportadas en dry

| Pregunta (ejemplos) | Intención | Bloques |
|---|---|---|
| ¿Cuánto gasté este mes? · ¿Cuánto gasté en comida este mes? · ¿Cuánto pagué de Netflix este trimestre? · ¿Cuánto gasté en 2026? | `spend_total` | texto, métrica con cambio contra el periodo anterior, gráfica por mes |
| ¿Cuántas veces pedí Uber este mes? | `spend_total` (`tx_count`) | texto, métrica en número de cargos |
| ¿En qué gasto más este mes? · gasto por categoría | `spend_by_category` | dona y tabla por categoría |
| ¿Dónde gasté más este mes? · top 3 comercios | `top_merchants` | barras y tabla |
| ¿Cómo ha ido mi gasto en comida mes a mes? · tendencia | `spend_trend` | línea de 6 meses |
| ¿Cuáles fueron mis ingresos en octubre? · ¿cuánto me entró? | `income_total` | métrica y tabla por fuente |
| ¿Cuál es mi balance de noviembre? · ¿cuánto me sobró? | `balance` | métrica y barras por mes |
| ¿Mis suscripciones? | `subscriptions` | métrica, tabla y tarjetas de fuga |
| ¿Qué cargos vienen? · próximos cargos en 15 días / esta semana | `upcoming_charges` | tabla y tarjetas de fuga |
| ¿Tengo fugas? · fugas abiertas / resueltas | `leaks_summary` | métrica, tabla y hasta 3 tarjetas |
| ¿Cuánto voy a gastar el próximo mes? · pronóstico | `forecast` | métrica y línea real + pronóstico |
| ¿Hay algo raro este mes? · anomalías | `anomalies` | tabla |
| Muéstrame mis movimientos de Spotify | `transactions` | tabla (máx. 10, descripción tachada) |
| Compara este mes contra el mes pasado · compara octubre contra septiembre · comida en octubre vs septiembre por categoría | `compare` | métrica con diferencia, barras, tabla si es por categoría/comercio |
| Compara comida contra súper este mes · Uber vs DiDi | `compare_entities` | barras |
| ¿De dónde sale? | `source` | los movimientos detrás de la cifra anterior (máx. 20, tachados) |

**Periodos**: `este mes / trimestre / año`, `el mes / trimestre / año pasado`
(o `anterior`), nombres de mes (`octubre`, `marzo de 2026`; sin año, el último
que ya pasó), `primer…cuarto trimestre`, `Q3`, `en 2026`. Sin periodo: el
`period` del cuerpo, o el mes del movimiento más reciente.

**Categorías**: la taxonomía fija y sinónimos (súper/despensa, comida/
restaurantes, transporte/gasolina, servicios/luz/internet, suscripciones/
streaming, salud/farmacia, comisiones, …). **Comercios**: el catálogo de
`bond.ingest.merchants` y alias (Disney, HBO, Prime, DiDi, …).

Si la pregunta menciona categoría y comercio, filtra por el que aparece primero.
Si no reconoce nada responde con 4 sugerencias y `pinnable = null`.

## Preguntas encadenadas

Cada turno guarda su contexto estructurado (`conversation_turn.context =
{intent, slots}`). En una pregunta nueva de la misma conversación:

- Sin intención (`¿y el trimestre pasado?`, `¿y en Uber?`, `¿y octubre?`) se
  hereda la intención y los slots; solo cambia lo que la pregunta trae.
- Un comercio nuevo reemplaza la categoría (y al revés).
- `¿y el anterior?` / `pasado` sin tipo mueve el periodo uno hacia atrás en su
  mismo tipo (Q1 → Q4 del año anterior).
- `el trimestre pasado` (con tipo) es relativo al movimiento más reciente.
- Con intención nueva se hereda el periodo; categoría y comercio solo si la
  intención es la misma.
- `¿De dónde sale?` repite la consulta anterior y lista sus movimientos; el
  contexto no cambia, así que la siguiente pregunta sigue encadenada a la cifra.

## Garantías de privacidad

- La pregunta se guarda, se muestra y se envía solo tachada (pipeline de
  privacidad + tachado local de nombres). El título de la conversación es esa
  misma versión.
- A Claude solo llegan la pregunta tachada, el contexto estructurado (intención,
  categoría, comercio del catálogo, periodo) y salidas de herramientas
  agregadas o tachadas; `already_redacted=True` se usa solo en esa llamada.
- `transactions` devuelve descripciones que pasaron por
  `bond.privacy.pipeline`; si aún pueden contener un nombre se reemplazan por
  `[DESCRIPCION_TACHADA]`. Los nombres de comercio o fuente que no son del
  catálogo pasan por `safe_label`.
- Modo avión, presupuesto agotado o cualquier fallo: respuesta local, sin red.
- Cada envío live queda en el monitor de salida (`outbound_log`).
- `explain.trace[].input` solo lleva la pregunta tachada, periodos, categorías,
  comercios del catálogo y conteos. Ningún log imprime preguntas ni
  descripciones.
- Límite conocido: un nombre escrito todo en minúsculas no se detecta con
  reglas; el pipeline lo intenta con el modelo local solo en modo live.

## API

- `POST /v2/ask` `{question, conversation_id?, period?}` → SSE: `step` (1 o
  más), `answer` (exactamente uno), `done`. Con error: `error` y `done`
  (`agent_paused` si el Consultor está en pausa). `404 not_found` (JSON) si la
  conversación no existe.
- `GET /v2/conversations` → más reciente primero.
- `GET /v2/conversations/{id}` → la conversación con sus turnos · `404`.

## Registro de agentes

El Consultor es `consultor` en `bond.product.agents_registry`: deja `started`,
`decision`, `finished` (y `error` si cae a dry) en la actividad, respeta la
pausa (no responde) y el presupuesto de tokens (al agotarse responde en dry).
