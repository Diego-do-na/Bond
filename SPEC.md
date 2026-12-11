# Bond: SPEC v2 (fuente de verdad para el tablero de Cauce)

> Versión 2, 10 dic 2026, 21:40. Reemplaza al borrador v1. Todo lo marcado **[SUPUESTO]** es una decisión tomada por Diego con Claude para no bloquear el arranque; el equipo puede corregirla, pero si se corrige después de aplicar el tablero hay que agregar tareas con `cauce add`, no editar las existentes.
> Entrega: sábado 12 dic, 12:00 p.m. (UTC−6). Repo público, video de 2 min visible sin cuenta, descripción (problema, cómo se usa, cómo se usaron agentes).

## 0. Decisiones cerradas

| # | Decisión | Valor |
|---|---|---|
| D1 | Backend | Python 3.11+, FastAPI, Pydantic v2, SQLAlchemy 2, pytest |
| D2 | Frontend | React 18 + Vite + TypeScript, vitest; una sola base responsiva (celular y escritorio) |
| D3 | Modelo de nube para agentes | Claude por API detrás de un solo adaptador (`src/bond/core/llm.py`). Una clave por desarrollador en `.env`; una clave con límite de gasto para el demo. **[SUPUESTO]** |
| D4 | IA local | Ollama. Por defecto `qwen3.5:9b` en la compu de Angel vía Tailscale (`OLLAMA_URL=http://<IP-tailscale-de-Angel>:11434`); respaldo `qwen2.5:14b` en localhost. Siempre `"think": false`, `temperature: 0`, una petición a la vez, timeout 20 s. Solo refuerza el tachado de nombres. Bond funciona igual si no responde. |
| D5 | Frontera de privacidad | `bond-core` (ingest + privacy + leaks + agents + API) corre **en la compu del usuario**. Lo único que sale a internet es: texto ya tachado hacia la API de Claude, y la especificación + datos de la mini-app hacia `bond-host`. Ningún estado de cuenta crudo sale de la máquina. |
| D6 | Correos de baja | Se envían de verdad con confirmación de un clic, mediante adaptador SMTP (contraseña de aplicación) o Resend. **Lista blanca de destinatarios**: en demo solo dominios del equipo. Modo `dry_run` por defecto. **[SUPUESTO]** |
| D7 | Mini-app | Es una **especificación** (`MiniAppSpec`: tablas, campos, fórmulas, vistas) que un motor propio materializa: tablas dinámicas en Postgres/SQLite, CRUD genérico y un renderizador React genérico. La edición en lenguaje natural produce un *diff* de la especificación y una migración. No se genera ni despliega código nuevo por mini-app. |
| D8 | Caso de mini-app del demo | Cotizador: clientes, productos, cotizaciones con partidas (cantidad × precio, IVA 16 %, total), vista de lista, formulario y detalle imprimible. |
| D9 | Hosting | `bond-host` (FastAPI + Postgres) en Render o Fly con Postgres de Neon o Supabase; frontend del renderizador servido por el mismo host. `bond-core` no se aloja. Cuentas de una sola persona. **[SUPUESTO]** |
| D10 | Fugas del demo | Suscripción fantasma, aumento de precio sin aviso, cargo duplicado. Comisiones evitables se implementan pero se cortan primero si falta tiempo. |
| D11 | Formatos de entrada | CSV primero (MUST). PDF después (COULD). Solo datos sintéticos en repo, pruebas y video. |
| D12 | Qué se corta si no alcanza | Primero: PDF, comisiones evitables, extra de Deska, segunda mini-app. Nunca: CSV → tachado → 3 fugas → 1 correo enviado → 1 cotizador publicado y editable. Punto de control: viernes 6:00 p.m. |
| D13 | Extra Deska | No se intenta. Solo si el viernes a las 6 p.m. el hilo mínimo ya funciona. |
| D14 | Congelar código | Viernes 10:00 p.m. Grabar sábado temprano. Subir entrega antes de las 11:00 a.m. y actualizar si hace falta. |
| D15 | Cauce en el repo | Se usa como herramienta de trabajo. Al congelar, se elimina `orchestration/` de `main` y la descripción de la entrega lo menciona como herramienta, no como parte del producto. |
| D16 | Rebanadas (dueños humanos, no afectan al router) | A: ingest + privacy + datos sintéticos. B: leaks + agents. C: replace (motor de mini-apps) + bond-host. D: web + actions + demo, README y video. Nombres: **[COMPLETAR]** |
| D17 | Idioma | UI, correos y textos al usuario en español de México. Código, nombres de archivos y commits en inglés. |

## 1. Qué es Bond

Plataforma **cero-chat** impulsada por agentes. Una persona o PyME sube sus estados de cuenta y recibe, sin escribirle a nadie: las fugas de dinero detectadas con su ahorro mensual y anual, las bajas y reclamos ya ejecutados con su confirmación, y una mini-app propia que reemplaza al SaaS que estaba pagando de más.

Criterios del jurado que guían todo (100 pts + 10):
- **Punta a punta (30):** en el video alguien sube un CSV y termina con un correo enviado y un cotizador en línea. Nada manual, nada simulado.
- **Agentes hacen el trabajo (25):** el coordinador decide por cada fuga entre cancelar, reclamar, reemplazar o ignorar, con umbrales y herramientas reales, y esa decisión se ve en pantalla en vivo.
- **Consumidor (20):** se entiende sin explicación, móvil primero, un botón por acción.
- **Originalidad (15):** privacidad local antes de la nube, cero-chat, reemplazo de SaaS por mini-apps generadas.
- **Video y descripción (10).**

## 2. Flujo de usuario (= guion del video)

1. **Sube.** Arrastra 3 a 6 CSV. Aviso visible: "Tus datos se tachan en tu compu antes de salir a internet".
2. **Tachado.** Barra con conteos: 14 nombres, 3 cuentas, 2 correos tachados. Botón "ver muestra" con 3 líneas antes/después.
3. **Agentes en vivo.** Panel con el coordinador y los especialistas (Auditor, Negociador, Constructor). Cada tarjeta muestra qué herramienta usó y qué decidió, con un renglón por decisión.
4. **Reporte.** Tres fugas con monto mensual y anual, confianza y evidencia (las transacciones que lo prueban). Total ahorrado arriba.
5. **Acciones.** Por fuga, la acción que eligió el coordinador y un botón: "Enviar baja", "Enviar reclamo" o "Reemplazar por mini-app". Un clic confirma. Aparece "Enviado a ... a las ...".
6. **Mini-app.** El Constructor muestra la propuesta del cotizador, la publica y da el enlace. Se abre en el celular. Se le escribe "agrega campo de descuento" y la app cambia.
7. **Cierre.** Pantalla de resumen: ahorro anual, acciones ejecutadas, apps creadas.

## 3. Arquitectura

```
[usuario]  --CSV-->  bond-core (local, FastAPI :8000)          bond-host (nube)
                      ingest -> privacy -> leaks                  Postgres
                          |            \-> Ollama (Tailscale)     miniapp engine (CRUD)
                      agents (coordinador + especialistas)  --publish spec+seed-->  /apps/{id}
                          |-> llm.py -> Claude API (solo texto tachado)
                      actions -> SMTP/Resend (lista blanca)
                      web API (SSE eventos) <- React (web/)         React runtime (host/web/)
```

Repos y carpetas (monorepo `Bond`):
```
pyproject.toml            # pytest pythonpath=["."], paquete bond
src/bond/
  core/        models.py config.py llm.py ollama.py events.py storage.py
  ingest/      csv_parser.py normalize.py merchants.py dedupe.py pdf_parser.py pipeline.py
  privacy/     regex_redact.py header_strip.py llm_redact.py verify.py pipeline.py audit.py
  leaks/       recurrence.py ghost.py price_increase.py duplicates.py fees.py savings.py report.py explain.py
  actions/     templates.py cancel_email.py claim_email.py steps.py sender.py executor.py
  replace/     spec.py evaluator.py generator.py validator.py engine.py crud.py formulas.py views.py nl_edit.py migrate.py publish.py examples/cotizador.py
  agents/      base.py tools.py auditor.py negotiator.py builder.py coordinator.py policy.py runs.py ledger.py
  api/         app.py routes_upload.py routes_runs.py routes_report.py routes_actions.py routes_apps.py
host/          app.py (bond-host) + Dockerfile + render.yaml + web/ (runtime React)
web/           Vite + React (producto)
scripts/       gen_synthetic.py gen_synthetic_pdf.py check_secrets.py check_all.sh demo.sh privacy_bench.py
data/synthetic/
tests/         (pytest; un archivo por módulo)
docs/
```

## 4. Contratos de datos (congelados; cambiarlos exige tarea nueva)

Todos son modelos Pydantic v2 en `src/bond/core/models.py`, serializables a JSON. Fechas ISO-8601 `YYYY-MM-DD`. Montos `Decimal` con 2 decimales, **positivo = cargo (sale dinero)**, negativo = abono. Moneda ISO (`MXN`).

```python
class Transaction(BaseModel):
    id: str                 # sha1(fecha|monto|descripcion_normalizada|fuente)[:16]
    date: date
    amount: Decimal         # positivo = cargo
    currency: str = "MXN"
    description: str        # YA TACHADA cuando sale de privacy
    merchant: str | None    # canónico: "Netflix", "Spotify", "Telcel"
    category: str | None    # "streaming", "telecom", "gym", "software", "bank_fee", "other"
    source: str             # nombre del archivo de origen
    raw_hash: str           # sha256 de la línea original; nunca se guarda la línea cruda

class LeakKind(str, Enum): ghost_subscription, price_increase, duplicate_charge, avoidable_fee

class Leak(BaseModel):
    id: str
    kind: LeakKind
    merchant: str
    monthly_amount: Decimal
    annual_amount: Decimal
    confidence: float          # 0..1
    evidence: list[str]        # ids de Transaction
    summary: str               # una frase para el usuario, es-MX
    details: dict              # por kind: p.ej. {"old_price":..., "new_price":..., "since":...}

class ActionKind(str, Enum): cancel_email, claim_email, replace_with_miniapp, ignore

class Action(BaseModel):
    id: str
    leak_id: str
    kind: ActionKind
    status: Literal["proposed","confirmed","sent","failed","skipped"]
    rationale: str             # por qué el coordinador eligió esto
    payload: dict              # cancel/claim: {"to","subject","body","steps":[...]}; replace: {"app_spec_id"}
    executed_at: datetime | None
    result: dict | None        # p.ej. {"provider":"smtp","message_id":...}

class FieldType(str, Enum): text, number, money, date, bool, select, ref, computed
class Field(BaseModel):  name, label, type, required=False, options=None, ref_table=None, formula=None
class Table(BaseModel):  name, label, fields: list[Field]
class ViewKind(str, Enum): list, form, detail
class View(BaseModel):   name, kind, table, columns: list[str] | None, title
class MiniAppSpec(BaseModel):
    id, name, description, version: int, tables: list[Table], views: list[View], seed: dict[str, list[dict]] = {}

class SpecDiff(BaseModel): add_fields, remove_fields, add_tables, rename, change_views  # listas tipadas

class AgentEvent(BaseModel):
    run_id: str; ts: datetime; agent: Literal["coordinator","auditor","negotiator","builder","privacy"]
    type: Literal["started","tool_call","tool_result","decision","finished","error"]
    message: str; data: dict = {}
```

Fórmulas (`Field.type == computed`): expresiones aritméticas sobre campos de la misma fila (`qty * unit_price`, `subtotal * 0.16`), evaluadas con un evaluador seguro propio (sin `eval`).

## 5. Módulos y criterios de aceptación

### 5.1 core
- `config.py`: carga `.env`; variables: `ANTHROPIC_API_KEY`, `BOND_LLM_MODEL`, `OLLAMA_URL`, `OLLAMA_MODEL`, `BOND_DB_URL` (default `sqlite:///bond.db`), `EMAIL_PROVIDER` (`dry|smtp|resend`), `SMTP_*`, `RESEND_API_KEY`, `EMAIL_ALLOWLIST`, `BOND_HOST_URL`, `BOND_HOST_TOKEN`. Falta de clave de nube ⇒ modo `dry` que devuelve respuestas deterministas marcadas `"stub": true`, nunca excepción.
- `llm.py`: `complete(prompt, *, tools=None, json_schema=None, tier="standard") -> LLMResult`; reintentos, timeout, registro de tokens por llamada en `ledger`. Nunca recibe texto sin tachar: tiene un guardia que rechaza entradas con 10+ dígitos seguidos o `@` salvo bandera `already_redacted=True` puesta por `privacy.pipeline`.
- `ollama.py`: `generate(prompt) -> str | None` con `think:false`, `temperature:0`, timeout 20 s, `None` en cualquier error.
- `events.py`: `EventBus` en memoria por `run_id`, `publish(AgentEvent)`, `subscribe(run_id)` async generator para SSE.
- `storage.py`: SQLAlchemy; tablas `runs`, `transactions`, `leaks`, `actions`, `app_specs`, `events`.

### 5.2 ingest (local)
- CSV: detecta codificación (utf-8, latin-1), delimitador (`,` `;` `\t`), fila de encabezado; mapea columnas por sinónimos (`fecha|date|fecha operación`, `descripción|concepto|detalle`, `cargo|retiro|débito`, `abono|depósito|crédito`, `monto|importe|amount`). Soporta formato de una columna con signo y de dos columnas cargo/abono. Montos `"$1,234.56"`, `"1.234,56"`, `"(120.00)"`. Fechas `dd/mm/yyyy`, `yyyy-mm-dd`, `dd-MMM-yy` español.
- `merchants.py`: tabla de patrones → canónico + categoría (mínimo 40 comercios comunes en MX: Netflix, Spotify, Disney+, HBO Max, Amazon Prime, YouTube Premium, Apple, Google, Microsoft 365, Adobe, Canva, Dropbox, iCloud, Telcel, AT&T, Totalplay, Izzi, Megacable, CFE, Smart Fit, Sports World, Uber One, Rappi Pro, DiDi, Mercado Libre, Zoom, Slack, Notion, GitHub, Shopify, Wix, Squarespace, Mailchimp, HubSpot, QuickBooks, Alegra, Bind, Contpaqi, comisiones bancarias por banco).
- `dedupe.py`: elimina transacciones repetidas entre archivos que se traslapan (mismo `id`).
- PDF (COULD): `pdfplumber`, tablas de movimientos; si no reconoce, error claro.
- Aceptación: `tests/test_ingest_*.py` pasan; los 6 CSV sintéticos cargan en < 2 s y producen el número exacto de transacciones documentado en `data/synthetic/README.md`.

### 5.3 privacy (local)
Cadena fija: `header_strip` → `regex_redact` → `llm_redact` (opcional) → `verify` → `audit`.
- `regex_redact`: tarjeta (13-19 dígitos con o sin espacios/guiones, validación Luhn opcional), CLABE (18), cuenta (10-11 dígitos), teléfono MX (10 dígitos con o sin +52), correo, RFC (persona física y moral), CURP, IBAN. Sustitutos `[TARJETA]`, `[CLABE]`, `[CUENTA]`, `[TEL]`, `[EMAIL]`, `[RFC]`, `[CURP]`. No toca montos, fechas, ni referencias de 1 a 9 dígitos.
- `header_strip`: descarta todo lo anterior a la primera fila de movimientos (nombre del titular, dirección, número de cliente). Para CSV, descarta filas sin fecha válida.
- `llm_redact`: solo descripciones que contengan 2+ palabras capitalizadas consecutivas que no sean comercio conocido; manda lotes de ≤ 12 líneas con prompt fijo y `temperature 0`; si Ollama devuelve `None` o cambia montos/fechas, se conserva la entrada original.
- `verify`: después de todo, ninguna descripción contiene 10+ dígitos seguidos, `@`, ni patrón RFC/CURP; si lo contiene, se reemplaza la descripción entera por `[DESCRIPCION_TACHADA]`.
- `audit`: cuenta por tipo lo tachado (nunca los valores) y lo expone al frontend.
- Aceptación: sobre el corpus sintético con PII plantada, recall 100 % en regex para formatos fijos; `tests/test_privacy_verify.py` demuestra que nada con 10+ dígitos o `@` llega a `llm.py`.

### 5.4 leaks
- `recurrence`: agrupa por `merchant`, detecta cadencia mensual (±5 días) o anual con ≥ 3 ocurrencias; produce `Recurring(merchant, amounts, dates, cadence)`.
- `ghost`: recurrente cuyo comercio está en la lista de "servicios de uso opcional" (streaming, gym, software, apps) **y** aparece en ≥ 3 meses. Confianza 0.6 base, +0.2 si hay 2+ servicios de la misma categoría, +0.1 si el monto no cambió en 6 meses.
- `price_increase`: recurrente cuyo monto subió ≥ 5 % y se mantuvo ≥ 2 periodos; `details` con precio anterior, nuevo, desde cuándo y diferencia anual.
- `duplicates`: mismo comercio y monto en ventana de 3 días, o dos cargos recurrentes del mismo comercio en el mismo mes.
- `fees`: `category == bank_fee` o patrones (comisión, anualidad, manejo de cuenta, intereses moratorios, cargo por disposición); clasifica evitable vs no.
- `savings`: mensual = monto por mes; anual = ×12 (o ×1 anual); para `price_increase` solo la diferencia; para duplicado el monto repetido (único, no anual).
- `report`: `build_report(transactions) -> Report(leaks ordenadas por annual_amount desc, totales, periodo analizado)`.
- `explain`: una frase por fuga con `llm.py` (entrada ya tachada), con fallback a plantilla si `dry`.
- Aceptación: sobre `data/synthetic/`, detecta exactamente las fugas plantadas (lista en su README) con 0 falsos positivos; tests por detector con casos positivos y negativos.

### 5.5 actions
- Plantillas es-MX formales: cancelación (asunto, saludo, identificación con **solo los últimos 4 dígitos ya tachados → se piden al usuario, no se infieren**, solicitud, fecha efectiva, confirmación por escrito) y reclamo por cargo duplicado (fechas, montos, referencia, solicitud de reverso en ≤ 10 días hábiles).
- `steps.py`: YAML con pasos de baja por comercio conocido (≥ 15 comercios) y un genérico.
- `sender.py`: `send(Email) -> SendResult`; proveedores `dry` (escribe en `outbox/*.eml`), `smtp`, `resend`; rechaza destinatarios fuera de `EMAIL_ALLOWLIST`.
- `executor.py`: `confirm(action_id, token)` → genera correo → `send` → actualiza `Action.status` y `result` → publica `AgentEvent`.
- Aceptación: en `dry`, un flujo completo deja un `.eml` válido con asunto y cuerpo en español; test de lista blanca rechaza dominio ajeno.

### 5.6 replace (motor de mini-apps)
- `evaluator`: reglas + LLM. Reemplazable si: categoría `software` y el servicio es de una de estas familias: cotizaciones, agenda/citas, inventario simple, CRM básico, facturación simple de 1 usuario, formularios. No reemplazable: contabilidad fiscal, nómina, bancos, hosting, correo. Devuelve `Feasibility(replaceable: bool, family, reason, confidence)`.
- `generator`: `propose_spec(family, context) -> MiniAppSpec` vía `llm.py` con `json_schema`; en `dry` devuelve el ejemplo de la familia.
- `validator`: nombres snake_case únicos, `ref_table` existente, fórmulas parseables y sin ciclos, vista `form` por tabla, ≤ 8 tablas, ≤ 30 campos por tabla.
- `engine`: `materialize(spec, db) -> None` crea tablas `app_{spec.id}_{table}` con SQLAlchemy; tipos mapeados; `computed` no se persiste, se calcula al leer.
- `crud`: funciones `list/get/create/update/delete(spec, table, ...)` con validación por campo.
- `formulas`: parser aritmético propio (+ − × ÷, paréntesis, referencias a campos, `round`, `sum(partidas.total)` para agregados de tabla hija).
- `nl_edit`: `instruction -> SpecDiff` vía `llm.py` con `json_schema`; `apply(spec, diff) -> spec'` con `version + 1`; `migrate` agrega columnas (nunca borra datos: "remove" marca `hidden`).
- `publish`: POST a `bond-host /apps` con spec + seed; devuelve URL pública.
- `examples/cotizador.py`: spec de referencia (D8) con seed de 3 clientes, 5 productos, 2 cotizaciones.
- Aceptación: `tests/test_replace_*.py`; el cotizador se materializa en SQLite en memoria, crea una cotización con 2 partidas y el total con IVA es exacto; `nl_edit` en `dry` aplica "agrega campo descuento" y la versión sube.

### 5.7 bond-host (nube)
- FastAPI en `host/app.py`; endpoints `POST /apps` (token de servicio), `GET /apps/{id}/spec`, `GET|POST|PUT|DELETE /apps/{id}/{table}[/{row_id}]`, `POST /apps/{id}/edit` (instrucción NL, reutiliza `replace.nl_edit` con la clave del host).
- Reutiliza `src/bond/replace/*` como librería (sin ingest ni privacy).
- Runtime React en `host/web/`: lee el spec y renderiza vistas genéricas (lista con búsqueda, formulario con validación, detalle imprimible). Móvil primero.
- Despliegue: `host/Dockerfile`, `host/render.yaml` (o `fly.toml`), variable `DATABASE_URL`.
- Aceptación: `tests/test_host_api.py` con SQLite en memoria; un `docker build` local arranca y responde `/health`.

### 5.8 agents
- `base.py`: `Agent` con `name`, `tools: dict[str, Tool]`, `run(input) -> output`, emite `AgentEvent` en cada paso. Bucle de tool-use con `llm.py` (máx. 8 pasos) y modo `dry` determinista.
- `tools.py`: herramientas tipadas que envuelven módulos: `detect_leaks`, `estimate_savings`, `draft_cancel_email`, `draft_claim_email`, `evaluate_replacement`, `propose_miniapp`, `publish_miniapp`, `lookup_cancel_steps`.
- `policy.py` (reglas duras, sin LLM): `decide(leak, feasibility) -> ActionKind`:
  - `duplicate_charge` → `claim_email`.
  - `price_increase` con diferencia anual < 300 MXN → `ignore`; si no → `cancel_email`.
  - `ghost_subscription` con `confidence < 0.6` → `ignore`; si categoría `software` y `feasibility.replaceable` → `replace_with_miniapp`; si no → `cancel_email`.
  - `avoidable_fee` → `claim_email` si es cargo puntual, `ignore` si recurrente estructural (y se reporta).
- Especialistas: `auditor` (detecta y explica), `negotiator` (decide con `policy` y redacta), `builder` (evalúa, propone, publica).
- `coordinator.py`: recibe `run_id`; publica plan; llama a `auditor`; por cada fuga llama a `negotiator` y, si aplica, a `builder`; publica `decision` por fuga con `rationale`; produce `Action` en estado `proposed`. Paraleliza negociador y constructor con `asyncio.gather`.
- `runs.py`: persiste eventos y permite reproducir un run.
- `ledger.py`: tokens y costo estimado por agente y run; se muestra en el panel.
- Aceptación: en `dry`, un run sobre el corpus sintético produce ≥ 1 decisión de cada tipo (`cancel_email`, `claim_email`, `replace_with_miniapp`) y la secuencia de eventos esperada; `tests/test_agents_policy.py` cubre cada regla.

### 5.9 API (bond-core)
| Método | Ruta | Respuesta |
|---|---|---|
| GET | `/health` | `{"status":"ok","mode":"dry|live","ollama":bool}` |
| POST | `/runs` (multipart `files[]`) | `{"run_id"}` 202; valida tamaño ≤ 10 MB y extensión csv/pdf |
| GET | `/runs/{id}` | estado, conteos de privacidad, periodo |
| GET | `/runs/{id}/events` | SSE de `AgentEvent` |
| GET | `/runs/{id}/privacy/sample` | 3 líneas antes/después (el "antes" solo con regex aplicado, nunca crudo) |
| GET | `/runs/{id}/report` | `Report` |
| GET | `/runs/{id}/actions` | `list[Action]` |
| POST | `/actions/{id}/confirm` | ejecuta; `Action` actualizado |
| POST | `/apps/propose` | `{leak_id}` → `MiniAppSpec` |
| POST | `/apps/{spec_id}/publish` | `{"url"}` |
| POST | `/apps/{spec_id}/edit` | `{instruction}` → spec nueva + `{"url"}` |

Errores siempre JSON `{"error": {"code","message"}}`. CORS para `http://localhost:5173`.

### 5.10 web (producto, React)
Pantallas: Subir → Tachado → Agentes en vivo → Reporte → Acciones → Mini-app → Resumen. Una sola página con pasos; estado en un store ligero (Zustand). Sin chat. Textos es-MX. Móvil primero (375 px) y escritorio. Paleta y tipografía definidas en `web/src/theme.ts`. Accesibilidad básica (contraste AA, foco visible).

### 5.11 Datos sintéticos
`scripts/gen_synthetic.py --months 6 --seed 42 --out data/synthetic/` genera 6 CSV mensuales (formato "banco genérico MX" de dos columnas cargo/abono) con: nómina, súper, gasolina, 8 suscripciones (3 de ellas fantasma: Disney+, Sports World, Canva), 1 aumento de precio (Spotify 115 → 129 en el mes 4), 1 cargo duplicado (Telcel, mes 5, mismo día), 2 comisiones (anualidad y manejo de cuenta), y PII plantada en descripciones (3 nombres, 1 CLABE, 1 tarjeta, 1 correo, 1 teléfono, 1 RFC). `data/synthetic/README.md` lista exactamente qué plantó y los totales esperados; es la verdad para los tests de fugas y privacidad.

### 5.12 No funcional
- `scripts/check_secrets.py` + hook `pre-commit`: rechaza commits con claves (`sk-ant-`, `re_`, contraseñas SMTP, `.env`).
- `scripts/check_all.sh`: `pytest -q`, `npm --prefix web run build`, `npm --prefix host/web run build`. Es el comando de "main siempre corre".
- `make demo`: genera datos, arranca core y web, abre el navegador.
- Logs sin PII: ningún `log` imprime descripciones de transacciones.
- Toda llamada a `llm.py` registra tokens; el panel muestra costo del run.

## 6. Video (2 min) y entrega
- 0:00–0:15 problema (fugas invisibles, SaaS de más). 0:15–0:35 subir y tachado local. 0:35–1:05 agentes en vivo decidiendo. 1:05–1:30 reporte y correo enviado (mostrar bandeja receptora). 1:30–1:50 cotizador publicado y editado por lenguaje natural en el celular. 1:50–2:00 resumen y arquitectura en una imagen.
- README: qué es, para quién, cómo correrlo en 5 comandos, arquitectura, cómo se usaron agentes, limitaciones, créditos. Descripción de entrega: problema, cómo se usa, cómo se usaron agentes de IA, y la nota de que Cauce fue herramienta de trabajo.

## 7. Reglas para los agentes de código (van también en AGENTS.md)
1. Lee `AGENTS.md` y este `SPEC.md` antes de tocar nada; los contratos de la sección 4 no se cambian.
2. Toca solo los archivos de tu `scope`. Si necesitas otro, deja nota en el handoff.
3. Nunca escribas datos reales ni claves. `.env` no se sube.
4. Todo módulo nuevo trae su test en `tests/` y pasa `pytest -q` en tu worktree antes de terminar.
5. Modo `dry` siempre debe funcionar sin red: pruebas y demo no dependen de claves.
6. Español de México en todo texto al usuario; inglés en código.
7. Deja `.cauce-handoff.md` con: funciones públicas expuestas (firma), decisiones tomadas, lo que falta.
