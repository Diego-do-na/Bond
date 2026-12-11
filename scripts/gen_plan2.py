"""Genera plan2.json (fase v2 de Bond) para `cauce plan --from-json plan2.json --apply`.

Uso: python3 scripts/gen_plan2.py > plan2.json
Fuente de verdad del producto: docs/spec-v2.md. El contrato lo escribe la primera tarea.
"""
from __future__ import annotations

import json
import sys

PRE = (
    "Lee AGENTS.md, docs/spec-v2.md y, si ya existe, docs/contratos-v2.md antes de empezar. "
    "Toca solo tu scope; si necesitas algo fuera de él, déjalo anotado en el handoff. "
    "No añadas dependencias salvo que la tarea lo diga. Commits sin atribución de IA. "
)
PRE_WEB = PRE + (
    "Frontend: React 18 + TS + CSS Modules, tokens de web/src/globals.css, componentes de "
    "web/src/components/ui y web/src/components/charts. Bordes rectos (radius 0; solo orbes y "
    "puntos de estado son círculos). Modo oscuro por defecto y claro, contraste AA. Texto en "
    "español de México. Datos SOLO vía web/src/api/v2 (con VITE_BOND_MOCK=1 usa el mock; la "
    "pantalla debe verse completa con el mock). Cada pantalla implementa sus 5 estados: vacío "
    "útil, cargando (con presencia del agente), con datos, error con reintento y éxito. "
    "Respeta prefers-reduced-motion. "
)
VERIFY_WEB = (
    "npm --prefix web run test -- <tus archivos de prueba> pasa; npm --prefix web run build pasa "
    "(tsc sin errores); revisa con VITE_BOND_MOCK=1 npm --prefix web run dev en modo oscuro y claro, "
    "a 1440 px y a 900 px."
)

T: list[dict] = []


def task(key, title, build, verify, docs, scope, deps=(), tests=(), tier="standard", kind="backend", agents=()):
    web = kind == "frontend"
    T.append({
        "key": key,
        "title": title,
        "description": (PRE_WEB if web else PRE)
        + f"(a) BUILD — {build} (b) VERIFY — {verify} (c) DOCS — {docs}",
        "scope": list(scope),
        "depends_on": list(deps),
        "test_paths": list(tests),
        "tier": tier,
        "kind": kind,
        "agents": list(agents),
    })


# ---------------------------------------------------------------- Oleada 0: contrato y datos
task(
    "contract_v2",
    "Contrato v2: modelos, tablas, config, routers stub /v2/*, cliente web v2 + mock + fixtures compartidas",
    "Congela el contrato de toda la fase v2 para que backend y frontend trabajen en paralelo. "
    "1) docs/contratos-v2.md: cada endpoint de la tabla 6 de spec-v2 con método, ruta, query, cuerpo, "
    "respuesta JSON de ejemplo y errores (formato de error de v1). Define estos tipos: Period "
    "{kind: month|quarter|year, ref: 'YYYY-MM'|'YYYY-Qn'|'YYYY'}; Explain {short, detail, method, "
    "trace: [{step, tool, input, output_summary, ms}]}; Money (string decimal 2 lugares); "
    "Overview {period, detected_annual, detected_monthly, confirmed_annual, achieved_annual, "
    "leaks_open, actions_pending, next_avoidable {merchant, amount, date, leak_id}}; LeakV2 = Leak v1 + "
    "{status, status_changed_at, calibrated_confidence, explain, timeline:[{date, amount, tx_id}], "
    "ease: 1-3}; AnswerBlock = {type: text|metric|chart|table|leak|suggestion, ...} con un ejemplo de "
    "cada tipo (chart: {kind: bar|line|donut, series, x, unit}); Answer {conversation_id, turn_id, "
    "blocks, explain, pinnable: WidgetQuery|null, tx_refs}; WidgetQuery {intent, slots{metric, "
    "category?, merchant?, period}}; Widget {id, title, query, created_at}; Proposal {id, kind: "
    "upcoming_charge|anomaly|new_leak|create_agent|budget, title, body, cta, payload, created_at}; "
    "AgentInfo {id, name, role, builtin, status: idle|working|paused, tools, permissions, "
    "budget_tokens, used_tokens, metrics{decisions, leaks_found, money_detected}, last_decisions[3]}; "
    "CustomAgentSpec {name, goal, trigger: on_upload|weekly|on_leak, condition {metric: "
    "category_spend|merchant_spend|new_leak_kind|anomaly|subscription_price, target?, op: gt|gte|lt, "
    "threshold?, window: month|quarter}, effect: notify|propose, permissions: [read|propose]}; "
    "BacktestResult {hits:[{period, value, would_fire}], fired_count}; AppCard, AppTemplate, "
    "AppVersion, SpecDiffText {from, to, unified}; Compare {saas, saas_annual, app_annual, covers[], "
    "missing[]}; OutboundEntry {ts, agent, destination: claude|mcp_client, chars, redacted: true, "
    "preview}; PrivacySummary; McpStatus. SSE de /v2/ask: eventos step {agent:'consultor', tool, "
    "summary} y answer {Answer} y done. 2) src/bond/core/models.py: añade LeakKind "
    "free_trial_converted, fx_fee, overlapping_service y LeakStatus (sin romper v1). "
    "3) src/bond/product/__init__.py y src/bond/product/tables.py: TODAS las tablas ORM v2 sobre "
    "storage.Base (leak_state, category_override, conversation, conversation_turn, widget, proposal, "
    "proposal_suppression, agent_config, custom_agent, outbound_log, savings_verification); en "
    "core/storage.py importa bond.product.tables antes de create_all. src/bond/insights/__init__.py "
    "vacío. 4) core/config.py + .env.example: BOND_WATCH_DIR (./bandeja), BOND_REANALYZE_MINUTES "
    "(30), BOND_AIRPLANE (0), BOND_DEMO (0), BOND_AGENT_BUDGET_TOKENS (200000). 5) src/bond/api/v2/: "
    "schemas.py (pydantic de todo lo anterior) y un archivo por router: routes_overview, routes_leaks, "
    "routes_money, routes_categories, routes_ask, routes_widgets, routes_proposals, routes_agents, "
    "routes_apps, routes_privacy, routes_mcp, routes_demo; cada endpoint existe y responde 501 "
    "{error:{code:'not_implemented'}}; regístralos en api/app.py bajo /v2. 6) web/src/api/v2/: "
    "types.ts (espejo de schemas), client.ts (fetch + SSE para /ask, mismo manejo de errores que v1), "
    "mock.ts (cliente falso con latencias realistas y streaming de pasos en ask) e index.ts que elige "
    "mock si import.meta.env.VITE_BOND_MOCK==='1'. Fixtures JSON en web/src/api/v2/fixtures/*.json, "
    "ricas y coherentes con data/synthetic (6 meses, ~11 fugas, 3 widgets, 5 agentes + 1 propio, "
    "3 apps, 6 propuestas, 10 entradas de salida, 4 conversaciones de ejemplo con respuestas de "
    "todos los tipos de bloque). El mock DEBE responder preguntas encadenadas simples.",
    "pytest tests/test_api_v2_contract.py -q: cada fixture JSON valida contra su schema pydantic; "
    "cada ruta /v2 existe (501). Suite completa sigue verde. npm --prefix web run build pasa.",
    "docs/contratos-v2.md completo. En el handoff: lista de tipos y rutas, y la regla 'el contrato "
    "está congelado: cambios solo por una tarea nueva'.",
    ["docs/contratos-v2.md", "src/bond/core/models.py", "src/bond/core/storage.py",
     "src/bond/core/config.py", ".env.example", "src/bond/product/", "src/bond/insights/__init__.py",
     "src/bond/api/v2/", "src/bond/api/app.py", "web/src/api/v2/", "tests/test_api_v2_contract.py"],
    tests=["tests/test_api_v2_contract.py"], tier="heavy",
)

task(
    "synthetic_v2",
    "Datos sintéticos v2: Alegra, prueba gratis, USD con comisión, música duplicada, ingresos y anomalía",
    "Extiende scripts/gen_synthetic.py (determinista, misma semilla) sin cambiar las fugas existentes "
    "ni sus montos. Añade a los 6 CSV: Alegra $699/mes (software, familia cotizaciones → la fuga debe "
    "salir reemplazable y disparar al Constructor); 'DUOLINGO PLUS' cargo $0.00 o $1.00 y luego $229 "
    "a los 14 días y mensual después; cargos 'AWS EMEA USD 12.40' con línea 'COMISION POR CONVERSION "
    "DIVISAS' de $8.90 el mismo día (3 meses); Apple Music $129 junto a Spotify activo (servicio "
    "duplicado de música); nómina quincenal 'NOMINA ACME SA' -$18,500 los días 15 y último; ingreso "
    "freelance irregular 'SPEI RECIBIDO CLIENTE' 2 veces; recibo 'CFE SUMINISTRADOR' bimestral "
    "~$480 con un bimestre de $1,350 (anomalía); gastos variados de comida, súper, transporte y "
    "salud para que las categorías tengan cuerpo. Actualiza src/bond/ingest/merchants.py y "
    "docs/comercios.md con Alegra, Duolingo, AWS, Apple Music, CFE, nómina y SPEI. En "
    "data/synthetic/expected.json añade la clave 'expected_v2' (nuevas fugas esperadas por tipo y "
    "comercio, ingresos esperados por mes, la anomalía) sin tocar las claves que usa test_e2e_core. "
    "Regenera los CSV y README.",
    "pytest tests/test_synthetic_v2.py -q (nuevo: determinismo, presencia de cada caso, que "
    "expected_v2 coincide con lo generado) y la suite completa verde (test_e2e_core incluido; si el "
    "xfail de mini-app pasa a XPASS es lo esperado).",
    "data/synthetic/README.md con la tabla de casos plantados v2; nota en el handoff de qué agente "
    "debería detectar cada caso.",
    ["scripts/gen_synthetic.py", "data/synthetic/", "src/bond/ingest/merchants.py",
     "docs/comercios.md", "tests/test_synthetic_v2.py"],
    deps=["contract_v2"], tests=["tests/test_synthetic_v2.py"], kind="data",
)

# ---------------------------------------------------------------- Oleada 1: backend base e insights
task(
    "workspace",
    "product/workspace.py + GET /v2/overview: estado actual unificado y periodos",
    "workspace.transactions(period=None) = unión deduplicada por id de transacciones de corridas "
    "done; workspace.leaks() = fugas de la corrida más reciente por (kind, merchant) con estado de "
    "leak_state; parse_period/period_bounds/previous_period para month|quarter|year (ref por defecto "
    "= periodo que contiene la transacción más reciente; 'trimestre pasado' = previous_period). "
    "Implementa routes_overview: Overview del contrato (achieved_annual = suma de resolved_verified; "
    "next_avoidable = próximo cargo de una fuga abierta usando leaks/recurrence). Todo en Decimal.",
    "pytest tests/test_workspace.py -q: deduplicación entre corridas superpuestas, límites de "
    "periodos (incluye cambio de año y Q4→Q1), overview sobre data/synthetic.",
    "Docstring con la definición de 'estado actual' y de cada cifra del overview.",
    ["src/bond/product/workspace.py", "src/bond/api/v2/routes_overview.py", "tests/test_workspace.py"],
    deps=["contract_v2", "synthetic_v2"], tests=["tests/test_workspace.py"],
)

task(
    "categorize",
    "insights/categorize.py: taxonomía, reglas + Naive Bayes que aprende de correcciones",
    "Taxonomía fija de spec-v2 §4. categorize(tx) → {category, source: rule|model|override, "
    "confidence, explain}. Orden: override del usuario (tabla category_override por merchant o por "
    "tx) → regla del catálogo de comercios → Naive Bayes multinomial implementado a mano (tokens de la "
    "descripción tachada, bigramas de caracteres, suavizado Laplace) entrenado con las transacciones "
    "etiquetadas por regla + overrides → 'Otros' si confianza < 0.45. Montos negativos → Ingresos o "
    "Transferencias. Reentrena en memoria al registrar un override. Implementa routes_categories: GET "
    "/v2/categories (taxonomía con totales del periodo) y PATCH /v2/transactions/{id}/category "
    "{category, apply_to_merchant: bool}.",
    "pytest tests/test_categorize.py -q: precisión ≥ 0.85 en data/synthetic contra etiquetas "
    "esperadas que defines en el test; un override cambia la categoría de transacciones similares; "
    "explain.method describe el origen en una línea.",
    "Docstring con el algoritmo y por qué no se usa scikit-learn.",
    ["src/bond/insights/categorize.py", "src/bond/api/v2/routes_categories.py",
     "tests/test_categorize.py"],
    deps=["contract_v2", "synthetic_v2"], tests=["tests/test_categorize.py"],
)

task(
    "merchants_norm",
    "insights/merchants_norm.py: agrupar variantes de comercio",
    "canonical(description) y cluster(transactions) → grupos con nombre canónico: primero el catálogo, "
    "después normalización (mayúsculas, quitar '*', números de sucursal, sufijos MX/SA DE CV, fechas) y "
    "similitud difflib ≥ 0.82 entre los restantes. 'UBER *TRIP', 'UBER EATS MX' y 'UBR* PENDING' "
    "deben quedar en Uber / Uber Eats correctamente. Devuelve explain.",
    "pytest tests/test_merchants_norm.py -q con al menos 20 casos reales sintéticos.",
    "Docstring con reglas y umbral.",
    ["src/bond/insights/merchants_norm.py", "tests/test_merchants_norm.py"],
    deps=["contract_v2"], tests=["tests/test_merchants_norm.py"], tier="light",
)

task(
    "anomalies_changepoints",
    "insights/anomalies.py y changepoints.py: z robusto y cambios de régimen",
    "anomalies(transactions, by='merchant'|'category') → cargos con z robusto = 0.6745*(x-mediana)/MAD "
    "> 3.5 (mínimo 4 observaciones; si MAD=0 usa desviación relativa > 50 %), con ratio vs lo "
    "habitual y explain ('Este cargo de CFE es 2.8× lo habitual'). changepoints(monthly_series) por "
    "categoría: segmentación binaria con costo de varianza y penalización BIC, devuelve cambios con "
    "fecha, nivel antes/después y frase humana ('Tu gasto en delivery subió 35 % desde agosto').",
    "pytest tests/test_insights_stats.py -q: detecta la anomalía de CFE plantada, no marca la nómina, "
    "detecta un cambio de régimen sintético y no inventa cambios en series planas.",
    "Docstrings con fórmulas.",
    ["src/bond/insights/anomalies.py", "src/bond/insights/changepoints.py",
     "tests/test_insights_stats.py"],
    deps=["contract_v2", "synthetic_v2"], tests=["tests/test_insights_stats.py"],
)

task(
    "forecast_income",
    "insights/forecast.py, income.py y upcoming.py: pronóstico, ingresos recurrentes y próximos cargos",
    "income.detect(transactions) → fuentes de ingreso recurrentes (quincenal/mensual/irregular) con "
    "monto típico y próxima fecha. upcoming.charges(transactions, days=45) → próximos cargos "
    "recurrentes con fecha estimada (de leaks/recurrence), monto y si son fuga. forecast.monthly("
    "series) con Holt lineal (alpha, beta por búsqueda en rejilla minimizando SSE) y intervalo 80 % "
    "por residuales; forecast.balance(start_balance, days=30) suma ingresos y cargos esperados día a "
    "día y marca el día de menor margen. Todo con explain.",
    "pytest tests/test_forecast_income.py -q: detecta la nómina quincenal, próximos cargos coherentes "
    "con data/synthetic, el intervalo contiene el valor real en un backtest simple.",
    "Docstrings con método y supuestos.",
    ["src/bond/insights/forecast.py", "src/bond/insights/income.py", "src/bond/insights/upcoming.py",
     "tests/test_forecast_income.py"],
    deps=["contract_v2", "synthetic_v2"], tests=["tests/test_forecast_income.py"],
)

task(
    "new_leaks",
    "Fugas nuevas: prueba gratis convertida, comisión por divisas y servicios duplicados",
    "leaks/trials.py (free_trial_converted: cargo ≤ $10 o $0 seguido de cargo completo del mismo "
    "comercio a 6–31 días; confianza 0.85), leaks/fx_fees.py (fx_fee: comisión de conversión o "
    "cargo en USD con línea de comisión el mismo día; anual = promedio mensual × 12; confianza 0.8), "
    "leaks/overlap.py (overlapping_service: 2+ recurrentes activos de la misma subcategoría música, "
    "video o nube; la fuga es el más barato; confianza 0.75). Cada uno con evidence, details y la "
    "misma forma de Leak que v1. Regístralos en agents/auditor.py para que el run los produzca; no "
    "dupliques ahorro con ghost (si un servicio ya es fantasma, overlap no lo cuenta en el total).",
    "pytest tests/test_leaks_v2.py -q: detecta los 3 casos de expected_v2 y nada más en "
    "data/synthetic; suite completa verde.",
    "docs/fugas.md: sección por tipo nuevo con regla, confianza y ejemplo.",
    ["src/bond/leaks/trials.py", "src/bond/leaks/fx_fees.py", "src/bond/leaks/overlap.py",
     "src/bond/agents/auditor.py", "docs/fugas.md", "tests/test_leaks_v2.py"],
    deps=["contract_v2", "synthetic_v2"], tests=["tests/test_leaks_v2.py"],
)

task(
    "privacy_v2",
    "Monitor de salida, modo avión y borrar todo",
    "privacy/outbound.py: record(agent, destination, text) guarda OutboundEntry en outbound_log "
    "(nunca el texto completo: chars + preview de 120 caracteres ya tachado) y summary(). En "
    "core/llm.py: toda llamada live registra salida; si airplane está activo (BOND_AIRPLANE=1 o "
    "toggle en runtime) complete() responde como dry y emite un aviso, nunca llama a la red; el "
    "toggle vive en memoria y en la tabla agent_config. routes_privacy: GET /v2/privacy/summary "
    "(conteos de tachado del workspace, muestra antes/después de 3 líneas, llm_used, airplane, "
    "'datos personales que salieron: 0' calculado verificando que cada preview pasa "
    "privacy.verify), GET /v2/privacy/outbound, POST /v2/privacy/airplane {on}, DELETE /v2/data "
    "(borra DB, outbox y bandeja procesada; devuelve recibo con conteos).",
    "pytest tests/test_privacy_v2.py -q: modo avión impide red aunque haya ANTHROPIC_API_KEY "
    "(mock del cliente), cada llamada live deja entrada, DELETE deja todo vacío.",
    "docs/privacidad.md: secciones monitor de salida, modo avión y borrar todo.",
    ["src/bond/privacy/outbound.py", "src/bond/core/llm.py", "src/bond/api/v2/routes_privacy.py",
     "docs/privacidad.md", "tests/test_privacy_v2.py"],
    deps=["contract_v2"], tests=["tests/test_privacy_v2.py"],
)

task(
    "agents_registry",
    "Registro de agentes: estado, pausa, presupuesto de tokens y actividad",
    "product/agents_registry.py: agentes integrados (coordinador, auditor, negociador, constructor, "
    "consultor) + propios; status idle|working|paused derivado de eventos; pause/resume; "
    "presupuesto mensual de tokens (BOND_AGENT_BUDGET_TOKENS, editable) y uso desde el ledger; "
    "métricas (decisiones, fugas encontradas, dinero detectado) y últimas 3 decisiones. En "
    "agents/base.py: antes de correr, si el agente está en pausa emite evento 'paused' y se salta; "
    "si agotó el presupuesto corre en dry y emite 'budget_exhausted'. routes_agents: GET /v2/agents, "
    "PATCH /v2/agents/{id} {paused?, budget_tokens?}, GET /v2/agents/activity?agent=&run_id= "
    "(eventos de todas las corridas, más recientes primero, paginado).",
    "pytest tests/test_agents_registry.py -q: pausa salta al agente sin romper el run; presupuesto "
    "agotado fuerza dry; actividad paginada.",
    "docs/agentes.md: sección registro, pausa y presupuesto.",
    ["src/bond/product/agents_registry.py", "src/bond/agents/base.py",
     "src/bond/api/v2/routes_agents.py", "docs/agentes.md", "tests/test_agents_registry.py"],
    deps=["contract_v2"], tests=["tests/test_agents_registry.py"],
)

task(
    "watch_folder",
    "Carpeta vigilada y re-análisis programado",
    "ingest/watch.py: vigila BOND_WATCH_DIR por sondeo cada 2 s (sin dependencias nuevas); archivo "
    ".csv/.pdf estable (mismo tamaño en 2 sondeos) → crea una corrida igual que POST /runs y lo mueve "
    "a BOND_WATCH_DIR/procesados/. product/scheduler.py: tareas periódicas en asyncio (re-análisis del "
    "workspace cada BOND_REANALYZE_MINUTES; disparador 'weekly' para agentes propios mediante un "
    "registro de callbacks que otras tareas usan). Arranca watcher y scheduler en el lifespan de "
    "api/app.py (apagables con BOND_WATCH_DIR vacío). GET /v2/money/sources NO es tuyo.",
    "pytest tests/test_watch.py -q con tmp_path: soltar un CSV crea una corrida done y lo mueve; un "
    "archivo a medio escribir no se procesa.",
    "docs/demo.md: cómo usar la bandeja.",
    ["src/bond/ingest/watch.py", "src/bond/product/scheduler.py", "src/bond/api/app.py",
     "docs/demo.md", "tests/test_watch.py"],
    deps=["contract_v2", "workspace"], tests=["tests/test_watch.py"],
)

task(
    "apps_v2",
    "Apps v2: plantillas, presupuesto alimentado por Bond, comparativa honesta, versiones y diff",
    "replace/templates/: inventario, agenda_citas, gastos_compartidos, suscripciones_familia y "
    "presupuesto (además del cotizador existente), cada uno como MiniAppSpec válido para el validador. "
    "presupuesto se siembra con las categorías y montos reales del workspace (una fila por categoría "
    "con gasto del mes y meta editable). replace/compare.py: por familia, SaaS de referencia, costo "
    "anual del usuario, costo de la app ($0 local) y listas honestas covers/missing (p. ej. el "
    "cotizador no timbra CFDI). product/app_versions.py: versiones por spec y diff unificado del JSON "
    "ordenado. routes_apps: GET /v2/apps, /v2/apps/templates, POST /v2/apps/from-template "
    "{template, name}, GET /v2/apps/{id}/versions, /v2/apps/{id}/diff?from=&to=, "
    "/v2/apps/compare/{family}. Verifica que en el run demo la fuga de Alegra produce y publica el "
    "cotizador en el runtime local.",
    "pytest tests/test_apps_v2.py -q: cada plantilla valida, presupuesto refleja categorías, diff "
    "muestra el campo agregado; tests/test_e2e_core.py ya no necesita el xfail de mini-app (quítalo si "
    "pasa; no está en tu scope: anótalo).",
    "docs/miniapps.md: plantillas, comparativa y versiones.",
    ["src/bond/replace/templates/", "src/bond/replace/compare.py", "src/bond/product/app_versions.py",
     "src/bond/api/v2/routes_apps.py", "docs/miniapps.md", "tests/test_apps_v2.py"],
    deps=["contract_v2", "synthetic_v2", "workspace"], tests=["tests/test_apps_v2.py"],
)

# ---------------------------------------------------------------- Oleada 2: backend producto
task(
    "leaks_api",
    "Fugas v2: estados, confianza calibrada, línea de tiempo y API",
    "product/leak_state.py: transiciones válidas detected→proposed→sent→resolved|ignored y "
    "resolved_verified (solo desde sent o resolved); al confirmar una acción v1 pasa a sent. "
    "insights/calibration.py: calibración por 5 intervalos de confianza con las decisiones del "
    "usuario (resolved/ignored) y prior suave hacia la confianza original; explain dice con cuántas "
    "decisiones se calibró. routes_leaks: GET /v2/leaks?status=&kind=&sort=amount|ease, GET "
    "/v2/leaks/{id} (LeakV2 con timeline de cargos, explain en 3 niveles, acción asociada), PATCH "
    "/v2/leaks/{id} {status}. ease: 1 si hay email_contact en cancel_steps, 2 si hay pasos web, 3 si "
    "no hay.",
    "pytest tests/test_leaks_api.py -q: transiciones inválidas → 409; calibración baja la confianza "
    "si el usuario ignora casos de ese intervalo; orden por facilidad.",
    "Docstring del router con ejemplos (docs/api-v2.md lo consolida otra tarea).",
    ["src/bond/product/leak_state.py", "src/bond/insights/calibration.py",
     "src/bond/api/v2/routes_leaks.py", "tests/test_leaks_api.py"],
    deps=["workspace", "new_leaks"], tests=["tests/test_leaks_api.py"],
)

task(
    "money_api",
    "Dinero v2: resumen, tendencia, próximos cargos, pronóstico, anomalías, hábitos y fuentes",
    "product/money.py arma las respuestas a partir de workspace + insights. routes_money: summary "
    "(ingresos, gastos, balance, por categoría con % y variación vs periodo anterior, top 5 comercios "
    "normalizados), trend (6 periodos + pronóstico del siguiente con intervalo), upcoming (45 días), "
    "forecast (saldo proyectado 30 días y día de menor margen; saldo inicial = 0 si no se conoce, "
    "dilo en explain), anomalies, habits (changepoints) y sources (archivos/corridas con banco, "
    "periodo, movimientos, fecha y estado de la carpeta vigilada). Cada respuesta con explain y "
    "tx_refs para '¿De dónde sale?'.",
    "pytest tests/test_money_api.py -q contra data/synthetic: totales cuadran con una suma "
    "independiente en el test; periodos mes/trimestre/año.",
    "Docstring del router con ejemplos (docs/api-v2.md lo consolida otra tarea).",
    ["src/bond/product/money.py", "src/bond/api/v2/routes_money.py", "tests/test_money_api.py"],
    deps=["workspace", "categorize", "merchants_norm", "anomalies_changepoints", "forecast_income"],
    tests=["tests/test_money_api.py"],
)

task(
    "humanize",
    "Los agentes explican todo: narración humana en 3 niveles para cada decisión",
    "agents/narrate.py: funciones puras que convierten decisiones, fugas y acciones en Explain "
    "{short, detail, method, trace}. short en español natural, sin 'porque La categoría…' ni números "
    "crudos: 'Cancela Sports World: pagas $1,099 al mes y no hay señales de uso que lo justifiquen.' "
    "detail: 2–3 frases con la evidencia. trace: reglas y umbrales aplicados. Sustituye los textos "
    "actuales en coordinator.py, policy.py, negotiator.py y builder.py; los eventos de agentes llevan "
    "data.explain. Cubre todos los tipos de fuga (incluidos los nuevos) y todas las decisiones "
    "(cancelar, reclamar, reemplazar, ignorar, solo reportar). Fija la frase de 'Fuga detectada' para "
    "que no sea una lista '1) 2) 3)'.",
    "pytest tests/test_narrate.py -q: snapshot de las 11+ decisiones del run demo; ninguna short "
    "contiene 'porque La', 'confianza es 0.', ni montos sin formato $; suite completa verde.",
    "docs/explicaciones.md: cómo explican los agentes, con un ejemplo de cada nivel.",
    ["src/bond/agents/narrate.py", "docs/explicaciones.md", "src/bond/agents/coordinator.py", "src/bond/agents/policy.py",
     "src/bond/agents/negotiator.py", "src/bond/agents/builder.py", "tests/test_narrate.py"],
    deps=["new_leaks", "agents_registry"], tests=["tests/test_narrate.py"],
)

task(
    "consultant",
    "Agente Consultor: preguntas sobre tu dinero con herramientas locales, contexto encadenado y SSE",
    "agents/consultant_query.py: motor de consultas determinista sobre workspace e insights con "
    "herramientas tipadas: spend(metric, category?, merchant?, period), compare(period_a, period_b, "
    "by), top_merchants(period, n), income(period), leaks_summary(status?), upcoming(days), "
    "forecast(), anomalies(period), transactions(filters, limit≤20; solo descripciones tachadas). "
    "agents/consultant.py: ask(question, conversation_id?) → genera pasos y Answer. Modo dry: "
    "parser en español (regex + diccionario de categorías, comercios del catálogo, meses, 'este "
    "mes/trimestre/año', 'el trimestre pasado', 'octubre', 'compara X contra Y', 'cuánto gasté en', "
    "'mis suscripciones', 'qué cargos vienen', 'de dónde sale') que llena slots; preguntas de "
    "seguimiento ('¿y el trimestre pasado?', '¿y en Uber?') reutilizan los slots del último turno. "
    "Modo live: Claude con run_tool_loop y las mismas herramientas; a Claude solo llegan la pregunta "
    "(pasada por privacy.pipeline) y salidas de herramientas agregadas o tachadas (already_redacted "
    "solo en esas); si falla o está en modo avión, cae a dry. Ollama no se usa para responder. "
    "Respuesta en bloques (texto + métrica + gráfica/tabla cuando aplique), explain, tx_refs y "
    "pinnable (WidgetQuery) cuando la consulta es estructurada. Si la respuesta revela una fuga abierta "
    "incluye un bloque leak. Persiste conversaciones y turnos. routes_ask: POST /v2/ask (SSE step… "
    "answer, done), GET /v2/conversations, GET /v2/conversations/{id}. Registra 'consultor' en el "
    "registro de agentes y respeta pausa/presupuesto.",
    "pytest tests/test_consultant.py -q con 20 preguntas de demo y 5 encadenadas, cifras "
    "verificadas contra sumas independientes; prueba que ningún texto enviado al cliente LLM falso "
    "contiene PII sin tachar.",
    "docs/consultor.md: preguntas soportadas en dry, encadenadas y garantías de privacidad.",
    ["src/bond/agents/consultant.py", "docs/consultor.md", "src/bond/agents/consultant_query.py",
     "src/bond/api/v2/routes_ask.py", "tests/test_consultant.py"],
    deps=["money_api", "leaks_api", "agents_registry", "privacy_v2"],
    tests=["tests/test_consultant.py"], tier="heavy",
)

task(
    "formal_claims",
    "Reclamos formales PROFECO/banco para duplicados y comisiones (solo dry)",
    "actions/formal_claim.py: plantillas en español para queja ante la institución bancaria (UNE) y "
    "ante PROFECO para cargos duplicados y comisiones no reconocidas, llenas con comercio, fechas, "
    "montos, últimos 4 dígitos y nombre del perfil (con marcadores si faltan). Genera texto y un .md "
    "en outbox/formal/; JAMÁS se envía ni tiene destinatario de correo. Nueva ActionKind "
    "formal_claim como acción secundaria de duplicate_charge y fee en coordinator.py, con explain.",
    "pytest tests/test_formal_claim.py -q: se genera para el duplicado de Telcel; no hay camino de "
    "envío (el executor la rechaza si se intenta confirmar con envío).",
    "docs/acciones.md: sección reclamos formales con su advertencia legal breve (no es asesoría).",
    ["src/bond/actions/formal_claim.py", "src/bond/agents/coordinator.py", "docs/acciones.md",
     "tests/test_formal_claim.py"],
    deps=["humanize"], tests=["tests/test_formal_claim.py"],
)

task(
    "custom_agents",
    "Agentes propios: lenguaje natural → spec, YAML, prueba contra historial y ejecución por disparador",
    "product/custom_agents.py: CustomAgentSpec del contrato con validación estricta (solo métricas y "
    "efectos permitidos; permissions ⊆ [read, propose]). draft(text) → spec: live con Claude "
    "json_schema (texto pasado por privacy.pipeline); dry con plantillas por regex ('avísame si gasto "
    "en X pasa de $N al mes', 'resumen semanal', 'vigila mis suscripciones / si sube alguna', 'alerta "
    "si hay una fuga nueva', 'negocia retención' → effect propose). to_yaml(spec) legible con "
    "comentarios. backtest(spec) evalúa la condición mes a mes sobre el historial del workspace y "
    "devuelve hits. evaluate(trigger) corre los agentes activos: on_upload y on_leak desde un hook al "
    "final de agents/runs.py, weekly vía el registro del scheduler; el efecto crea una Proposal o una "
    "notificación, nunca una acción. Los agentes propios aparecen en el registro (pausa, presupuesto, "
    "actividad). routes_agents (amplía el archivo): POST /v2/agents/draft {text} → {spec, yaml}, POST "
    "/v2/agents {spec}, DELETE /v2/agents/{id}, POST /v2/agents/{id}/backtest.",
    "pytest tests/test_custom_agents.py -q: 6 frases → specs correctas en dry; backtest del agente "
    "'Uber > $1,500' coincide con un cálculo independiente; un agente activo crea propuesta al "
    "terminar un run; ninguna ruta permite efecto distinto de notify/propose.",
    "docs/agentes-propios.md: gramática soportada y ejemplos YAML.",
    ["src/bond/product/custom_agents.py", "docs/agentes-propios.md", "src/bond/agents/runs.py",
     "src/bond/api/v2/routes_agents.py", "tests/test_custom_agents.py"],
    deps=["agents_registry", "money_api", "leaks_api", "watch_folder"],
    tests=["tests/test_custom_agents.py"], tier="heavy",
)

task(
    "widgets",
    "Widgets fijados: respuestas del Consultor convertidas en tarjetas vivas",
    "product/widgets.py: guarda WidgetQuery con título; data(id) re-ejecuta la consulta con "
    "consultant_query sobre el workspace actual (si el periodo era relativo, 'este mes', se recalcula "
    "al periodo vigente) y devuelve bloques + explain + updated_at. routes_widgets: GET/POST/DELETE "
    "/v2/widgets, GET /v2/widgets/{id}/data, PATCH orden.",
    "pytest tests/test_widgets.py -q: fijar 'gasto en comida este mes', subir un mes nuevo y ver el "
    "widget recalculado.",
    "Docstring del router con ejemplos (docs/api-v2.md lo consolida otra tarea).",
    ["src/bond/product/widgets.py", "src/bond/api/v2/routes_widgets.py", "tests/test_widgets.py"],
    deps=["consultant"], tests=["tests/test_widgets.py"],
)

task(
    "proposals",
    "Bond notó: propuestas proactivas, incluida 'creo un agente para esto'",
    "product/proposals.py: generadores — upcoming_charge (cargo de una fuga abierta en ≤ 7 días), "
    "anomaly (anomalías del último periodo), new_leak (fuga nueva tras un run), budget (agente con "
    "≥ 80 % de presupuesto) y create_agent: si en conversaciones el mismo intent+slot se preguntó 3+ "
    "veces en 14 días, propone un agente propio con spec prellenada ('Veo que preguntas seguido por "
    "Uber. ¿Creo un agente que te avise si pasa de $1,500?', umbral = p75 mensual redondeado). "
    "Deduplicación por clave, supresión 'no vuelvas a sugerir' por clave. accept: upcoming_charge → "
    "devuelve el leak_id/acción para abrirla; create_agent → crea el agente (pausado hasta que el "
    "usuario confirme en la UI). routes_proposals: GET /v2/proposals, POST accept/dismiss "
    "{suppress: bool}. Se regeneran al terminar un run y en el scheduler.",
    "pytest tests/test_proposals.py -q: cada tipo aparece con data/synthetic + conversaciones de "
    "prueba; suprimir evita que reaparezca.",
    "docs/propuestas.md: cada tipo, cuándo aparece y cómo se suprime.",
    ["src/bond/product/proposals.py", "docs/propuestas.md", "src/bond/api/v2/routes_proposals.py", "tests/test_proposals.py"],
    deps=["consultant", "custom_agents", "anomalies_changepoints", "forecast_income"],
    tests=["tests/test_proposals.py"],
)

task(
    "verified_savings",
    "Ahorro verificado: cerrar el ciclo cuando el cargo desaparece",
    "product/verify_savings.py: tras cada run, para cada fuga en sent o resolved, si el periodo "
    "nuevo cubre la fecha esperada del siguiente cargo y el cargo no aparece (tolerancia ±5 días, "
    "mismo comercio normalizado), registra savings_verification y pasa la fuga a resolved_verified "
    "con explain ('Sports World no te cobró en diciembre: ahorro confirmado de $13,188 al año'); si "
    "el cargo sigue, crea una propuesta 'la baja no se aplicó'. Engánchalo al final de agents/runs.py "
    "junto al hook de agentes propios.",
    "pytest tests/test_verify_savings.py -q con dos corridas sucesivas (con y sin el cargo).",
    "docs/fugas.md: sección ahorro verificado.",
    ["src/bond/product/verify_savings.py", "docs/fugas.md", "src/bond/agents/runs.py", "tests/test_verify_savings.py"],
    deps=["custom_agents", "leaks_api", "proposals"], tests=["tests/test_verify_savings.py"],
)

task(
    "mcp_server",
    "Servidor MCP de solo lectura para conectar Bond a otros agentes",
    "src/bond/mcp/server.py con el SDK oficial `mcp` (añádelo a requirements.txt), transporte stdio, "
    "ejecutable con `python -m bond.mcp`. Herramientas de solo lectura: resumen_dinero(periodo), "
    "gasto(categoria|comercio, periodo), listar_fugas(estado?), proximos_cargos(dias), "
    "preguntar(pregunta) (usa el Consultor y devuelve el texto de los bloques). Nada de acciones. "
    "Todo resultado pasa por privacy.verify y se registra en el monitor de salida con destination "
    "mcp_client. routes_mcp: GET /v2/mcp/status (comando, herramientas, si hay llamadas recientes) y "
    "el JSON listo para claude_desktop_config.",
    "pytest tests/test_mcp.py -q: lista de herramientas, cada una responde con data/synthetic, "
    "ninguna expone PII, no existe herramienta de escritura.",
    "docs/mcp.md: instalación en Claude Desktop paso a paso y ejemplos de preguntas.",
    ["src/bond/mcp/", "requirements.txt", "src/bond/api/v2/routes_mcp.py", "docs/mcp.md",
     "tests/test_mcp.py"],
    deps=["consultant", "privacy_v2"], tests=["tests/test_mcp.py"],
)

task(
    "seed_demo",
    "Demo viva: historial sembrado, bandeja para el video y reinicio en un clic",
    "scripts/seed_demo.py: limpia y carga 2026-06..2026-10 como corridas de historial, deja "
    "2026-11.csv en data/demo_drop/ para soltarlo en la bandeja durante el video, fija 3 widgets "
    "(gasto en comida este mes, suscripciones del trimestre, ingresos vs gastos), crea el agente "
    "propio 'Uber > $1,500', publica el cotizador, marca Sports World como resolved_verified con su "
    "verificación, genera propuestas y 2 conversaciones de ejemplo. routes_demo: POST /v2/demo/reset "
    "(solo si BOND_DEMO=1) ejecuta el seed. Makefile: objetivo demo-video (BOND_DEMO=1, seed, demo). "
    "scripts/demo.sh: crea la bandeja y exporta BOND_WATCH_DIR.",
    "pytest tests/test_seed_demo.py -q: tras el seed, overview, widgets, agentes y apps no están "
    "vacíos; reset es idempotente.",
    "docs/demo.md: guion de la demo en vivo paso a paso (qué soltar, qué preguntar, qué mostrar).",
    ["scripts/seed_demo.py", "docs/demo.md", "src/bond/api/v2/routes_demo.py", "Makefile", "scripts/demo.sh",
     "tests/test_seed_demo.py"],
    deps=["watch_folder", "widgets", "custom_agents", "apps_v2", "verified_savings", "proposals"],
    tests=["tests/test_seed_demo.py"],
)

task(
    "backend_e2e_v2",
    "E2E v2: del archivo soltado a la respuesta del Consultor, sin red",
    "tests/test_e2e_v2.py con TestClient y dry: seed → soltar 2026-11 en la bandeja → esperar run → "
    "overview cambia → fuga nueva → propuesta → POST /v2/ask '¿cuánto gasté en comida este "
    "trimestre?' y '¿y el trimestre pasado?' con cifras verificadas → fijar widget → crear agente "
    "desde texto, backtest, activar → modo avión → MCP resumen → DELETE /v2/data. Mide tiempos y falla "
    "si el flujo tarda más de 20 s.",
    "pytest tests/test_e2e_v2.py -q y suite completa verde en una máquina limpia (make install).",
    "docs/e2e.md: sección v2; docs/api-v2.md: consolida la referencia de todos los endpoints v2 a partir de los docstrings de los routers.",
    ["tests/test_e2e_v2.py", "docs/e2e.md", "docs/api-v2.md"],
    deps=["seed_demo", "mcp_server", "formal_claims", "humanize"],
    tests=["tests/test_e2e_v2.py"], kind="tests",
)

task(
    "live_pass",
    "Pasada en vivo con Claude y Ollama (a mano, con claves locales)",
    "Con ANTHROPIC_API_KEY y Ollama locales (nunca en el repo): corre make demo-video en live, haz "
    "10 preguntas al Consultor, crea un agente desde texto, revisa el monitor de salida y confirma "
    "que solo salió texto tachado. Anota latencias, costo del ledger, fallos y respuestas raras.",
    "docs/live-pass.md completo; cualquier bug encontrado queda como nota con archivo y línea para "
    "el plan 3.",
    "docs/live-pass.md (sin claves, sin IPs, sin datos reales).",
    ["docs/live-pass.md"],
    deps=["backend_e2e_v2"], tier="heavy", kind="tests", agents=["human"],
)

# ---------------------------------------------------------------- Frontend
task(
    "shell_v2",
    "Shell v2: barra lateral estrecha, 5 secciones, ruteo por hash, periodo global, bordes rectos",
    "Rehaz App.tsx/App.module.css sobre lo que ya hay en main (rama feat/web-redesign fusionada): "
    "barra lateral 200 px / 56 px colapsada (botón y auto bajo 1024 px; preferencia guardada con "
    "try/catch), secciones Inicio · Fugas · Dinero · Apps · Agentes con contador en Fugas, logo "
    "reservado arriba (BondMark), pie con estado 'Esta compu: local · dry · N tachados', Buscar ⌘K "
    "(abre un evento que otra tarea atiende) y modo noche/claro (oscuro por defecto). Barra superior: "
    "selector de periodo Mes/Trimestre/Año con flechas ← → y etiqueta ('T4 2026'), campana con "
    "contador de propuestas, indicador IA local / modo avión, hueco para controles de presentación. "
    "web/src/router.ts (hash, con parámetros: #/fugas/:id, #/apps/:id, #/agentes/:tab, "
    "#/dinero/:tab, #/inicio/c/:conversationId). web/src/store/period.ts (zustand). globals.css y "
    "theme.ts: tokens v2 (radius 0 global, verdes y grises para oscuro y claro, degradado de fondo, "
    "vidrio con borde 1 px, sombras mínimas, escala de espacio y tipografía). Crea los puntos de "
    "entrada de cada pantalla como stubs que otras tareas reemplazan (NO los implementes): "
    "screens/home/HomeScreen.tsx, screens/fugas/FugasScreen.tsx, screens/dinero/DineroScreen.tsx, "
    "screens/apps/AppsScreen.tsx, screens/agentes/index.tsx (con pestañas Equipo, Actividad, Crear "
    "agente, Permisos y privacidad, Conectar que importan stubs team/TeamTab.tsx, "
    "activity/ActivityTab.tsx, create/CreateTab.tsx, privacy/PrivacyTab.tsx, connect/ConnectTab.tsx). "
    "El flujo viejo de 7 pasos deja de ser la navegación; mantén store/run.ts para lanzar análisis. "
    "Actualiza App.test.tsx (navegación, colapso, periodo, tema).",
    VERIFY_WEB + " App.test.tsx y a11y.test.tsx pasan.",
    "web/README.md: estructura v2 de carpetas, ruteo y cómo usar el mock.",
    ["web/src/App.tsx", "web/src/App.module.css", "web/src/App.test.tsx", "web/src/main.tsx",
     "web/src/globals.css", "web/src/theme.ts", "web/src/router.ts", "web/src/store/period.ts",
     "web/src/screens/home/", "web/src/screens/fugas/", "web/src/screens/dinero/",
     "web/src/screens/apps/", "web/src/screens/agentes/", "web/README.md"],
    deps=["contract_v2"], kind="frontend",
)

task(
    "ui_kit_v2",
    "UI kit v2 de bordes rectos: botones, tablas, pestañas, panel lateral, estados",
    "Reescribe web/src/components/ui con radius 0: Button (primario, secundario, fantasma, peligro, "
    "tamaños, cargando), Card/Panel (vidrio y sólido), Tabs, Table (densa, ordenable, fila "
    "seleccionable, sticky header), Badge/Tag por tipo de fuga, Drawer (panel lateral derecho con foco "
    "atrapado y Esc), Tooltip/Popover, Toggle, Input/Textarea, Meter (medidor de presupuesto), "
    "Skeleton, EmptyState, ErrorState (con reintentar), Toast, KPI (cifra mono + etiqueta + "
    "variación). Accesibles (roles, aria, foco visible). Actualiza screens/Kitchen.tsx como catálogo "
    "vivo en ambos temas.",
    VERIFY_WEB + " ui.test.tsx ampliado cubre cada componente.",
    "Comentario de cabecera por componente con props y ejemplo.",
    ["web/src/components/ui/", "web/src/screens/Kitchen.tsx"],
    deps=["shell_v2"], kind="frontend",
)

task(
    "charts",
    "Gráficas SVG propias: barras, línea con banda de pronóstico, dona, sparkline, calendario",
    "web/src/components/charts/: BarChart (agrupadas y apiladas), LineChart con banda de intervalo y "
    "tramo pronosticado punteado, Donut con leyenda, Sparkline, UpcomingCalendar (mes con cargos "
    "por día, color si es fuga) y Timeline de cargos. Sin librerías. Tooltips, ejes con formato $, "
    "colores de tokens, tabla alternativa oculta para lectores de pantalla, responsive con "
    "ResizeObserver, animación de entrada respetando reduced-motion.",
    VERIFY_WEB + " charts.test.tsx renderiza cada gráfica con fixtures v2.",
    "Comentario de cabecera por componente.",
    ["web/src/components/charts/"],
    deps=["shell_v2"], kind="frontend",
)

task(
    "code_panel",
    "Panel de código estilo VS Code: pestañas, números de línea, resaltado y diff",
    "web/src/components/CodePanel/: ventana compacta con barra (3 puntos, título), pestañas de "
    "archivo, números de línea, resaltado mínimo propio para json, yaml y texto (tokenizador simple, "
    "sin librerías), modo diff unificado y lado a lado (+ verde, − rojo, contexto colapsable), botón "
    "copiar, altura máxima con scroll, tema oscuro y claro. API: <CodePanel files=[{name, language, "
    "content}] /> y <DiffPanel name from to /> (calcula el diff con un LCS por líneas).",
    VERIFY_WEB + " CodePanel.test.tsx cubre resaltado, diff y copiar.",
    "Comentario de cabecera con ejemplos.",
    ["web/src/components/CodePanel/"],
    deps=["shell_v2"], kind="frontend",
)

task(
    "explain_ui",
    "'¿Cómo lo calculé?' y '¿De dónde sale?': explicaciones en 3 niveles y traza",
    "web/src/components/Explain/: <Explain explain /> plegable (línea corta siempre visible, detalle "
    "al abrir, 'Ver traza' muestra los pasos con herramienta, entrada, resultado y ms y abre la traza "
    "como JSON en CodePanel); <TraceLink txRefs> que convierte una cifra en enlace con popover de los "
    "movimientos que la forman ([N mov.]); <AgentSteps steps live /> lista de pasos en vivo con "
    "presencia del agente para usar mientras llega un SSE.",
    VERIFY_WEB + " Explain.test.tsx.",
    "Comentario de cabecera.",
    ["web/src/components/Explain/"],
    deps=["ui_kit_v2", "code_panel"], kind="frontend",
)

task(
    "home_screen",
    "Inicio estilo Gemini: Consultor, respuestas en bloques, encadenadas, widgets fijados y 'Bond notó'",
    "screens/home/: saludo grande (Lora) 'Hola' + caja de pregunta central (Enter envía, Shift+Enter "
    "salto, autoexpande) y 4 chips sugeridos. Al preguntar, la vista pasa a conversación: los pasos "
    "llegan por SSE con AgentSteps y la respuesta se pinta por bloques (text, metric con KPI, chart con "
    "charts, table con Table, leak con tarjeta y botón 'Ver fuga', suggestion como chips), con Explain "
    "y TraceLink. Preguntas encadenadas en la misma conversación. Botón 'Fijar en Inicio' cuando "
    "pinnable existe. Vista de inicio sin conversación: debajo de la caja, franja 'Bond notó' "
    "(propuestas con aceptar, descartar y 'no vuelvas a sugerir'; create_agent lleva a "
    "#/agentes/crear con la spec prellenada) y rejilla de widgets fijados vivos (recargar, quitar, "
    "reordenar). Columna secundaria plegable con historial de conversaciones. Estado primera vez: "
    "soltar archivos o 'Probar con datos de ejemplo'; mientras analiza, el agente narra los eventos "
    "(usa store/run.ts y el SSE v1). Atiende el evento global 'bond:ask' para preguntar desde ⌘K.",
    VERIFY_WEB + " HomeScreen.test.tsx: preguntar, recibir bloques, encadenar, fijar, aceptar y "
    "suprimir propuesta, estado primera vez.",
    "web/README.md: sección Inicio (no está en tu scope: deja el texto en el handoff).",
    ["web/src/screens/home/"],
    deps=["ui_kit_v2", "charts", "explain_ui"], tier="heavy", kind="frontend",
)

task(
    "fugas_screen",
    "Fugas: bandeja con estados, panel de evidencia, correo y reclamo formal",
    "screens/fugas/: fila de KPI (detectado, confirmado, conseguido verificado con su explain), "
    "pestañas Por aprobar · Enviadas · Resueltas · Ignoradas, filtro por tipo (incluye los 3 nuevos), "
    "orden por monto o 'más fácil primero'. Tabla densa (ID mono, comercio, tipo, decisión short del "
    "agente, al mes, al año, confianza, acción). Al abrir (#/fugas/:id) Drawer con Timeline de cargos, "
    "Explain, confianza calibrada con su explicación, vista previa del correo (perfil: nombre, correo, "
    "últimos 4) con Enviar (flujo confirm_token v1) o Descartar, reclamo formal PROFECO/banco como "
    "documento descargable cuando exista, y cambio de estado (ignorar, marcar resuelta). Éxito: toast "
    "y la fila cambia de pestaña.",
    VERIFY_WEB + " FugasScreen.test.tsx.",
    "En el handoff: estados y acciones soportadas.",
    ["web/src/screens/fugas/"],
    deps=["ui_kit_v2", "charts", "explain_ui"], kind="frontend",
)

task(
    "dinero_screen",
    "Dinero: ingresos y gastos, categorías corregibles, tendencia con pronóstico, calendario y fuentes",
    "screens/dinero/ (usa el periodo global): KPI ingresos, gastos, balance y variación; Donut de "
    "categorías con lista y corrección inline (PATCH categoría, opción 'aplicar a este comercio', "
    "toast 'Bond aprendió'); LineChart de 6 periodos + pronóstico con banda; top comercios "
    "normalizados; UpcomingCalendar de próximos cargos y saldo proyectado con el día de menor "
    "margen marcado; anomalías y hábitos como tarjetas con Explain. Toda cifra con TraceLink. Pestaña "
    "Fuentes (#/dinero/fuentes): lista de estados de cuenta (banco, periodo, movimientos, fecha), "
    "zona para soltar (reutiliza components/Dropzone.tsx) y estado de la carpeta vigilada.",
    VERIFY_WEB + " DineroScreen.test.tsx: cambio de periodo recalcula, corrección de categoría.",
    "En el handoff: qué endpoint alimenta cada bloque.",
    ["web/src/screens/dinero/"],
    deps=["ui_kit_v2", "charts", "explain_ui"], kind="frontend",
)

task(
    "apps_screen",
    "Apps: galería, catálogo con comparativa honesta, editar con lenguaje natural mostrando el diff",
    "screens/apps/: galería de apps del usuario (miniatura viva: iframe escalado de la URL publicada "
    "o SpecPreview), estado borrador/publicada, abrir, editar, publicar. Catálogo 'Bond puede "
    "construir' con las 6 plantillas, cada una con la comparativa (SaaS que reemplaza, $ al año vs "
    "$0, cubre / no cubre con honestidad) y 'Crear'. Vista de app (#/apps/:id): app embebida, caja "
    "'Edítala con lenguaje natural' → muestra DiffPanel de la spec v_n → v_n+1 y botones Aplicar / "
    "Descartar, lista de versiones con diff entre cualquiera de ellas. Reutiliza SpecPreview.tsx si "
    "sirve.",
    VERIFY_WEB + " AppsScreen.test.tsx.",
    "En el handoff: flujo de edición.",
    ["web/src/screens/apps/"],
    deps=["ui_kit_v2", "code_panel", "charts"], kind="frontend",
)

task(
    "agentes_team",
    "Agentes: mapa del equipo, tarjetas vivas, pausa, presupuesto y bitácora con repetición",
    "screens/agentes/team/: TeamMap (SVG: Coordinador al centro, Auditor, Negociador, Constructor y "
    "Consultor alrededor, agentes propios en un anillo exterior; aristas que se animan y nodo que "
    "pulsa cuando llegan eventos de ese agente; deja un slot <TeamMapBackground/> para la tarea de "
    "vgpu). Tarjetas por agente: presencia, rol, estado, herramientas, permisos, métricas, últimas 3 "
    "decisiones (short + Explain), Toggle pausar, Meter de presupuesto editable. "
    "screens/agentes/activity/: bitácora filtrable por agente y corrida, cada evento con Explain, y "
    "repetición de un análisis (barra de tiempo que reproduce los eventos en el TeamMap a 1×/4×). "
    "Implementa el contenedor de pestañas screens/agentes/index.tsx sin tocar los stubs de create, "
    "privacy y connect.",
    VERIFY_WEB + " TeamTab.test.tsx y ActivityTab.test.tsx.",
    "En el handoff: cómo se conectan eventos y mapa.",
    ["web/src/screens/agentes/team/", "web/src/screens/agentes/activity/",
     "web/src/screens/agentes/index.tsx"],
    deps=["ui_kit_v2", "charts", "explain_ui"], kind="frontend",
)

task(
    "agentes_create",
    "Crear agente: lenguaje natural → YAML en el panel de código → prueba contra historial → activar",
    "screens/agentes/create/: asistente en 4 pasos en una sola vista: 1) objetivo en texto con 4 "
    "plantillas (Vigila suscripciones, Resumen semanal, Alerta por categoría, Negociador de "
    "retención) y soporte de spec prellenada desde una propuesta; 2) Bond genera la spec y la muestra "
    "como YAML en CodePanel (editable; los cambios se validan) junto a un resumen humano del "
    "disparador, condición, efecto y permisos; 3) 'Probar contra mi historial': gráfica de barras "
    "por periodo marcando cuándo habría disparado y el conteo; 4) Activar con confirmación explícita "
    "('solo puede leer y proponer'). Éxito: lleva a Equipo con el nuevo agente resaltado.",
    VERIFY_WEB + " CreateTab.test.tsx.",
    "En el handoff: frases de ejemplo que funcionan en dry.",
    ["web/src/screens/agentes/create/"],
    deps=["ui_kit_v2", "code_panel", "charts"], kind="frontend",
)

task(
    "agentes_privacy_connect",
    "Permisos y privacidad + Conectar (MCP)",
    "screens/agentes/privacy/: matriz agente × permiso (leer movimientos, leer fugas, proponer "
    "acciones, enviar con confirmación, salir a la nube) de solo lectura; monitor de salida con el "
    "contador grande 'Datos personales que salieron de tu compu: 0' y la lista de envíos (agente, "
    "destino, caracteres, vista previa tachada); antes/después del tachado de 3 líneas en DiffPanel; "
    "Toggle modo avión; 'Borrar todo' con confirmación escrita y recibo; exportar reporte de "
    "privacidad (descarga .md generado en cliente). screens/agentes/connect/: estado del servidor "
    "MCP, herramientas disponibles (todas de solo lectura), configuración para Claude Desktop en "
    "CodePanel con copiar y 3 preguntas de ejemplo.",
    VERIFY_WEB + " PrivacyTab.test.tsx y ConnectTab.test.tsx.",
    "En el handoff: qué se muestra en modo avión.",
    ["web/src/screens/agentes/privacy/", "web/src/screens/agentes/connect/"],
    deps=["ui_kit_v2", "code_panel"], kind="frontend",
)

task(
    "palette_notifications",
    "Paleta ⌘K y notificaciones",
    "web/src/components/CommandPalette/: ⌘K / Ctrl+K abre una paleta con navegación a secciones y "
    "pestañas, 'Preguntar a Bond: <texto>' (navega a Inicio y emite 'bond:ask'), 'Crear agente', "
    "'Analizar con datos de ejemplo', 'Modo avión', búsqueda de fugas y apps por nombre; teclado "
    "completo. web/src/components/Notifications/: panel de la campana con propuestas (aceptar, "
    "descartar) y opción para activar notificaciones del navegador (Notification API, solo si el "
    "usuario lo pide; con try/catch). Conéctalos en App.tsx.",
    VERIFY_WEB + " CommandPalette.test.tsx y Notifications.test.tsx.",
    "web/README.md: atajos (anótalo en el handoff si no está en tu scope).",
    ["web/src/components/CommandPalette/", "web/src/components/Notifications/", "web/src/App.tsx"],
    deps=["ui_kit_v2"], kind="frontend",
)

task(
    "vgpu_accents",
    "Acentos vivos con vgpu (WebGPU) y respaldo CSS",
    "Añade la dependencia vgpu (npm install vgpu --prefix web) y lee su documentación local "
    "(node_modules/vgpu y `npx vgpu examples`) antes de usarla; no inventes su API. "
    "web/src/components/vgpu/: AgentField (campo de partículas sutil verde que acelera cuando hay "
    "eventos de agentes) para el fondo del TeamMap y para la presencia del agente en Inicio, y "
    "RedactionShimmer (efecto al tachar). Detección de WebGPU; si no hay soporte, hay "
    "prefers-reduced-motion o falla la inicialización, respaldo en CSS ya existente. Límite de 30 fps "
    "y pausa con la pestaña oculta. Integra en TeamMap (slot) y AgentPresence.",
    VERIFY_WEB + " En Safari/Firefox sin WebGPU no hay errores en consola y se ve el respaldo.",
    "web/README.md: nota sobre vgpu y el respaldo (en el handoff si no está en tu scope).",
    ["web/src/components/vgpu/", "web/src/components/AgentPresence.tsx",
     "web/src/components/AgentPresence.module.css", "web/src/screens/agentes/team/TeamMap.tsx",
     "web/package.json", "web/package-lock.json"],
    deps=["agentes_team", "home_screen"], kind="frontend",
)

task(
    "presentation_mode",
    "Modo presentación: la demo con ritmo de video en un clic",
    "web/src/store/presentation.ts y web/src/components/PresentationControls/: botón en la barra "
    "superior (solo si /v2/demo/reset responde) que reinicia la demo y reproduce un guion con pausas "
    "controlables: Inicio con widgets → 'Bond notó' → pregunta '¿Cuánto gasté en suscripciones este "
    "trimestre?' y '¿y el trimestre pasado?' → fijar widget → Fugas con Sports World abierta → Apps "
    "editar cotizador con diff → Agentes mapa en vivo → Crear agente desde una propuesta → Privacidad "
    "con 0 datos personales. Atajos: espacio pausa, → siguiente, Esc sale. Conéctalo en App.tsx.",
    VERIFY_WEB + " presentation.test.ts recorre el guion con el mock.",
    "docs/video.md: el guion final alineado con el modo presentación (anótalo en el handoff si no "
    "está en tu scope).",
    ["web/src/store/presentation.ts", "web/src/components/PresentationControls/", "web/src/App.tsx"],
    deps=["palette_notifications", "home_screen", "fugas_screen", "apps_screen", "agentes_team",
          "agentes_create", "agentes_privacy_connect"],
    kind="frontend",
)

task(
    "frontend_integration",
    "Integración final: web v2 contra el backend real, limpieza y revisión de calidad",
    "Cambia el valor por defecto a la API real (mock solo con VITE_BOND_MOCK=1), ajusta "
    "web/src/api/v2 a lo que el backend devuelve de verdad (el contrato manda; si el backend se "
    "desvió, anótalo), elimina pantallas y pruebas v1 que ya no se usan (screens/*.tsx planos, "
    "StepIndicator) sin romper la carga de análisis, recorre las 5 secciones con make demo-video y "
    "arregla todo lo que falle. Crea docs/ux-checklist-v2.md y márcalo: 5 estados por pantalla, "
    "contraste AA en ambos temas, foco visible, barra colapsada a 900 px, sin errores en consola, "
    "ninguna pantalla vacía tras el seed, cifras iguales entre Inicio, Fugas y Dinero.",
    "make check verde; npm --prefix web run test y build verdes; checklist completo con capturas "
    "descritas.",
    "web/README.md y docs/ux-checklist-v2.md.",
    ["web/src/", "web/README.md", "docs/ux-checklist-v2.md"],
    deps=["presentation_mode", "vgpu_accents", "dinero_screen", "backend_e2e_v2"],
    tier="heavy", kind="frontend",
)


if __name__ == "__main__":
    keys = [t["key"] for t in T]
    assert len(keys) == len(set(keys)), "claves duplicadas"
    for t in T:
        for d in t["depends_on"]:
            assert d in keys[: keys.index(t["key"])], f"{t['key']} depende de {d} que no va antes"
    json.dump(T, sys.stdout, ensure_ascii=False, indent=1)
    sys.stdout.write("\n")
