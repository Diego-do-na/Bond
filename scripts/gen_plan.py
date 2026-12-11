"""Genera plan.json para `cauce plan SPEC.md --from-json plan.json --apply`.

Formato por tarea (el que espera orchestration/scripts/plan.py):
key, title, description (a) BUILD (b) VERIFY (c) DOCS, scope, depends_on (keys),
test_paths, tier (light|standard|heavy), kind, agents.

Tiers (uso eficiente de modelos): light = haiku (config, docs, YAML, QA),
standard = sonnet (la mayoría), heavy = opus/fable (solo lo de verdad difícil).
"""
from __future__ import annotations

import json
import sys

TASKS: list[dict] = []
KEYS: set[str] = set()

PRE = "Lee AGENTS.md y SPEC.md (secciones 4 y la de tu módulo) antes de empezar. "


def T(key, title, build, verify, docs, scope, deps=(), tests=(), tier="standard", kind="backend", agents=()):
    assert key not in KEYS, key
    KEYS.add(key)
    for d in deps:
        assert d in KEYS, f"{key} depende de {d} que no existe aún (define primero)"
    desc = f"{PRE}(a) BUILD — {build} (b) VERIFY — {verify} (c) DOCS — {docs}"
    TASKS.append({
        "key": key, "title": title, "description": desc,
        "scope": list(scope), "depends_on": list(deps), "test_paths": list(tests),
        "tier": tier, "kind": kind, "agents": list(agents),
    })


# =====================================================================
# 0. INFRA
# =====================================================================
T("scaffold",
  "Scaffold backend: pyproject, paquete bond, conftest, smoke test y check_all.sh",
  "Crea pyproject.toml con [project] name=bond, requires-python>=3.11, dependencias (fastapi, uvicorn[standard], pydantic>=2, "
  "sqlalchemy>=2, python-dotenv, httpx, python-multipart, pyyaml, pdfplumber, anthropic, sse-starlette) y "
  "[tool.pytest.ini_options] con pythonpath=['src','.'] y testpaths=['tests']. Crea requirements.txt y requirements-dev.txt (pytest, pytest-asyncio, ruff). "
  "Crea TODOS los paquetes vacíos con __init__.py: src/bond/, src/bond/core, ingest, privacy, leaks, actions, replace, replace/examples, agents, api; "
  "y host/__init__.py, tests/__init__.py, conftest.py en la raíz (vacío salvo sys.path a src como respaldo). "
  "Crea .env.example con TODAS las variables de SPEC 5.1 comentadas en español, .gitignore (añade .env, bond.db, outbox/, node_modules, dist, .venv, __pycache__), "
  "Makefile con targets install/test/check/demo (demo solo imprime 'pendiente' por ahora), scripts/check_all.sh (pytest -q; luego, si existe web/package.json, npm --prefix web run build; si existe host/web/package.json, lo mismo) ejecutable. "
  "tests/test_smoke.py: importa bond y cada subpaquete. NO toques los tests ya existentes en tests/ (los escribió el equipo): deben seguir recolectándose aunque fallen por módulos aún no implementados.",
  "pip install -e . -r requirements-dev.txt y pytest tests/test_smoke.py -q pasa; pytest --collect-only -q recolecta todos los tests sin ImportError de ruta (errores de módulos faltantes dentro de bond.* son esperados); bash scripts/check_all.sh termina sin error de sintaxis.",
  "Actualiza AGENTS.md sección 'Cómo correr' con los 4 comandos exactos (instalar, test, check, demo). En el handoff lista los paquetes creados.",
  ["pyproject.toml", "requirements.txt", "requirements-dev.txt", "conftest.py", "Makefile", ".env.example", ".gitignore",
   "scripts/check_all.sh", "tests/test_smoke.py", "src/bond/__init__.py", "src/bond/core/__init__.py",
   "src/bond/ingest/__init__.py", "src/bond/privacy/__init__.py", "src/bond/leaks/__init__.py", "src/bond/actions/__init__.py",
   "src/bond/replace/__init__.py", "src/bond/replace/examples/__init__.py", "src/bond/agents/__init__.py", "src/bond/api/__init__.py",
   "host/__init__.py", "tests/__init__.py", "AGENTS.md"],
  tests=["tests/test_smoke.py"], tier="standard", kind="infra")

T("web_scaffold",
  "Scaffold frontend web/: Vite + React 18 + TypeScript + vitest + proxy a la API",
  "Crea web/ con Vite (react-ts): package.json (scripts dev/build/test/lint), tsconfig, vite.config.ts con proxy de /api → http://localhost:8000 y server.port 5173, "
  "index.html con lang='es' y meta viewport, src/main.tsx, src/App.tsx (solo un <h1>Bond</h1>), src/vite-env.d.ts, vitest configurado con jsdom y @testing-library/react, "
  "src/App.test.tsx que verifica que renderiza 'Bond'. Añade zustand como dependencia. Añade web/.gitignore (node_modules, dist). No instales UI kits pesados (ni MUI ni Chakra); se usará CSS modules + tokens propios.",
  "cd web && npm install && npm run build && npm test -- --run pasan. npm run dev levanta en 5173.",
  "web/README.md: comandos, estructura de carpetas prevista (src/screens, src/components, src/store, src/api, src/theme.ts) y la convención de CSS modules.",
  ["web/package.json", "web/package-lock.json", "web/tsconfig.json", "web/tsconfig.node.json", "web/vite.config.ts", "web/index.html",
   "web/src/main.tsx", "web/src/App.tsx", "web/src/App.test.tsx", "web/src/vite-env.d.ts", "web/.gitignore", "web/README.md", "web/vitest.setup.ts"],
  tier="light", kind="frontend")

T("secrets_check",
  "scripts/check_secrets.py + pre-commit + workflow de CI que corre tests",
  "Escribe scripts/check_secrets.py: recorre los archivos staged (git diff --cached --name-only) o los pasados por argumento; falla (exit 1) si encuentra patrones: 'sk-ant-', 're_[A-Za-z0-9]{20,}', 'AKIA[0-9A-Z]{16}', "
  "'password\\s*=\\s*[\"\\'][^\"\\']{6,}', un archivo llamado .env (no .env.example), CLABE de 18 dígitos o tarjeta de 16 dígitos con Luhn válido fuera de tests/ y data/synthetic/. "
  "Crea .pre-commit-config.yaml con ese script como hook local y ruff. Crea .github/workflows/ci.yml: en push y PR, Python 3.11, pip install -e . -r requirements-dev.txt, python scripts/check_secrets.py --all, pytest -q; job aparte de Node 20 que corre npm ci + build en web/ si existe.",
  "python scripts/check_secrets.py tests/fixtures_secrets/bad.txt sale 1 y con good.txt sale 0 (crea esos dos fixtures con una clave falsa 'sk-ant-FAKE...' y texto limpio). pre-commit run --all-files corre.",
  "docs/seguridad.md: qué revisa el hook, cómo instalarlo (pre-commit install) y qué hacer si bloquea un commit legítimo.",
  ["scripts/check_secrets.py", ".pre-commit-config.yaml", ".github/workflows/ci.yml", "docs/seguridad.md",
   "tests/fixtures_secrets/bad.txt", "tests/fixtures_secrets/good.txt", "tests/test_check_secrets.py"],
  deps=["scaffold"], tests=["tests/test_check_secrets.py"], tier="light", kind="infra")

# =====================================================================
# 1. CORE
# =====================================================================
T("models",
  "core/models.py: contratos Pydantic congelados (Transaction, Leak, Action, MiniAppSpec, AgentEvent)",
  "Implementa en src/bond/core/models.py EXACTAMENTE los modelos de SPEC sección 4: Transaction, LeakKind, Leak, ActionKind, Action, FieldType, Field, Table, ViewKind, View, MiniAppSpec, SpecDiff, AgentEvent, "
  "más Report(run_id, period_start, period_end, leaks: list[Leak], total_monthly: Decimal, total_annual: Decimal, transactions_count: int). "
  "Decimal con 2 decimales (validador que cuantiza), fechas date/datetime, Enums str. Añade helpers: Transaction.make_id(date, amount, description_norm, source) -> str (sha1[:16]) y "
  "Transaction.hash_raw(line: str) -> str (sha256). SpecDiff: add_fields: list[tuple[str, Field]] como lista de modelos AddField(table, field), remove_fields: list[RemoveField(table, field_name)], add_tables: list[Table], rename: list[Rename(table, old, new)], change_views: list[View]. "
  "Exporta en src/bond/core/schemas.py una función export_json_schemas(dir) que escribe un JSON Schema por modelo en docs/schemas/.",
  "pytest tests/test_core_models.py -q pasa (el archivo ya existe, no lo modifiques). python -c 'from bond.core.schemas import export_json_schemas; export_json_schemas(\"docs/schemas\")' genera los archivos.",
  "docs/contratos.md: tabla de cada modelo, campo, tipo y significado, en español. Es lo que leerán los demás módulos.",
  ["src/bond/core/models.py", "src/bond/core/schemas.py", "docs/contratos.md", "docs/schemas/", "tests/test_core_models.py"],
  deps=["scaffold"], tests=["tests/test_core_models.py"], tier="standard")

T("config",
  "core/config.py: carga de .env y modo dry/live",
  "Implementa Settings (pydantic-settings o dataclass + os.environ) con todas las variables de SPEC 5.1 y defaults: BOND_DB_URL='sqlite:///bond.db', EMAIL_PROVIDER='dry', OLLAMA_MODEL='qwen3.5:9b', BOND_LLM_MODEL='claude-sonnet-5-5', EMAIL_ALLOWLIST='' (vacío = nada permitido). "
  "Propiedad llm_mode -> 'live' si ANTHROPIC_API_KEY está presente, si no 'dry'. Función get_settings() cacheada con lru_cache y reset_settings() para tests. Nunca imprime valores de claves.",
  "pytest tests/test_core_config.py -q pasa (escríbelo: sin variables ⇒ dry y defaults; con ANTHROPIC_API_KEY=x ⇒ live; allowlist 'a.com, b.com' ⇒ ['a.com','b.com']).",
  "Docstring del módulo con la tabla variable/default/efecto (la tarea de README la copiará).",
  ["src/bond/core/config.py", "tests/test_core_config.py"],
  deps=["scaffold"], tests=["tests/test_core_config.py"], tier="light")

T("ledger",
  "core/ledger.py: registro de tokens y costo por llamada, agente y run",
  "Implementa Ledger (singleton por proceso, thread-safe) con record(run_id, agent, model, input_tokens, output_tokens, cached_tokens=0) y summary(run_id) -> {'by_agent': {...}, 'total_tokens', 'estimated_usd'}; "
  "tabla de precios por modelo en un dict editable (valores aproximados, marcados como estimación). Exporta to_json(run_id).",
  "pytest tests/test_core_ledger.py -q (escríbelo: dos registros se suman por agente; costo > 0; run desconocido ⇒ ceros).",
  "Docstring del módulo con el formato del summary; se mostrará en el panel de agentes.",
  ["src/bond/core/ledger.py", "tests/test_core_ledger.py"],
  deps=["scaffold"], tests=["tests/test_core_ledger.py"], tier="light")

T("llm",
  "core/llm.py: adaptador Claude con tool-use, json_schema, modo dry y guardia anti-PII",
  "Implementa LLMResult(text, json, tool_calls, usage) y complete(prompt, *, system=None, tools=None, json_schema=None, tier='standard', already_redacted=False, run_id=None, agent='system', max_tokens=2048). "
  "Guardia: si already_redacted es False y el prompt contiene 10+ dígitos seguidos, un '@' o patrón RFC/CURP ⇒ lanza PIIGuardError (nunca llama a la red). "
  "Modo live: SDK anthropic, modelo por tier (light/standard/heavy desde config: BOND_LLM_MODEL_LIGHT/STANDARD/HEAVY con defaults haiku/sonnet/opus de la familia 5.5), reintentos ×3 con backoff, timeout 60 s, registra uso en ledger. "
  "Modo dry: respuesta determinista: si hay json_schema devuelve un objeto que cumpla el schema con valores de ejemplo y 'stub': true; si hay tools devuelve cero tool_calls y texto '[dry]'; si no, el prompt truncado. "
  "Helper run_tool_loop(prompt, tools: dict[str, callable], max_steps=8) que ejecuta tool-use hasta respuesta final, emitiendo callbacks on_step(step_dict).",
  "pytest tests/test_core_llm.py -q pasa (ya existe: guardia PII, dry con schema, dry sin schema). No requiere red.",
  "Docstring del módulo con ejemplos de complete y run_tool_loop y una sección 'Guardia anti-PII' que explique already_redacted; repítelo en el handoff.",
  ["src/bond/core/llm.py", "tests/test_core_llm.py"],
  deps=["config", "ledger"], tests=["tests/test_core_llm.py"], tier="standard")

T("ollama",
  "core/ollama.py: cliente Ollama con think:false, temperature 0 y None ante cualquier fallo",
  "Implementa generate(prompt, *, model=None, timeout=20.0, seed=42) -> str | None con httpx POST {OLLAMA_URL}/api/generate, body {model, prompt, think: False, stream: False, options: {temperature: 0, seed}}; "
  "devuelve response['response'].strip(); ante timeout, conexión rechazada, HTTP≠200 o JSON inválido devuelve None y loguea warning sin incluir el prompt. "
  "is_available() -> bool con GET {OLLAMA_URL} timeout 2 s. Un lock global para serializar peticiones (D4: una a la vez).",
  "pytest tests/test_core_ollama.py -q (escríbelo con httpx.MockTransport: éxito devuelve texto; 500 ⇒ None; timeout ⇒ None; body enviado incluye think False y temperature 0).",
  "Docstring con la URL por defecto y la regla de una petición a la vez.",
  ["src/bond/core/ollama.py", "tests/test_core_ollama.py"],
  deps=["config"], tests=["tests/test_core_ollama.py"], tier="light")

T("events",
  "core/events.py: EventBus en memoria por run con suscripción async para SSE",
  "Implementa EventBus: publish(event: AgentEvent) almacena en lista por run_id y despierta suscriptores; subscribe(run_id, from_index=0) -> AsyncIterator[AgentEvent] que primero reproduce lo acumulado y luego espera nuevos (asyncio.Condition); "
  "history(run_id) -> list[AgentEvent]; close(run_id) envía un evento 'finished' centinela y termina los iteradores. Singleton get_bus(). Limita historial a 2000 eventos por run.",
  "pytest tests/test_core_events.py -q (escríbelo con pytest-asyncio: publicar 3, suscribir y recibir 3 + los que lleguen después; close termina el iterador).",
  "Docstring con el patrón de uso desde FastAPI (sse-starlette).",
  ["src/bond/core/events.py", "tests/test_core_events.py"],
  deps=["models"], tests=["tests/test_core_events.py"], tier="standard")

T("storage",
  "core/storage.py: SQLAlchemy con tablas runs, transactions, leaks, actions, app_specs, events",
  "Define Base, engine desde BOND_DB_URL, SessionLocal, y modelos ORM: Run(id, created_at, status, period_start, period_end, privacy_counts JSON), TransactionRow(id, run_id, json), LeakRow(id, run_id, json), ActionRow(id, run_id, leak_id, status, json), "
  "AppSpecRow(id, run_id, version, json, url), EventRow(id autoinc, run_id, ts, json). Funciones: init_db(), save_run, save_transactions(run_id, list[Transaction]), load_transactions, save_leaks, load_leaks, save_action, update_action, load_actions, save_spec, load_spec, append_event, load_events. "
  "Guardan y leen los modelos Pydantic vía model_dump_json/model_validate_json. Sin PII en columnas indexadas.",
  "pytest tests/test_core_storage.py -q (escríbelo con sqlite:///:memory: : round-trip de cada modelo; update_action cambia status).",
  "Docstring con el mapa tabla→modelo Pydantic.",
  ["src/bond/core/storage.py", "tests/test_core_storage.py"],
  deps=["models", "config"], tests=["tests/test_core_storage.py"], tier="standard")

# =====================================================================
# 2. DATOS SINTÉTICOS
# =====================================================================
T("synthetic_gen",
  "scripts/gen_synthetic.py: 6 CSV mensuales con fugas y PII plantadas (determinista)",
  "Implementa el generador de SPEC 5.11 con argparse (--months 6 --seed 42 --out data/synthetic/ --start 2026-06). Formato de cada CSV: encabezado de 4 filas tipo banco (nombre titular ficticio, dirección ficticia, número de cliente ficticio, línea vacía) y luego columnas Fecha,Concepto,Cargo,Abono,Saldo con fechas dd/mm/yyyy y montos '1,234.56'. "
  "Planta exactamente: nómina quincenal, 10-14 gastos variables por mes, suscripciones mensuales Netflix 219, Spotify 115 (129 desde mes 4), Disney+ 159, HBO Max 149, Canva 149, Microsoft 365 129, Sports World 1099, Telcel 499 (duplicado el mismo día en mes 5), anualidad tarjeta 950 (mes 2), comisión manejo de cuenta 120 (mensual); "
  "PII en conceptos: 'SPEI A MARIA GOMEZ RUIZ CLABE 012180001234567897', 'PAGO TDC 4152313412345678', 'TRANSF DE JUAN PEREZ LOPEZ', 'REF maria.gomez@example.com', 'TEL 3312345678', 'RFC GORM900101AB3', 'DEPOSITO ANA LUISA TORRES'. "
  "Además escribe data/synthetic/expected.json con: transacciones por archivo, fugas esperadas (kind, merchant, monthly, annual) y conteo de PII por tipo. Usa random.Random(seed).",
  "python scripts/gen_synthetic.py genera 6 archivos + expected.json; correrlo dos veces produce archivos idénticos (diff vacío); pytest tests/test_synthetic_gen.py -q pasa (escríbelo: determinismo, 6 archivos, expected.json con las claves descritas).",
  "data/synthetic/README.md: qué contiene cada archivo, la lista exacta de fugas plantadas con montos y la PII plantada por tipo (sin valores sensibles reales; son ficticios).",
  ["scripts/gen_synthetic.py", "data/synthetic/", "tests/test_synthetic_gen.py"],
  deps=["scaffold"], tests=["tests/test_synthetic_gen.py"], tier="standard", kind="data")

T("bank_formats",
  "docs/bancos.md + data/samples/: 4 formatos CSV de bancos MX (ficticios) para probar el parser",
  "Documenta en docs/bancos.md los formatos de exportación CSV de BBVA, Banorte, Santander y Nu tal como los conoces (columnas, separador, codificación, formato de fecha y monto, si usan una columna con signo o dos columnas). "
  "Crea data/samples/{bbva,banorte,santander,nu}.csv con 10 filas ficticias cada uno siguiendo ese formato (sin PII real; nombres inventados), más data/samples/README.md con el número de transacciones y la suma de cargos esperada por archivo.",
  "Cada CSV abre con csv.reader sin error; los totales del README cuadran con una suma manual (incluye el comando python de una línea que lo comprueba).",
  "El propio docs/bancos.md; incluye una tabla de sinónimos de columnas que usará el parser.",
  ["docs/bancos.md", "data/samples/"],
  deps=["scaffold"], tier="light", kind="docs")

T("synthetic_pdf",
  "scripts/gen_synthetic_pdf.py: estado de cuenta PDF sintético (COULD)",
  "Con reportlab genera data/synthetic/pdf/estado_2026-06.pdf a partir del CSV del mismo mes: encabezado con titular ficticio y dirección, tabla de movimientos (Fecha, Concepto, Cargo, Abono, Saldo), pie con totales. Determinista.",
  "El PDF se genera y pdfplumber extrae una tabla con el mismo número de filas que el CSV de junio.",
  "Añade sección 'PDF' a data/synthetic/README.md.",
  ["scripts/gen_synthetic_pdf.py", "data/synthetic/pdf/", "data/synthetic/README.md"],
  deps=["synthetic_gen"], tier="light", kind="data")

# =====================================================================
# 3. INGEST
# =====================================================================
T("normalize",
  "ingest/normalize.py: montos y fechas en formatos MX",
  "Implementa parse_amount(s: str) -> Decimal | None aceptando '$1,234.56', '1234.56', '1.234,56', '(120.00)' (negativo), '-120', '120.00 MXN', espacios y signos unicode de menos; "
  "parse_date(s: str) -> date | None aceptando dd/mm/yyyy, dd/mm/yy, yyyy-mm-dd, dd-MMM-yy y dd-MMM-yyyy con meses en español (ene, feb, mar, abr, may, jun, jul, ago, sep, oct, nov, dic) e inglés; "
  "normalize_description(s) -> str (mayúsculas, espacios colapsados, sin acentos, sin caracteres de control). Nunca lanza: devuelve None si no entiende.",
  "pytest tests/test_ingest_normalize.py -q pasa (ya existe).",
  "Docstring con la tabla de formatos soportados.",
  ["src/bond/ingest/normalize.py", "tests/test_ingest_normalize.py"],
  deps=["scaffold"], tests=["tests/test_ingest_normalize.py"], tier="standard")

T("merchants",
  "ingest/merchants.py: catálogo de ≥40 comercios MX → nombre canónico y categoría",
  "Implementa MERCHANTS: lista de (regex compilado case-insensitive, canonical, category) con al menos los 40 de SPEC 5.2 y las comisiones bancarias ('COMISION', 'ANUALIDAD', 'MANEJO DE CUENTA', 'INTERESES MORATORIOS' ⇒ merchant 'Comisión bancaria', category 'bank_fee'). "
  "Categorías permitidas: streaming, telecom, gym, software, transport, delivery, utilities, marketplace, bank_fee, payroll, groceries, fuel, other. "
  "Función classify(description_norm: str) -> tuple[str | None, str]: (canonical, category) con 'other' por defecto. Marca cuáles son 'servicios de uso opcional' con OPTIONAL_CATEGORIES = {streaming, gym, software, delivery} y función is_optional(category).",
  "pytest tests/test_ingest_merchants.py -q pasa (ya existe).",
  "docs/comercios.md: tabla canónico/categoría/patrón de ejemplo, para que el equipo agregue más sin leer código.",
  ["src/bond/ingest/merchants.py", "docs/comercios.md", "tests/test_ingest_merchants.py"],
  deps=["scaffold"], tests=["tests/test_ingest_merchants.py"], tier="standard")

T("csv_parser",
  "ingest/csv_parser.py: CSV bancario → list[Transaction] con detección de encabezado y columnas",
  "Implementa parse_csv(path_or_bytes, source: str) -> list[Transaction]: detecta codificación (utf-8-sig, utf-8, latin-1), delimitador con csv.Sniffer con fallback a ',',';','\\t'; "
  "encuentra la fila de encabezado como la primera que contiene un sinónimo de fecha Y uno de descripción (sinónimos de SPEC 5.2, sin acentos y case-insensitive); descarta todo lo anterior (encabezado del banco). "
  "Soporta esquema de dos columnas (cargo/abono ⇒ amount = cargo - abono) y de una columna con signo (positivo = abono en algunos bancos: si existe columna 'cargo' o 'retiro' úsala; si solo hay 'monto', trata negativos como cargos y positivos como abonos y luego invierte para cumplir 'positivo = cargo'). "
  "Filas sin fecha válida o sin monto se descartan y se cuentan en ParseStats(rows_total, rows_ok, rows_skipped, header_row_index, delimiter, encoding). Devuelve (transactions, stats). "
  "Rellena description con normalize_description, merchant/category con merchants.classify, id con Transaction.make_id, raw_hash con hash_raw de la línea original. Nunca conserva la línea cruda.",
  "pytest tests/test_ingest_csv.py -q pasa (ya existe) y parse_csv sobre los 6 archivos de data/synthetic/ produce el total de expected.json.",
  "Docstring: algoritmo de detección en 6 pasos; añade a docs/bancos.md qué formatos de data/samples/ pasan.",
  ["src/bond/ingest/csv_parser.py", "tests/test_ingest_csv.py", "docs/bancos.md"],
  deps=["models", "normalize", "merchants", "synthetic_gen", "bank_formats"], tests=["tests/test_ingest_csv.py"], tier="standard")

T("dedupe",
  "ingest/dedupe.py: elimina transacciones repetidas entre archivos traslapados",
  "Implementa dedupe(transactions) -> tuple[list[Transaction], int]: elimina duplicados por id exacto; además, si dos transacciones tienen misma fecha, monto y descripción pero distinto source, conserva una. "
  "NO debe eliminar cargos duplicados legítimos dentro del MISMO archivo (eso es una fuga que detecta leaks/duplicates): dos filas iguales en el mismo source se conservan si su línea cruda (raw_hash) difiere o su posición difiere; usa un contador de ocurrencias por source.",
  "pytest tests/test_ingest_dedupe.py -q (escríbelo: traslape entre dos archivos se reduce; duplicado real en un archivo se conserva).",
  "Docstring con la regla exacta, porque leaks/duplicates depende de ella.",
  ["src/bond/ingest/dedupe.py", "tests/test_ingest_dedupe.py"],
  deps=["models"], tests=["tests/test_ingest_dedupe.py"], tier="light")

T("pdf_parser",
  "ingest/pdf_parser.py: estado de cuenta PDF → list[Transaction] con pdfplumber (COULD)",
  "Implementa parse_pdf(path, source) -> tuple[list[Transaction], ParseStats]: extrae tablas con pdfplumber página por página, localiza la tabla cuyo encabezado tenga fecha y concepto, reutiliza la lógica de columnas de csv_parser (importa sus helpers públicos, no los copies), descarta encabezado. Si no hay tabla reconocible lanza UnsupportedPDF con mensaje en español.",
  "pytest tests/test_ingest_pdf.py -q (escríbelo: el PDF sintético produce el mismo número de transacciones que su CSV; un PDF sin tablas lanza UnsupportedPDF).",
  "Docstring con limitaciones conocidas (PDF escaneado no soportado).",
  ["src/bond/ingest/pdf_parser.py", "tests/test_ingest_pdf.py"],
  deps=["csv_parser", "synthetic_pdf"], tests=["tests/test_ingest_pdf.py"], tier="standard")

T("ingest_pipeline",
  "ingest/pipeline.py: load_files(paths) → transacciones + estadísticas, CSV y PDF",
  "Implementa load_files(paths: list[Path]) -> IngestResult(transactions: list[Transaction], stats_by_file: dict[str, ParseStats], dropped_duplicates: int, period_start, period_end): elige parser por extensión (.csv → csv_parser, .pdf → pdf_parser si está disponible, si no error claro), concatena, aplica dedupe, ordena por fecha, calcula periodo. Errores por archivo se acumulan en IngestResult.errors[(file, mensaje_es)] sin abortar los demás.",
  "pytest tests/test_ingest_pipeline.py -q (escríbelo: los 6 CSV sintéticos ⇒ total esperado de expected.json; un archivo inexistente queda en errors y los demás cargan).",
  "Docstring con la firma de IngestResult; es la entrada de privacy.pipeline.",
  ["src/bond/ingest/pipeline.py", "tests/test_ingest_pipeline.py"],
  deps=["csv_parser", "dedupe"], tests=["tests/test_ingest_pipeline.py"], tier="light")

# =====================================================================
# 4. PRIVACY
# =====================================================================
T("regex_redact",
  "privacy/regex_redact.py: tachado determinista de tarjeta, CLABE, cuenta, teléfono, correo, RFC, CURP, IBAN",
  "Implementa redact(text: str) -> tuple[str, dict[str, int]] que aplica, en este orden, patrones para: IBAN, CLABE (18 dígitos), tarjeta (13-19 dígitos permitiendo espacios o guiones cada 4, con validación Luhn; si no pasa Luhn pero son 16 dígitos seguidos también se tacha), cuenta (10-11 dígitos precedidos de 'CTA', 'CUENTA', 'NO.' o solos), "
  "teléfono MX (10 dígitos, opcional +52 o 52, separadores), correo, RFC (persona moral 12 y física 13, con homoclave), CURP (18). Sustitutos [IBAN] [CLABE] [TARJETA] [CUENTA] [TEL] [EMAIL] [RFC] [CURP]. "
  "No toca montos ('1,234.56'), fechas, ni referencias de 1-9 dígitos, ni folios con letras+dígitos cortos. Devuelve conteos por tipo. Expón PATTERNS como dict público para el verificador.",
  "pytest tests/test_privacy_regex.py -q pasa (ya existe; incluye casos que NO deben tacharse).",
  "docs/privacidad.md sección 'Regex': tabla patrón/sustituto/ejemplo ficticio y los falsos positivos conocidos.",
  ["src/bond/privacy/regex_redact.py", "docs/privacidad.md", "tests/test_privacy_regex.py"],
  deps=["scaffold"], tests=["tests/test_privacy_regex.py"], tier="standard")

T("header_strip",
  "privacy/header_strip.py: descarta encabezado del estado de cuenta (titular, dirección, cliente)",
  "Implementa strip_header_lines(lines: list[str]) -> tuple[list[str], int]: devuelve solo las líneas a partir de la primera que parezca movimiento (empieza con fecha válida según ingest.normalize.parse_date) y el número de líneas descartadas; "
  "y strip_transactions(transactions) -> list[Transaction] que elimina transacciones cuya description contenga etiquetas típicas de encabezado ('TITULAR', 'DOMICILIO', 'NO. DE CLIENTE', 'RFC DEL CLIENTE', 'PERIODO', 'SALDO ANTERIOR', 'SALDO FINAL').",
  "pytest tests/test_privacy_header.py -q (escríbelo: un bloque de 4 líneas de encabezado + 3 movimientos ⇒ 3 líneas y 4 descartadas; las etiquetas se filtran).",
  "Docstring con la lista de etiquetas.",
  ["src/bond/privacy/header_strip.py", "tests/test_privacy_header.py"],
  deps=["normalize", "models"], tests=["tests/test_privacy_header.py"], tier="light")

T("llm_redact",
  "privacy/llm_redact.py: tachado de nombres con Ollama local, por lotes, con conservación ante fallo",
  "Implementa needs_llm(description) -> bool (2+ palabras capitalizadas o en mayúsculas consecutivas de ≥3 letras que no coincidan con merchants.classify y que no sean palabras de una STOPLIST de términos bancarios: SPEI, TRANSF, PAGO, CARGO, ABONO, REF, COMPRA, DEPOSITO, RETIRO, CAJERO, TDC, TDD); "
  "redact_batch(descriptions: list[str]) -> list[str]: agrupa en lotes de ≤12, prompt fijo en español con instrucciones estrictas ('Reemplaza nombres de personas por [NOMBRE] y direcciones personales por [DIRECCION]. NO toques comercios, montos, fechas ni códigos. Devuelve JSON array de strings del mismo largo'), llama ollama.generate; "
  "valida la respuesta: mismo número de elementos, cada salida conserva todos los dígitos y símbolos $ de la entrada; si falla la validación o generate devuelve None, conserva la entrada original. Devuelve también conteo de [NOMBRE]/[DIRECCION] aplicados.",
  "pytest tests/test_privacy_llm.py -q (escríbelo con monkeypatch de ollama.generate: respuesta válida tacha; respuesta con largo distinto conserva; None conserva; needs_llm True para 'TRANSF DE JUAN PEREZ LOPEZ' y False para 'NETFLIX.COM').",
  "Docstring del módulo con el prompt exacto, las reglas de validación y por qué no es la única barrera.",
  ["src/bond/privacy/llm_redact.py", "tests/test_privacy_llm.py"],
  deps=["ollama", "merchants"], tests=["tests/test_privacy_llm.py"], tier="standard")

T("privacy_verify",
  "privacy/verify.py: verificación final; nada con 10+ dígitos, @, RFC o CURP sobrevive",
  "Implementa verify(text) -> tuple[bool, list[str]] que reporta violaciones usando regex_redact.PATTERNS más un patrón de 10+ dígitos seguidos y '@'; y enforce(text) -> str que, si hay violación, devuelve '[DESCRIPCION_TACHADA]'. "
  "Función assert_clean(transactions) -> list[Transaction] que aplica enforce a cada description y cuenta cuántas fueron reemplazadas por completo.",
  "pytest tests/test_privacy_verify.py -q pasa (ya existe).",
  "Docstring del módulo con la garantía exacta que ofrece verify.",
  ["src/bond/privacy/verify.py", "tests/test_privacy_verify.py"],
  deps=["regex_redact", "models"], tests=["tests/test_privacy_verify.py"], tier="light")

T("privacy_pipeline",
  "privacy/pipeline.py + audit.py: cadena header_strip → regex → llm → verify con auditoría de conteos",
  "Implementa redact_transactions(transactions, *, use_llm=True) -> PrivacyResult(transactions: list[Transaction], counts: dict[str, int], sample: list[tuple[str, str]], llm_used: bool): aplica header_strip.strip_transactions, regex_redact.redact a cada description, luego llm_redact.redact_batch solo a las que needs_llm, luego verify.assert_clean; "
  "counts agrega por tipo ([TARJETA], [CLABE], ..., [NOMBRE], [DESCRIPCION_TACHADA]); sample son hasta 3 pares (después_de_regex, final) para la UI: el 'antes' NUNCA es la línea cruda. "
  "audit.py: AuditLog que guarda counts por run_id y expone to_dict(); jamás guarda valores tachados. Marca en cada Transaction devuelta un atributo privado _redacted=True (usa model_config extra o un set de ids) para que llm.py pueda recibir already_redacted=True desde quien llama.",
  "pytest tests/test_privacy_pipeline.py -q (escríbelo: sobre data/synthetic cargado con ingest.pipeline, counts coincide con expected.json en tipos de regex; con use_llm=False y Ollama no disponible no hay excepción; ninguna description final viola verify).",
  "docs/privacidad.md sección 'Cadena completa' con diagrama ASCII y la garantía exacta que ofrece Bond.",
  ["src/bond/privacy/pipeline.py", "src/bond/privacy/audit.py", "tests/test_privacy_pipeline.py", "docs/privacidad.md"],
  deps=["header_strip", "regex_redact", "llm_redact", "privacy_verify", "ingest_pipeline"], tests=["tests/test_privacy_pipeline.py"], tier="standard")

T("privacy_bench",
  "scripts/privacy_bench.py: recall de tachado sobre el corpus sintético",
  "Script que carga data/synthetic/, corre privacy.pipeline con y sin LLM, compara counts contra expected.json y escanea el resultado buscando los valores de PII plantados (los lee de expected.json); imprime tabla tipo/plantados/tachados/recall y sale 1 si recall de regex < 100 %.",
  "python scripts/privacy_bench.py sale 0 con recall 100 % en tipos de formato fijo e imprime el recall de nombres con LLM si Ollama está disponible.",
  "Docstring del script con la última tabla pegada como ejemplo.",
  ["scripts/privacy_bench.py"],
  deps=["privacy_pipeline"], tier="light", kind="tests")

# =====================================================================
# 5. LEAKS
# =====================================================================
T("recurrence",
  "leaks/recurrence.py: detección de cargos recurrentes mensuales y anuales por comercio",
  "Implementa Recurring(merchant, category, transactions: list[Transaction], cadence: Literal['monthly','annual'], amounts: list[Decimal], months: list[str]) y find_recurring(transactions) -> list[Recurring]: agrupa cargos (amount > 0) por merchant (ignora None), ordena por fecha, "
  "considera mensual si hay ≥3 ocurrencias con separación 25-35 días entre consecutivas (tolera un hueco de un mes) y anual si hay ≥2 con 350-380 días. Agrupa por mes calendario; si en un mes hay 2 cargos del mismo comercio, conserva ambos en transactions (duplicates los usará) pero cuenta el mes una vez.",
  "pytest tests/test_leaks_recurrence.py -q pasa (ya existe).",
  "Docstring con los umbrales; son la base de ghost, price_increase y duplicates.",
  ["src/bond/leaks/recurrence.py", "tests/test_leaks_recurrence.py"],
  deps=["models", "merchants"], tests=["tests/test_leaks_recurrence.py"], tier="standard")

T("ghost",
  "leaks/ghost.py: suscripciones fantasma con confianza calculada",
  "Implementa detect_ghost(recurring: list[Recurring]) -> list[Leak]: candidato si cadence monthly, merchants.is_optional(category) y ≥3 meses; confianza 0.6 base, +0.2 si hay otro recurrente en la misma categoría (p.ej. dos streamings), +0.1 si el monto no cambió en todos los meses observados, tope 0.95. "
  "monthly_amount = último monto; annual = ×12; evidence = ids; summary es-MX: 'Pagas {monto} al mes por {merchant} desde hace {n} meses'. details: {'months': n, 'same_category': [...], 'category': category}. kind=ghost_subscription.",
  "pytest tests/test_leaks_ghost.py -q pasa (ya existe).",
  "Docstring con la fórmula de confianza.",
  ["src/bond/leaks/ghost.py", "tests/test_leaks_ghost.py"],
  deps=["recurrence"], tests=["tests/test_leaks_ghost.py"], tier="standard")

T("price_increase",
  "leaks/price_increase.py: aumentos de precio sostenidos en recurrentes",
  "Implementa detect_price_increase(recurring) -> list[Leak]: para cada Recurring monthly con ≥4 ocurrencias, compara la mediana de los primeros k montos contra los últimos; fuga si el nuevo precio ≥ 5 % mayor y se mantuvo ≥2 periodos; "
  "details {'old_price','new_price','since' (fecha del primer cargo nuevo),'pct','category'}; monthly_amount = diferencia; annual = diferencia ×12; confianza 0.7 (+0.2 si ≥3 periodos nuevos). summary: '{merchant} subió de {old} a {new} desde {mes}'.",
  "pytest tests/test_leaks_price.py -q pasa (ya existe).",
  "Docstring con el método.",
  ["src/bond/leaks/price_increase.py", "tests/test_leaks_price.py"],
  deps=["recurrence"], tests=["tests/test_leaks_price.py"], tier="standard")

T("duplicates",
  "leaks/duplicates.py: cargos duplicados por ventana de 3 días o doble cargo mensual",
  "Implementa detect_duplicates(transactions, recurring) -> list[Leak]: (1) mismo merchant (o misma description si merchant None) y mismo monto con ≤3 días de diferencia y distinto id; (2) comercio recurrente con 2 cargos en el mismo mes calendario. "
  "monthly_amount = annual_amount = monto repetido (no se anualiza); confianza 0.9 para (1), 0.75 para (2); evidence ambos ids; details {'dates': [...], 'rule': 1|2, 'category'}. summary: 'Cobro doble de {merchant} el {fecha}'. No duplicar la misma pareja en ambas reglas.",
  "pytest tests/test_leaks_duplicates.py -q pasa (ya existe).",
  "Docstring con ambas reglas y la relación con ingest.dedupe.",
  ["src/bond/leaks/duplicates.py", "tests/test_leaks_duplicates.py"],
  deps=["recurrence"], tests=["tests/test_leaks_duplicates.py"], tier="standard")

T("fees",
  "leaks/fees.py: comisiones evitables vs estructurales",
  "Implementa detect_fees(transactions) -> list[Leak]: category bank_fee o patrón (COMISION, ANUALIDAD, MANEJO DE CUENTA, INTERESES MORATORIOS, CARGO POR DISPOSICION, SOBREGIRO); evitable=True para anualidad, manejo de cuenta, moratorios, sobregiro; "
  "agrupa por tipo; monthly = promedio mensual observado; annual = suma observada escalada a 12 meses; confianza 0.8; details {'fee_type', 'avoidable', 'occurrences', 'category': 'bank_fee'}; summary con sugerencia ('Tu banco cobra {x} de manejo de cuenta; muchas cuentas lo eliminan con saldo mínimo o nómina').",
  "pytest tests/test_leaks_fees.py -q (escríbelo: anualidad y manejo de cuenta se detectan; un cargo 'COMPRA OXXO' no).",
  "Docstring con la tabla fee_type/evitable.",
  ["src/bond/leaks/fees.py", "tests/test_leaks_fees.py"],
  deps=["models", "merchants"], tests=["tests/test_leaks_fees.py"], tier="light")

T("savings",
  "leaks/savings.py: cálculo de ahorro mensual/anual y totales sin doble conteo",
  "Implementa compute_totals(leaks) -> Totals(monthly, annual, by_kind: dict): suma monthly_amount y annual_amount; evita doble conteo cuando una misma suscripción aparece como ghost y price_increase (conserva ghost completa y descarta la diferencia del aumento, marcando en details['superseded_by']); los duplicados suman su monto una sola vez al anual. Función rank(leaks) -> list[Leak] por annual desc, luego confianza.",
  "pytest tests/test_leaks_savings.py -q pasa (ya existe).",
  "Docstring con la regla de doble conteo (la UI la explica al usuario).",
  ["src/bond/leaks/savings.py", "tests/test_leaks_savings.py"],
  deps=["models"], tests=["tests/test_leaks_savings.py"], tier="standard")

T("leaks_report",
  "leaks/report.py: build_report(transactions) → Report con todas las fugas rankeadas",
  "Implementa build_report(run_id, transactions) -> Report: find_recurring → ghost, price_increase, duplicates, fees → savings.rank y compute_totals → Report con period desde las transacciones. Asigna Leak.id = sha1(kind|merchant|since)[:12] estable entre corridas. Expone también detect_all(transactions) -> list[Leak] para los agentes.",
  "pytest tests/test_leaks_report.py -q (escríbelo: sobre data/synthetic cargado y tachado, las fugas detectadas coinciden exactamente en kind+merchant con expected.json y no hay extras).",
  "docs/fugas.md: cada detector, su umbral y cómo ajustarlo; la lista de fugas esperadas del corpus.",
  ["src/bond/leaks/report.py", "docs/fugas.md", "tests/test_leaks_report.py"],
  deps=["ghost", "price_increase", "duplicates", "fees", "savings", "privacy_pipeline"], tests=["tests/test_leaks_report.py"], tier="standard")

T("explain",
  "leaks/explain.py: una frase clara por fuga con LLM (entrada tachada) y plantilla de respaldo",
  "Implementa explain(leak, *, run_id) -> str: en live llama llm.complete(tier='light', already_redacted=True) con prompt en español que pide UNA frase de ≤25 palabras, sin cifras inventadas (solo las que van en el prompt), tono directo; en dry o error devuelve la plantilla por kind (reutiliza leak.summary). Nunca manda transacciones completas, solo merchant, montos y fechas.",
  "pytest tests/test_leaks_explain.py -q (escríbelo: en dry devuelve summary; prompt construido no contiene descripciones de transacciones).",
  "Docstring con el prompt exacto.",
  ["src/bond/leaks/explain.py", "tests/test_leaks_explain.py"],
  deps=["llm", "models"], tests=["tests/test_leaks_explain.py"], tier="light")

# =====================================================================
# 6. ACTIONS
# =====================================================================
T("email_templates",
  "actions/templates.py: plantillas es-MX de cancelación y reclamo (Jinja2 o str.format)",
  "Implementa render_cancel(merchant, user_name, last4: str | None, effective_date, reference: str | None) -> Email(to=None, subject, body_text, body_html) y render_claim(merchant, charges: list[(date, amount)], account_last4, reference) -> Email; "
  "tono formal, saludo, identificación (si last4 es None, deja el marcador '[ÚLTIMOS 4 DÍGITOS]' para que el usuario lo complete y márcalo en Email.missing_fields), solicitud clara, plazo (reclamo: reverso en ≤10 días hábiles conforme a disposiciones CONDUSEF), petición de confirmación por escrito, despedida y nombre. Sin datos sensibles más allá de last4.",
  "pytest tests/test_actions_templates.py -q pasa (ya existe).",
  "docs/acciones.md: las dos plantillas renderizadas con datos ficticios.",
  ["src/bond/actions/templates.py", "docs/acciones.md", "tests/test_actions_templates.py"],
  deps=["scaffold"], tests=["tests/test_actions_templates.py"], tier="standard")

T("cancel_steps",
  "actions/steps.py + data/cancel_steps.yaml: pasos de baja por comercio (≥15) y genérico",
  "Crea data/cancel_steps.yaml con, por comercio canónico (Netflix, Spotify, Disney+, HBO Max, Amazon Prime, YouTube Premium, Apple, Google, Microsoft 365, Adobe, Canva, Dropbox, Smart Fit, Sports World, Uber One, Rappi Pro, Telcel, Totalplay, Izzi): "
  "email_contact (si público), url_cancel, steps (3-6 pasos en español), notes (p.ej. 'requiere 30 días de aviso'). Implementa steps.py: lookup(merchant) -> CancelSteps con fallback genérico ('Entra a tu cuenta → Suscripción → Cancelar; si no hay opción, envía el correo generado'). No inventes correos de empresas: si no estás seguro, deja email_contact vacío.",
  "pytest tests/test_actions_steps.py -q (escríbelo: lookup('Netflix') tiene ≥3 pasos; lookup('Desconocido') devuelve el genérico; el YAML carga y todos los pasos son str).",
  "Docstring de steps.py con la lista de comercios cubiertos.",
  ["src/bond/actions/steps.py", "data/cancel_steps.yaml", "tests/test_actions_steps.py"],
  deps=["scaffold"], tests=["tests/test_actions_steps.py"], tier="light", kind="data")

T("cancel_email",
  "actions/cancel_email.py y claim_email.py: construir Action.payload desde una Leak",
  "Implementa build_cancel(leak, user: UserProfile(name, email, last4=None)) -> dict payload {'to', 'subject', 'body_text', 'body_html', 'steps': [...], 'missing_fields': [...]} usando templates.render_cancel y steps.lookup; 'to' = email_contact del YAML si existe, si no el correo del propio usuario (para que se lo reenvíe) y marca payload['to_is_user']=True. "
  "build_claim(leak, user) análogo con render_claim usando leak.details['dates'] y evidence; 'to' = correo del usuario con to_is_user=True (el reclamo se presenta al banco; el usuario lo reenvía o lo pega en el portal). Ambos en src/bond/actions/cancel_email.py y claim_email.py.",
  "pytest tests/test_actions_build.py -q (escríbelo: build_cancel de una ghost Netflix tiene subject con 'Netflix' y steps; build_claim de un duplicado incluye ambas fechas).",
  "Docstring con el formato exacto de payload (lo consume el frontend y el executor).",
  ["src/bond/actions/cancel_email.py", "src/bond/actions/claim_email.py", "tests/test_actions_build.py"],
  deps=["email_templates", "cancel_steps", "models"], tests=["tests/test_actions_build.py"], tier="standard")

T("sender",
  "actions/sender.py: envío por dry (archivo .eml), SMTP o Resend, con lista blanca de dominios",
  "Implementa Email(to, subject, body_text, body_html=None, reply_to=None) y send(email) -> SendResult(ok, provider, message_id, error): valida que el dominio de 'to' esté en EMAIL_ALLOWLIST (si la lista está vacía, rechaza todo salvo provider dry); "
  "provider dry: escribe outbox/{timestamp}_{slug}.eml en formato RFC 822 (email.message) y devuelve message_id del archivo; smtp: smtplib con STARTTLS, SMTP_HOST/PORT/USER/PASSWORD, from SMTP_FROM; resend: httpx POST https://api.resend.com/emails con RESEND_API_KEY. Timeouts 15 s. Nunca loguea el cuerpo.",
  "pytest tests/test_actions_sender.py -q pasa (ya existe: dry escribe .eml válido; dominio fuera de lista ⇒ ok False; smtp con monkeypatch).",
  "Docstring del módulo: cómo configurar contraseña de aplicación de Gmail y Resend, y cómo funciona la lista blanca.",
  ["src/bond/actions/sender.py", "tests/test_actions_sender.py"],
  deps=["config"], tests=["tests/test_actions_sender.py"], tier="standard")

T("executor",
  "actions/executor.py: confirmar → enviar → actualizar Action → publicar evento",
  "Implementa confirm_and_execute(action_id, token, *, bus, store) -> Action: carga la Action (storage), verifica token (HMAC de action_id con BOND_SECRET o 'dev' en dry), rechaza si status ∉ {proposed, confirmed}; según kind: cancel_email/claim_email ⇒ sender.send(Email(**payload)) y status sent/failed con result; replace_with_miniapp ⇒ status confirmed y result {'next': 'publish'} (lo ejecuta replace.publish desde la API); ignore ⇒ skipped. "
  "Publica AgentEvent(agent='negotiator', type='tool_result' o 'error'). Expone make_token(action_id).",
  "pytest tests/test_actions_executor.py -q (escríbelo con storage en memoria y provider dry: flujo completo deja status sent y un .eml; token inválido ⇒ ValueError; segundo confirm ⇒ no reenvía).",
  "Docstring con la máquina de estados de Action.",
  ["src/bond/actions/executor.py", "tests/test_actions_executor.py"],
  deps=["sender", "storage", "events", "cancel_email"], tests=["tests/test_actions_executor.py"], tier="standard")

# =====================================================================
# 7. REPLACE (motor de mini-apps)
# =====================================================================
T("formulas",
  "replace/formulas.py: evaluador aritmético seguro para campos computed",
  "Implementa parse(expr) -> AST propio (tokenizador + parser recursivo descendente) con números, identificadores de campo, + - * /, paréntesis, round(x, n), sum(child_table.field) y evaluate(ast, row: dict, children: dict[str, list[dict]] = {}) -> Decimal; división entre cero ⇒ Decimal(0); identificador desconocido ⇒ FormulaError con nombre. "
  "fields_referenced(expr) -> set[str] para que el validador detecte ciclos. Prohibido usar eval/exec.",
  "pytest tests/test_replace_formulas.py -q pasa (ya existe).",
  "Docstring con la gramática EBNF.",
  ["src/bond/replace/formulas.py", "tests/test_replace_formulas.py"],
  deps=["scaffold"], tests=["tests/test_replace_formulas.py"], tier="standard")

T("spec_validator",
  "replace/validator.py: reglas de validez de MiniAppSpec",
  "Implementa validate(spec) -> list[ValidationError(path, message_es)] y assert_valid(spec): nombres snake_case únicos por tabla y entre tablas; ref_table existente; computed con formula parseable (formulas.parse) y sin ciclos (grafo por fields_referenced); select con options no vacías; al menos una vista form y una list por tabla principal (la primera); ≤8 tablas; ≤30 campos por tabla; seed con claves de tablas existentes y filas con campos existentes. Mensajes en español.",
  "pytest tests/test_replace_validator.py -q pasa (ya existe).",
  "Docstring con la lista numerada de reglas (la UI muestra los mensajes).",
  ["src/bond/replace/validator.py", "tests/test_replace_validator.py"],
  deps=["models", "formulas"], tests=["tests/test_replace_validator.py"], tier="standard")

T("cotizador_example",
  "replace/examples/cotizador.py: spec de referencia del cotizador con seed",
  "Define COTIZADOR: MiniAppSpec(id='cotizador', name='Cotizador', version=1) con tablas clientes(nombre, correo, telefono), productos(nombre, precio money, unidad select[pza, hr, kg, srv]), cotizaciones(cliente ref, fecha date, notas text, subtotal computed=sum(partidas.total), iva computed=round(subtotal*0.16,2), total computed=subtotal+iva, estado select[borrador, enviada, aceptada]), "
  "partidas(cotizacion ref, producto ref, cantidad number, precio_unitario money, total computed=cantidad*precio_unitario); vistas list/form/detail para cotizaciones, list/form para clientes y productos; seed: 3 clientes, 5 productos, 2 cotizaciones con 2-3 partidas. Función get_example(family: str) -> MiniAppSpec que devuelve COTIZADOR para 'cotizaciones' y versiones mínimas (1 tabla) para 'agenda', 'inventario', 'crm', 'formularios'.",
  "pytest tests/test_replace_cotizador.py -q pasa (ya existe: validator sin errores; totales del seed correctos vía formulas).",
  "docs/miniapps.md sección 'Ejemplo: cotizador' con el spec en JSON.",
  ["src/bond/replace/examples/cotizador.py", "docs/miniapps.md", "tests/test_replace_cotizador.py"],
  deps=["spec_validator"], tests=["tests/test_replace_cotizador.py"], tier="standard")

T("engine",
  "replace/engine.py: materializar MiniAppSpec en tablas SQLAlchemy dinámicas",
  "Implementa materialize(spec, engine) -> AppDB(spec, metadata, tables: dict[str, Table]) creando tablas app_{spec.id}_{table} con columnas por FieldType (text→String, number→Numeric(18,4), money→Numeric(18,2), date→Date, bool→Boolean, select→String, ref→Integer FK a la tabla referida, computed→no se persiste); id autoincremental; created_at/updated_at. "
  "Idempotente: si la tabla existe, no la recrea; si faltan columnas (spec nueva), las agrega con ALTER TABLE ADD COLUMN (SQLite y Postgres). Función load_seed(appdb, seed) respetando el orden de dependencias por ref. drop_app(appdb) solo para tests.",
  "pytest tests/test_replace_engine.py -q (escríbelo con sqlite in-memory: materializar COTIZADOR crea 4 tablas; load_seed inserta las filas; materializar de nuevo con un campo extra agrega la columna).",
  "Docstring del módulo con el mapeo de tipos y nombres de tablas.",
  ["src/bond/replace/engine.py", "tests/test_replace_engine.py"],
  deps=["cotizador_example", "storage"], tests=["tests/test_replace_engine.py"], tier="heavy")

T("crud",
  "replace/crud.py: list/get/create/update/delete genéricos con validación y campos computed",
  "Implementa list_rows(appdb, table, *, q=None, limit=100, offset=0), get_row, create_row(data), update_row(id, data), delete_row(id): valida por Field (required, tipo, options, ref existente), ignora computed en escritura y los calcula en lectura con formulas.evaluate (incluye sum sobre tabla hija por ref); errores ValidationError con mensajes en español; búsqueda q sobre campos text. Devuelve dicts JSON-serializables (Decimal → str con 2 decimales, date → ISO).",
  "pytest tests/test_replace_crud.py -q (escríbelo: crear cotización con 2 partidas en COTIZADOR y leerla devuelve subtotal, iva y total exactos; required faltante ⇒ ValidationError; ref inexistente ⇒ ValidationError).",
  "Docstring del módulo con firmas y formato de error.",
  ["src/bond/replace/crud.py", "tests/test_replace_crud.py"],
  deps=["engine", "formulas"], tests=["tests/test_replace_crud.py"], tier="standard")

T("views",
  "replace/views.py: resolver vistas a una configuración lista para el renderizador",
  "Implementa resolve_view(spec, view_name) -> ViewConfig JSON: para list: columnas (default: primeros 5 campos no computed + computed money), etiquetas, tipo por columna, acción 'nuevo' y 'ver'; para form: campos editables con widget sugerido (text, number, money, date, checkbox, select, ref-picker con tabla y campo de etiqueta), subformulario para tablas hijas (ref hacia esta tabla) con sus columnas; para detail: secciones campo/valor + tablas hijas + botón imprimir. nav(spec) -> lista de vistas de nivel superior.",
  "pytest tests/test_replace_views.py -q (escríbelo: form de cotizaciones incluye subformulario partidas; list de productos tiene columna precio tipo money; nav devuelve 3 entradas).",
  "Docstring del módulo con el JSON de ViewConfig del cotizador (contrato con host/web); cópialo en el handoff.",
  ["src/bond/replace/views.py", "tests/test_replace_views.py"],
  deps=["cotizador_example"], tests=["tests/test_replace_views.py"], tier="standard")

T("evaluator",
  "replace/evaluator.py: factibilidad de reemplazar un SaaS por mini-app",
  "Implementa FAMILIES (cotizaciones, agenda, inventario, crm, facturacion_simple, formularios) con palabras clave y comercios conocidos (Alegra, Bind, Zoho, HubSpot free, Calendly, Jotform, Typeform, Google Workspace no, QuickBooks no, Contpaqi no, Shopify no), NOT_REPLACEABLE (contabilidad fiscal, nómina, bancos, hosting, correo, e-commerce con pagos). "
  "evaluate(leak) -> Feasibility(replaceable: bool, family: str | None, reason_es: str, confidence: float) (modelo Pydantic definido en este archivo): reglas primero; si category software y no está en ninguna lista, pregunta a llm.complete(tier='light', json_schema=Feasibility, already_redacted=True) con merchant y monto; en dry devuelve replaceable=False salvo que las reglas digan lo contrario.",
  "pytest tests/test_replace_evaluator.py -q pasa (escríbelo: Alegra ⇒ replaceable cotizaciones; QuickBooks ⇒ no; Netflix (streaming) ⇒ no; software desconocido en dry ⇒ no).",
  "Docstring del módulo con las dos listas.",
  ["src/bond/replace/evaluator.py", "tests/test_replace_evaluator.py"],
  deps=["llm", "models"], tests=["tests/test_replace_evaluator.py"], tier="standard")

T("spec_generator",
  "replace/generator.py: proponer MiniAppSpec con LLM (json_schema) partiendo del ejemplo de la familia",
  "Implementa propose_spec(family, context: dict, *, run_id) -> MiniAppSpec: en live llama llm.complete(tier='heavy', json_schema=MiniAppSpec.model_json_schema(), already_redacted=True) con prompt en español que incluye el ejemplo de la familia (get_example) como base, el contexto (merchant reemplazado, giro del negocio si se conoce) y las reglas del validador; valida con validator.assert_valid y reintenta una vez con los errores en el prompt; si vuelve a fallar devuelve el ejemplo. En dry devuelve get_example(family) con id único (family + sufijo corto).",
  "pytest tests/test_replace_generator.py -q (escríbelo: dry devuelve spec válido con id único; con llm.complete monkeypatcheado a un spec inválido, se reintenta y cae al ejemplo).",
  "Docstring con el prompt completo.",
  ["src/bond/replace/generator.py", "tests/test_replace_generator.py"],
  deps=["cotizador_example", "llm"], tests=["tests/test_replace_generator.py"], tier="heavy")

T("nl_edit",
  "replace/nl_edit.py + migrate.py: instrucción en lenguaje natural → SpecDiff → spec nueva y migración",
  "Implementa propose_diff(spec, instruction, *, run_id) -> SpecDiff vía llm.complete(tier='standard', json_schema=SpecDiff, already_redacted=True) con prompt que incluye el spec actual en JSON; en dry: reglas simples para 'agrega campo X [tipo] a TABLA' (default text; 'descuento' ⇒ money), 'quita campo X', 'renombra X a Y', y SpecDiff vacío si no entiende con reason. "
  "apply_diff(spec, diff) -> MiniAppSpec con version+1, sin eliminar campos físicamente (remove ⇒ campo hidden=True; añade ese flag opcional a Field si no existe en models: NO modifiques models.py, usa Field.model_config extra='allow' y documenta). "
  "migrate.py: plan_migration(old, new) -> list[str] de sentencias (ADD COLUMN) y apply_migration(appdb, old, new) que llama a engine.materialize con la spec nueva. Valida con validator antes de aplicar.",
  "pytest tests/test_replace_nl_edit.py -q (escríbelo en dry: 'agrega campo descuento a cotizaciones' ⇒ version 2 y campo money; 'quita campo notas' ⇒ hidden; spec inválido tras diff ⇒ ValidationError y spec original intacta).",
  "Docstring de nl_edit.py con ejemplos de instrucciones soportadas en dry y live.",
  ["src/bond/replace/nl_edit.py", "src/bond/replace/migrate.py", "tests/test_replace_nl_edit.py"],
  deps=["spec_validator", "engine", "llm"], tests=["tests/test_replace_nl_edit.py"], tier="heavy")

T("host_api",
  "host/app.py: bond-host, API que aloja mini-apps (spec, CRUD, edit) con token de servicio",
  "Implementa FastAPI en host/app.py: POST /apps (header X-Bond-Token == BOND_HOST_TOKEN) body {spec, seed} ⇒ valida, materializa (engine) en DATABASE_URL, guarda spec en tabla host_apps(id, version, spec_json, created_at) y responde {'id','url': f'{PUBLIC_URL}/a/{id}'}; "
  "GET /apps/{id}/spec; GET /apps/{id}/views/{view} (views.resolve_view); GET/POST /apps/{id}/{table}, GET/PUT/DELETE /apps/{id}/{table}/{row_id} (crud); POST /apps/{id}/edit {instruction} ⇒ nl_edit + migrate, guarda nueva versión, responde spec; GET /health. Sirve host/web/dist en / y /a/{id} si existe (StaticFiles con fallback a index.html). CORS abierto para GET. Errores JSON {error:{code,message}}.",
  "pytest tests/test_host_api.py -q pasa (escríbelo con TestClient y sqlite in-memory: POST /apps sin token ⇒ 401; con token crea y devuelve url; CRUD de productos; edit sube versión).",
  "docs/host.md: endpoints, variables (DATABASE_URL, BOND_HOST_TOKEN, PUBLIC_URL), cómo correr local (uvicorn host.app:app).",
  ["host/app.py", "host/db.py", "docs/host.md", "tests/test_host_api.py"],
  deps=["crud", "views", "nl_edit"], tests=["tests/test_host_api.py"], tier="standard")

T("host_deploy",
  "host/Dockerfile + render.yaml + fly.toml: despliegue de bond-host con Postgres",
  "Dockerfile multi-stage: etapa node 20 que construye host/web (si existe package.json) y etapa python 3.11-slim que instala el paquete bond y arranca uvicorn host.app:app --host 0.0.0.0 --port $PORT. render.yaml con servicio web + base Postgres gratuita y variables; fly.toml equivalente. Script host/deploy.md con los pasos exactos para Render y para Fly, y cómo obtener la URL pública. Health check en /health.",
  "docker build -t bond-host host/ -f host/Dockerfile . termina; docker run -e DATABASE_URL=sqlite:///tmp.db -p 8080:8080 bond-host responde /health.",
  "host/deploy.md completo; añade a docs/host.md el enlace.",
  ["host/Dockerfile", "host/render.yaml", "host/fly.toml", "host/deploy.md", "host/.dockerignore", "docs/host.md"],
  deps=["host_api"], tier="standard", kind="infra")

T("publish",
  "replace/publish.py: publicar spec + seed en bond-host y devolver URL",
  "Implementa publish(spec, seed, *, run_id) -> PublishResult(url, app_id, version): POST {BOND_HOST_URL}/apps con X-Bond-Token; si BOND_HOST_URL no está configurado o falla, modo local: materializa en la BD local y devuelve url f'http://localhost:8000/a/{spec.id}' (la API de bond-core servirá ese runtime con las mismas rutas que host). edit_remote(app_id, instruction) -> PublishResult. Guarda la spec y url con storage.save_spec. Publica AgentEvent(agent='builder').",
  "pytest tests/test_replace_publish.py -q (escríbelo con httpx.MockTransport: éxito devuelve url remota; sin BOND_HOST_URL devuelve url local y guarda spec).",
  "Docstring del módulo con ambos modos.",
  ["src/bond/replace/publish.py", "tests/test_replace_publish.py"],
  deps=["engine", "events", "storage"], tests=["tests/test_replace_publish.py"], tier="standard")

# --- host web runtime (React genérico) ---
T("host_web_scaffold",
  "host/web: scaffold Vite + React del runtime genérico de mini-apps",
  "Crea host/web (Vite react-ts) con router por hash (#/apps/{id}/{view}), cliente API en src/api.ts (getSpec, getView, listRows, createRow, updateRow, deleteRow, edit) que usa la base de la URL actual, store mínimo, página de carga y error en español, vitest configurado. Base path configurable para servirse bajo /a/{id}. Mobile first: viewport, fuente del sistema, tokens en src/theme.css.",
  "cd host/web && npm install && npm run build && npm test -- --run pasan.",
  "host/web/README.md con rutas y contrato con ViewConfig (enlaza docs/miniapps.md).",
  ["host/web/package.json", "host/web/package-lock.json", "host/web/tsconfig.json", "host/web/tsconfig.node.json", "host/web/vite.config.ts", "host/web/index.html",
   "host/web/src/main.tsx", "host/web/src/App.tsx", "host/web/src/api.ts", "host/web/src/theme.css", "host/web/src/router.tsx", "host/web/README.md", "host/web/.gitignore", "host/web/vitest.setup.ts", "host/web/src/App.test.tsx"],
  deps=["scaffold"], tier="light", kind="frontend")

T("host_web_list",
  "host/web: vista lista genérica (búsqueda, columnas por tipo, botón nuevo)",
  "Implementa src/views/ListView.tsx: recibe ViewConfig kind=list; tabla responsiva (en móvil, tarjetas); formatea money con Intl es-MX, date dd/mm/yyyy, bool ✓/—, ref muestra la etiqueta; buscador con debounce que llama listRows(q); botón 'Nuevo' navega al form; clic en fila navega a detail. Test con datos mock.",
  "npm test -- --run src/views/ListView.test.tsx pasa; en el navegador la lista de productos del cotizador se ve bien a 375 px.",
  "Comentario de cabecera con las props.",
  ["host/web/src/views/ListView.tsx", "host/web/src/views/ListView.module.css", "host/web/src/views/ListView.test.tsx", "host/web/src/format.ts"],
  deps=["host_web_scaffold"], tier="standard", kind="frontend")

T("host_web_form",
  "host/web: formulario genérico con subformulario de tablas hijas y validación",
  "Implementa src/views/FormView.tsx: genera inputs por widget (text, number, money con 2 decimales, date, checkbox, select, ref-picker que carga opciones de la tabla referida), required y mensajes en español; subformulario para hijas (filas agregables/eliminables) que al guardar crea la fila padre y luego las hijas con el ref; muestra campos computed en solo lectura recalculando en cliente con una copia simple de las fórmulas del spec (o pidiendo al servidor tras guardar). Modo crear y editar.",
  "npm test -- --run src/views/FormView.test.tsx pasa; crear una cotización con 2 partidas desde el navegador muestra el total con IVA.",
  "Comentario de cabecera con las props y limitaciones.",
  ["host/web/src/views/FormView.tsx", "host/web/src/views/FormView.module.css", "host/web/src/views/FormView.test.tsx", "host/web/src/components/RefPicker.tsx", "host/web/src/components/SubForm.tsx"],
  deps=["host_web_scaffold"], tier="heavy", kind="frontend")

T("host_web_detail",
  "host/web: vista detalle imprimible + barra de navegación + caja de edición por lenguaje natural",
  "Implementa src/views/DetailView.tsx (secciones campo/valor, tablas hijas, botón Imprimir con CSS @media print limpio), src/components/Nav.tsx (vistas de nav(spec), nombre de la app) y src/components/EditBox.tsx (input 'Pide un cambio…' que llama POST /edit, muestra 'Aplicando…', recarga spec y muestra 'Listo: versión N'). Integra todo en App.tsx según la ruta.",
  "npm run build pasa; flujo manual: abrir cotización → imprimir muestra solo el detalle; EditBox con 'agrega campo descuento' cambia el formulario.",
  "host/web/README.md actualizado con el flujo completo.",
  ["host/web/src/views/DetailView.tsx", "host/web/src/views/DetailView.module.css", "host/web/src/components/Nav.tsx", "host/web/src/components/EditBox.tsx", "host/web/src/print.css", "host/web/README.md"],
  deps=["host_web_list", "host_web_form"], tier="standard", kind="frontend")

# =====================================================================
# 8. AGENTS
# =====================================================================
T("policy",
  "agents/policy.py: reglas duras de decisión por fuga (sin LLM)",
  "Implementa decide(leak, feasibility: Feasibility | None) -> Decision(kind: ActionKind, rationale_es, confidence) con EXACTAMENTE las reglas de SPEC 5.8 (la categoría se lee de leak.details['category'], que todos los detectores rellenan): duplicate_charge ⇒ claim_email; price_increase con annual_amount < 300 ⇒ ignore, si no cancel_email; ghost_subscription con confidence < 0.6 ⇒ ignore, si category software y feasibility.replaceable ⇒ replace_with_miniapp, si no cancel_email; avoidable_fee ⇒ claim_email si details['occurrences']==1, si no ignore. rationale_es explica la regla aplicada con los números.",
  "pytest tests/test_agents_policy.py -q pasa (ya existe, una prueba por regla).",
  "Docstring con la tabla de reglas; es lo que el panel muestra como 'por qué'.",
  ["src/bond/agents/policy.py", "tests/test_agents_policy.py"],
  deps=["models", "evaluator"], tests=["tests/test_agents_policy.py"], tier="light")

T("agent_base",
  "agents/base.py + tools.py: clase Agent con bucle de herramientas, eventos y modo dry",
  "Implementa en tools.py Tool(name, description_es, schema: dict, fn: callable) y ToolRegistry (register, get, to_llm_tools() en formato de tool-use de Anthropic). "
  "En base.py: Agent(name, system_prompt_es, tools: ToolRegistry, bus, run_id) con async run(input: dict) -> dict: emite started; en live usa llm.run_tool_loop (already_redacted=True) emitiendo tool_call/tool_result por paso y decision al final; en dry ejecuta un plan fijo que define cada subclase (método dry_plan) para que la demo sea determinista sin red; emite finished o error. "
  "NO implementes aquí las herramientas de negocio: cada especialista (auditor, negotiator, builder) define y registra las suyas en su propio archivo. Nunca pasa transacciones crudas: solo las ya tachadas del run.",
  "pytest tests/test_agents_base.py -q (escríbelo: un agente de prueba con una tool falsa en dry emite started, tool_call, tool_result, finished en orden; una tool que lanza ⇒ evento error y la excepción se propaga controlada; to_llm_tools produce name/description/input_schema).",
  "docs/agentes.md sección 'Base': ciclo de vida, eventos emitidos y cómo un especialista registra herramientas.",
  ["src/bond/agents/base.py", "src/bond/agents/tools.py", "docs/agentes.md", "tests/test_agents_base.py"],
  deps=["llm", "events"], tests=["tests/test_agents_base.py"], tier="heavy")

T("auditor",
  "agents/auditor.py: especialista que detecta y explica fugas",
  "Implementa Auditor(Agent) y registra en este archivo sus herramientas detect_leaks (leaks.report.detect_all) y estimate_savings (leaks.savings.compute_totals): input {run_id, transactions(tachadas)} → usa ambas, para cada fuga llama leaks.explain y emite un evento decision por fuga ('Detecté {kind} en {merchant}: {monto}/año'); output {leaks: list[Leak], totals}. dry_plan ejecuta lo mismo sin LLM (explain en dry usa plantilla).",
  "pytest tests/test_agents_auditor.py -q (escríbelo: sobre el corpus sintético tachado produce las fugas de expected.json y un evento decision por fuga).",
  "Docstring del módulo.",
  ["src/bond/agents/auditor.py", "tests/test_agents_auditor.py"],
  deps=["agent_base", "explain", "leaks_report"], tests=["tests/test_agents_auditor.py"], tier="standard")

T("negotiator",
  "agents/negotiator.py: especialista que decide y redacta la acción por fuga",
  "Implementa Negotiator(Agent) y registra en este archivo sus herramientas draft_cancel_email (actions.cancel_email.build_cancel), draft_claim_email (actions.claim_email.build_claim) y lookup_cancel_steps (actions.steps.lookup): input {leak, feasibility, user} → policy.decide; según kind usa esas herramientas; crea Action(status='proposed', rationale=decision.rationale_es, payload) y la guarda en storage; emite decision con el kind elegido y el porqué. En live puede pedir al LLM (tier light) que mejore el tono del correo, pero la decisión del kind SIEMPRE es la de policy (no la cambia el LLM).",
  "pytest tests/test_agents_negotiator.py -q (escríbelo: ghost de Canva con feasibility replaceable ⇒ Action replace_with_miniapp; duplicado Telcel ⇒ claim_email con payload.to; evento decision presente).",
  "Docstring del módulo con la regla 'el LLM no decide el kind'.",
  ["src/bond/agents/negotiator.py", "tests/test_agents_negotiator.py"],
  deps=["agent_base", "policy", "storage", "cancel_email"], tests=["tests/test_agents_negotiator.py"], tier="standard")

T("builder",
  "agents/builder.py: especialista que evalúa, propone y publica la mini-app",
  "Implementa Builder(Agent) y registra en este archivo sus herramientas evaluate_replacement (replace.evaluator.evaluate), propose_miniapp (replace.generator.propose_spec) y publish_miniapp (replace.publish.publish): input {leak, user, business_context} → evaluate_replacement; si replaceable: propose_miniapp(family), valida, guarda spec (storage.save_spec) y emite decision ('Propongo {name} con {n} tablas'); publish solo cuando se le pide explícitamente con input {'publish': True, 'spec_id'} (lo dispara la API tras confirmación del usuario) y entonces emite tool_result con la URL. dry_plan usa el ejemplo de la familia.",
  "pytest tests/test_agents_builder.py -q (escríbelo en dry: ghost de Canva ⇒ spec guardada de familia 'formularios' o 'cotizaciones' según evaluator; publish con BOND_HOST_URL vacío devuelve url local).",
  "Docstring del módulo.",
  ["src/bond/agents/builder.py", "tests/test_agents_builder.py"],
  deps=["agent_base", "storage", "evaluator", "spec_generator", "publish"], tests=["tests/test_agents_builder.py"], tier="standard")

T("coordinator",
  "agents/coordinator.py: orquesta auditor → (negociador ∥ constructor) con decisiones visibles",
  "Implementa async run_coordinator(run_id, transactions_redacted, user, *, bus, store) -> CoordinatorResult(report, actions, specs): emite started y un evento decision con el plan ('1) auditar 2) decidir por fuga 3) construir reemplazos'); ejecuta Auditor; guarda leaks; para cada fuga (asyncio.gather con semáforo 3): evaluator si category software, Negotiator, y si la decisión es replace_with_miniapp lanza Builder (sin publicar); emite decision resumen por fuga ('{merchant}: {kind} porque {rationale}'); al final emite finished con totales (ahorro anual, acciones por tipo, costo tokens de ledger). Guarda todo en storage y marca Run.status='done'. Errores de un especialista no tumban el run: se emite error y se continúa.",
  "pytest tests/test_agents_coordinator.py -q pasa (escríbelo: en dry sobre el corpus sintético produce ≥1 acción de cada tipo cancel_email, claim_email, replace_with_miniapp; la secuencia de eventos incluye started, decision del plan, una decision por fuga y finished).",
  "Docstring del módulo con el diagrama de secuencia en ASCII y el formato de cada evento (contrato con el panel en vivo); cópialo en el handoff.",
  ["src/bond/agents/coordinator.py", "tests/test_agents_coordinator.py"],
  deps=["auditor", "negotiator", "builder"], tests=["tests/test_agents_coordinator.py"], tier="heavy")

T("runs",
  "agents/runs.py: pipeline completo de un run (ingest → privacy → coordinador) y reproducción",
  "Implementa async execute_run(run_id, file_paths, user, *, bus, store) : crea Run; ingest.pipeline.load_files; emite eventos agent='privacy' con los conteos; privacy.pipeline.redact_transactions; guarda transacciones tachadas; run_coordinator; cierra el bus. replay(run_id) -> list[AgentEvent] desde storage. Toda excepción se convierte en evento error y Run.status='failed'. Es la función que llama la API en segundo plano.",
  "pytest tests/test_agents_runs.py -q (escríbelo: execute_run sobre los 6 CSV sintéticos en dry termina con status done, ≥3 leaks, y los eventos persistidos incluyen privacy y coordinator).",
  "Docstring del módulo con la línea de tiempo típica y duraciones esperadas.",
  ["src/bond/agents/runs.py", "tests/test_agents_runs.py"],
  deps=["coordinator", "privacy_pipeline"], tests=["tests/test_agents_runs.py"], tier="standard")

# =====================================================================
# 9. API (bond-core)
# =====================================================================
T("api_app",
  "api/app.py: FastAPI factory, CORS, /health, manejador de errores JSON, montaje de routers",
  "Implementa create_app() -> FastAPI con CORS para http://localhost:5173, GET /health ⇒ {'status':'ok','mode': settings.llm_mode,'ollama': ollama.is_available()}, exception handlers que devuelven {'error': {'code','message'}} (422 ⇒ 'validation_error' con detalle en español, 404, 500 sin traza); include_router de routes_upload, routes_runs, routes_report, routes_actions, routes_apps bajo prefijo '' (se crean en otras tareas: importa con try/except ImportError para que la app arranque aunque falten y registra en log cuáles faltan). src/bond/api/__main__.py que corre uvicorn en 8000. init_db() en startup.",
  "pytest tests/test_api_health.py -q pasa (ya existe). python -m bond.api arranca.",
  "docs/api.md sección 'Arranque' y formato de error.",
  ["src/bond/api/app.py", "src/bond/api/__main__.py", "src/bond/api/errors.py", "docs/api.md", "tests/test_api_health.py"],
  deps=["config", "ollama", "storage"], tests=["tests/test_api_health.py"], tier="light")

T("api_upload",
  "api/routes_upload.py: POST /runs con archivos → run_id y arranque del run en segundo plano",
  "Implementa POST /runs (multipart files[]): valida 1-12 archivos, extensión .csv/.pdf, tamaño ≤10 MB cada uno; guarda en un directorio temporal del run (nunca en el repo); crea Run en storage con status 'queued'; lanza agents.runs.execute_run con BackgroundTasks (o asyncio.create_task) y responde 202 {'run_id'}. Acepta también JSON {'demo': true} que usa data/synthetic/*.csv (para el botón 'Probar con datos de ejemplo'). user se toma de campos opcionales del form (name, email, last4).",
  "pytest tests/test_api_upload.py -q pasa (escríbelo: 202 con run_id; extensión inválida ⇒ 422 con error JSON; demo true ⇒ 202).",
  "Docstring del router con request/response de ejemplo (api_docs lo consolidará).",
  ["src/bond/api/routes_upload.py", "tests/test_api_upload.py"],
  deps=["api_app", "runs"], tests=["tests/test_api_upload.py"], tier="standard")

T("api_runs",
  "api/routes_runs.py: GET /runs/{id}, SSE /runs/{id}/events y /runs/{id}/privacy/sample",
  "Implementa GET /runs/{id} ⇒ {status, period_start, period_end, transactions_count, privacy_counts, llm_used, cost: ledger.summary}; GET /runs/{id}/events con sse-starlette: reproduce historial (events.history o storage si el run terminó) y luego stream en vivo, evento 'done' al cerrar, keep-alive cada 15 s; GET /runs/{id}/privacy/sample ⇒ {'sample': [[after_regex, final], ...]} desde PrivacyResult guardado en Run. 404 JSON si no existe.",
  "pytest tests/test_api_runs.py -q (escríbelo: run inexistente ⇒ 404 JSON; tras publicar 2 eventos en el bus, el endpoint SSE devuelve ambos; sample tiene ≤3 pares).",
  "Docstring del router con ejemplo de cada evento SSE.",
  ["src/bond/api/routes_runs.py", "tests/test_api_runs.py"],
  deps=["api_app", "events", "ledger", "privacy_pipeline"], tests=["tests/test_api_runs.py"], tier="standard")

T("api_report_actions",
  "api/routes_report.py + routes_actions.py: reporte, lista de acciones y confirmación",
  "Implementa GET /runs/{id}/report ⇒ Report (storage.load_leaks + totals) 409 si el run no terminó; GET /runs/{id}/actions ⇒ list[Action] con confirm_token = executor.make_token(id); POST /actions/{id}/confirm body {token} ⇒ executor.confirm_and_execute y devuelve Action; si kind replace_with_miniapp devuelve además {'next': '/apps/{spec_id}/publish'}.",
  "pytest tests/test_api_actions.py -q (escríbelo con provider dry: confirmar una cancel_email deja status sent y un .eml; token malo ⇒ 403 JSON; report antes de terminar ⇒ 409).",
  "Docstring del router con ejemplos.",
  ["src/bond/api/routes_report.py", "src/bond/api/routes_actions.py", "tests/test_api_actions.py"],
  deps=["api_app", "executor", "leaks_report"], tests=["tests/test_api_actions.py"], tier="standard")

T("api_apps",
  "api/routes_apps.py: proponer, publicar y editar mini-apps; runtime local en /a/{id}",
  "Implementa POST /apps/propose {run_id, leak_id} ⇒ Builder en modo propose ⇒ MiniAppSpec + spec_id; POST /apps/{spec_id}/publish ⇒ replace.publish ⇒ {'url'}; POST /apps/{spec_id}/edit {instruction} ⇒ nl_edit + (edit_remote si está en host, si no migrate local) ⇒ {spec, url, version}; y, para el modo local, monta las mismas rutas de host/app.py bajo /a/{id} reutilizando sus routers (importa de host.app las funciones, no copies) y sirve host/web/dist si existe.",
  "pytest tests/test_api_apps.py -q (escríbelo en dry sin BOND_HOST_URL: propose devuelve spec válida; publish devuelve url local; edit sube version; GET /a/{id}/spec responde).",
  "Docstring del router con la nota de modo local vs host.",
  ["src/bond/api/routes_apps.py", "tests/test_api_apps.py"],
  deps=["api_app", "builder", "publish", "nl_edit", "host_api"], tests=["tests/test_api_apps.py"], tier="standard")

T("api_docs",
  "docs/api.md completo + ejemplos curl + colección HTTP",
  "Completa docs/api.md con todos los endpoints de SPEC 5.9 (ya documentados parcialmente por otras tareas): tabla, ejemplo de request y response real tomado de correr la app en dry, códigos de error; crea docs/bond.http (formato REST Client) con las llamadas en orden del demo. Verifica contra el OpenAPI generado (/openapi.json) que no falte ninguna ruta.",
  "python -c que descarga /openapi.json de la app en TestClient y compara el conjunto de rutas con las listadas en docs/api.md: sin diferencias.",
  "El propio docs/api.md.",
  ["docs/bond.http", "docs/api.md"],
  deps=["api_upload", "api_runs", "api_report_actions", "api_apps"], tier="light", kind="docs")

# =====================================================================
# 10. WEB (producto)
# =====================================================================
T("web_theme",
  "web/src/theme.ts + globals.css + componentes base (Button, Card, Badge, Progress, Money)",
  "Define tokens: paleta (fondo claro, acento verde 'ahorro' y ámbar 'atención', texto alto contraste AA), tipografía del sistema con escala 14/16/20/28/40, radios 12 px, sombras suaves, espaciado 4-8-16-24-32; globals.css con reset, foco visible, @media (prefers-reduced-motion). Componentes en src/components/ui/: Button (primary/secondary/danger, loading), Card, Badge (kind de fuga con color), Progress (determinada e indeterminada), Money (formatea MXN con Intl es-MX y signo), Step indicator de 7 pasos. Tests de render básicos.",
  "npm test -- --run src/components/ui pasa; npm run build pasa; una página de muestra src/screens/Kitchen.tsx (solo dev) muestra todos.",
  "Comentario de cabecera en theme.ts con los tokens y cuándo usar cada componente.",
  ["web/src/theme.ts", "web/src/globals.css", "web/src/components/ui/", "web/src/screens/Kitchen.tsx"],
  deps=["web_scaffold"], tier="standard", kind="frontend")

T("web_api_store",
  "web/src/api/ + store: cliente tipado de la API y store Zustand del run",
  "Crea src/api/types.ts (espejo TS de Transaction, Leak, Action, Report, AgentEvent, MiniAppSpec según docs/contratos.md), src/api/client.ts (createRun(files|demo), getRun, getReport, getActions, confirmAction, proposeApp, publishApp, editApp, subscribeEvents(runId, onEvent) con EventSource y reconexión), src/store/run.ts (Zustand: step, runId, status, privacyCounts, events[], report, actions, spec, url, errors; acciones para cada transición; selector de decisiones del coordinador). Mock del cliente para tests en src/api/mock.ts que reproduce un run de ejemplo con eventos temporizados.",
  "npm test -- --run src/store src/api pasa (el store transita Subir→Tachado→Agentes→Reporte con el mock).",
  "Comentarios de cabecera en client.ts y run.ts describiendo el estado y las transiciones.",
  ["web/src/api/", "web/src/store/"],
  deps=["web_scaffold"], tier="standard", kind="frontend")

T("web_upload",
  "web/ pantalla Subir: arrastrar CSV, aviso de privacidad y botón 'Probar con datos de ejemplo'",
  "Implementa src/screens/Upload.tsx: zona drag&drop + input múltiple (.csv,.pdf), lista de archivos con tamaño, campos opcionales nombre/correo (para los correos de baja) y últimos 4 dígitos, aviso fijo 'Tus datos se tachan en tu compu antes de salir a internet' con icono, botón primario 'Analizar' y secundario 'Probar con datos de ejemplo' (demo=true). Valida extensión y tamaño en cliente con mensajes en español. Al enviar llama createRun y avanza el step.",
  "npm test -- --run src/screens/Upload.test.tsx pasa (archivo inválido muestra error; demo llama al cliente); se ve bien a 375 px.",
  "Comentario de cabecera con props y eventos del store que usa.",
  ["web/src/screens/Upload.tsx", "web/src/screens/Upload.module.css", "web/src/screens/Upload.test.tsx", "web/src/components/Dropzone.tsx"],
  deps=["web_theme", "web_api_store"], tier="standard", kind="frontend")

T("web_privacy",
  "web/ pantalla Tachado: conteos por tipo, muestra antes/después y estado de la IA local",
  "Implementa src/screens/Privacy.tsx: barra de progreso mientras llegan eventos agent='privacy'; tarjetas con conteos ([TARJETA] 'tarjetas', [CLABE] 'cuentas CLABE', [EMAIL] 'correos', [TEL] 'teléfonos', [NOMBRE] 'nombres', ...) usando etiquetas en español; botón 'Ver muestra' que abre 3 pares antes/después (de /privacy/sample) con los tachados resaltados; indicador 'IA local: activa/no disponible (solo reglas)'; avanza automáticamente al paso Agentes cuando llega el primer evento del coordinador.",
  "npm test -- --run src/screens/Privacy.test.tsx pasa con el mock (conteos renderizados, muestra abre).",
  "Comentario de cabecera.",
  ["web/src/screens/Privacy.tsx", "web/src/screens/Privacy.module.css", "web/src/screens/Privacy.test.tsx", "web/src/components/RedactionSample.tsx"],
  deps=["web_theme", "web_api_store"], tier="standard", kind="frontend")

T("web_agents_live",
  "web/ pantalla Agentes en vivo: panel con coordinador y especialistas, decisiones y costo",
  "Implementa src/screens/AgentsLive.tsx: 4 columnas (móvil: acordeón) Coordinador, Auditor, Negociador, Constructor; cada evento SSE se agrega como fila con icono por type (started, tool_call con nombre de herramienta, tool_result, decision resaltada, error); las decisiones se muestran además en una línea de tiempo superior ('Netflix: enviar baja, porque …'); contador de tokens/costo del run; animación sutil de 'trabajando' por agente activo; botón 'Ver reporte' se habilita al evento finished del coordinador. Debe seguir legible con 200+ eventos (virtualiza o colapsa tool_result).",
  "npm test -- --run src/screens/AgentsLive.test.tsx pasa con el mock temporizado (eventos se asignan a su columna; decision aparece en la línea de tiempo; botón se habilita al terminar).",
  "Comentario de cabecera con el mapeo evento→UI (contrato con docs/agentes.md).",
  ["web/src/screens/AgentsLive.tsx", "web/src/screens/AgentsLive.module.css", "web/src/screens/AgentsLive.test.tsx", "web/src/components/AgentColumn.tsx", "web/src/components/DecisionTimeline.tsx"],
  deps=["web_theme", "web_api_store"], tier="heavy", kind="frontend")

T("web_report",
  "web/ pantalla Reporte: total ahorrado, tarjetas de fuga con evidencia",
  "Implementa src/screens/Report.tsx: encabezado con ahorro anual y mensual (Money grande), subtítulo con periodo analizado; lista de LeakCard (Badge por kind, merchant, monto/mes y /año, confianza como barra, summary, botón 'Ver evidencia' que despliega las transacciones por id con fecha, descripción tachada y monto); nota cuando una fuga fue 'superseded_by' otra; vacío amable si no hay fugas. Botón 'Ver acciones'.",
  "npm test -- --run src/screens/Report.test.tsx pasa con el mock (3 tarjetas, total correcto, evidencia despliega).",
  "Comentario de cabecera.",
  ["web/src/screens/Report.tsx", "web/src/screens/Report.module.css", "web/src/screens/Report.test.tsx", "web/src/components/LeakCard.tsx"],
  deps=["web_theme", "web_api_store"], tier="standard", kind="frontend")

T("web_actions",
  "web/ pantalla Acciones: una tarjeta por acción con confirmación de un clic y estado de envío",
  "Implementa src/screens/Actions.tsx: ActionCard por Action: merchant, kind en español ('Enviar baja', 'Enviar reclamo', 'Reemplazar por mini-app', 'Ignorar'), rationale del coordinador, vista previa del correo (asunto y cuerpo plegable; si missing_fields, campo para completar últimos 4 dígitos antes de enviar), destinatario y aviso si to_is_user; botón primario que llama confirmAction y muestra 'Enviado a … a las …' o el error; para replace, el botón lleva a la pantalla Mini-app. Resumen arriba: n acciones, n enviadas.",
  "npm test -- --run src/screens/Actions.test.tsx pasa con el mock (confirmar cambia estado; missing_fields bloquea hasta completar).",
  "Comentario de cabecera.",
  ["web/src/screens/Actions.tsx", "web/src/screens/Actions.module.css", "web/src/screens/Actions.test.tsx", "web/src/components/ActionCard.tsx", "web/src/components/EmailPreview.tsx"],
  deps=["web_theme", "web_api_store"], tier="standard", kind="frontend")

T("web_miniapp",
  "web/ pantalla Mini-app: propuesta del constructor, publicar, abrir y editar por lenguaje natural",
  "Implementa src/screens/MiniApp.tsx: muestra la spec propuesta de forma legible (nombre, descripción, tablas con sus campos como chips, vistas), botón 'Publicar' (publishApp) con progreso, al terminar muestra la URL con botón 'Abrir' (nueva pestaña) y código QR (librería ligera qrcode), caja 'Pide un cambio…' que llama editApp y muestra 'Versión N aplicada'; enlace 'Ver resumen'.",
  "npm test -- --run src/screens/MiniApp.test.tsx pasa con el mock (publicar muestra URL; editar incrementa versión).",
  "Comentario de cabecera.",
  ["web/src/screens/MiniApp.tsx", "web/src/screens/MiniApp.module.css", "web/src/screens/MiniApp.test.tsx", "web/src/components/SpecPreview.tsx"],
  deps=["web_theme", "web_api_store"], tier="standard", kind="frontend")

T("web_summary",
  "web/ pantalla Resumen + App.tsx con los 7 pasos conectados",
  "Implementa src/screens/Summary.tsx (ahorro anual, acciones ejecutadas, apps creadas, costo del run en tokens, botón 'Analizar otros estados') y reescribe src/App.tsx para renderizar la pantalla según store.step con el Step indicator, encabezado con logo de texto 'Bond' y pie con el aviso de privacidad. Maneja estados de error globales (run failed ⇒ pantalla de error con reintentar) y carga.",
  "npm test -- --run pasa completo; flujo manual con 'Probar con datos de ejemplo' contra la API en dry recorre los 7 pasos sin recargar.",
  "web/README.md sección 'Flujo' con captura o descripción de cada paso.",
  ["web/src/screens/Summary.tsx", "web/src/screens/Summary.module.css", "web/src/App.tsx", "web/src/App.test.tsx", "web/src/components/StepHeader.tsx", "web/src/components/ErrorScreen.tsx", "web/README.md"],
  deps=["web_upload", "web_privacy", "web_agents_live", "web_report", "web_actions", "web_miniapp"], tier="standard", kind="frontend")

T("web_mobile_qa",
  "web/ QA móvil y accesibilidad: 375 px, foco, contraste, textos",
  "Revisa todas las pantallas a 375×667 y 1280 px: sin scroll horizontal, botones ≥44 px, orden de foco lógico, aria-labels en iconos, contraste AA (usa un script con axe-core en vitest o Playwright si ya está); corrige textos para que sean es-MX naturales y consistentes (mismo término siempre: 'fuga', 'baja', 'reclamo', 'mini-app'). Añade src/i18n/es.ts con TODAS las cadenas y reemplaza literales.",
  "npm test -- --run pasa; el test de axe no reporta violaciones serias; lista de verificación en docs/ux-checklist.md marcada.",
  "docs/ux-checklist.md con lo revisado y lo pendiente.",
  ["web/src/i18n/", "docs/ux-checklist.md", "web/src/a11y.test.tsx"],
  deps=["web_summary"], tier="light", kind="frontend")

# =====================================================================
# 11. DEMO, QA, DOCS
# =====================================================================
T("e2e_core",
  "tests/test_e2e_core.py: CSV sintético → run completo en dry → reporte, acciones y spec",
  "Prueba de punta a punta con TestClient: POST /runs demo=true, espera (poll) status done ≤30 s, GET report ⇒ fugas de expected.json, GET actions ⇒ ≥1 de cada kind cancel_email/claim_email/replace_with_miniapp, POST confirm de la cancel ⇒ sent y .eml en outbox, POST propose+publish ⇒ url local, GET /a/{id}/spec ⇒ 200, POST edit ⇒ version 2. Todo en dry, sin red. Marca con pytest.mark.e2e.",
  "pytest tests/test_e2e_core.py -q pasa en <60 s.",
  "docs/e2e.md con la secuencia y tiempos medidos.",
  ["tests/test_e2e_core.py", "docs/e2e.md"],
  deps=["api_upload", "api_runs", "api_report_actions", "api_apps"], tests=["tests/test_e2e_core.py"], tier="standard", kind="tests")

T("demo_script",
  "scripts/demo.sh + make demo: genera datos, arranca core, web y host local, abre el navegador",
  "scripts/demo.sh: comprueba .env (si falta, copia .env.example y avisa que correrá en dry), genera data/synthetic si no existe, arranca uvicorn bond.api en 8000, npm run dev en web (5173) y, si BOND_HOST_URL está vacío, nada más (modo local); abre http://localhost:5173; Ctrl-C mata todo (trap). Makefile demo llama al script. scripts/demo_reset.sh borra bond.db y outbox/.",
  "make demo levanta todo en una Mac limpia con Python 3.11 y Node 20; el flujo 'Probar con datos de ejemplo' llega al resumen.",
  "README sección 'Correr la demo' (la completa la tarea de README; aquí deja docs/demo.md con los pasos y los puertos).",
  ["scripts/demo.sh", "scripts/demo_reset.sh", "docs/demo.md", "Makefile"],
  deps=["api_upload", "web_summary"], tier="light", kind="infra")

T("video_script",
  "docs/video.md: guion de 2 minutos con tiempos, tomas y texto en pantalla",
  "Escribe el guion siguiendo SPEC sección 6: por bloque, segundos, qué se ve (pantalla exacta y clic), qué se dice (voz en off en español, ≤35 palabras por bloque), texto en pantalla; lista de preparación previa (correo del equipo abierto en otra pestaña, celular con la URL de la mini-app, datos de ejemplo cargados, Ollama disponible o modo reglas), y plan B si algo falla en vivo. Incluye la toma final de arquitectura (usa docs/arquitectura.png si existe, si no describe el diagrama).",
  "Leído en voz alta dura ≤1:50. Cada toma corresponde a una pantalla que existe.",
  "El propio docs/video.md.",
  ["docs/video.md"],
  deps=["web_summary"], tier="light", kind="docs")

T("architecture_diagram",
  "docs/arquitectura.md + diagrama: componentes, frontera de privacidad y flujo de un run",
  "Escribe docs/arquitectura.md con: diagrama Mermaid de componentes (bond-core local, Ollama vía Tailscale, Claude API, bond-host + Postgres, runtime React), diagrama de secuencia de un run (ingest → privacy → coordinador → especialistas → acciones → publish), la frontera de privacidad marcada, y decisiones D1-D17 resumidas con su porqué. Exporta el diagrama de componentes a docs/arquitectura.png (mermaid-cli si está disponible; si no, deja el .mmd y una nota).",
  "Los bloques Mermaid renderizan sin error en GitHub (valida con mermaid-cli o un visor).",
  "El propio documento.",
  ["docs/arquitectura.md", "docs/arquitectura.mmd", "docs/arquitectura.png"],
  deps=["coordinator", "api_app"], tier="light", kind="docs")

T("readme",
  "README.md + docs/entrega.md: qué es, para quién, cómo correrlo en 5 comandos, agentes, limitaciones",
  "Reescribe README.md: una frase, para quién, GIF/captura (placeholder con ruta), 'Cómo correrlo' en 5 comandos (clonar, make install, cp .env.example .env, make demo, abrir), 'Cómo funciona por dentro' (enlaza docs/arquitectura.md), 'Cómo se usaron agentes de IA' (coordinador, especialistas, herramientas, decisiones visibles), 'Privacidad' (la garantía exacta), 'Limitaciones honestas', 'Equipo'. "
  "docs/entrega.md: texto listo para pegar en el formulario del Deskathon con los tres apartados obligatorios (problema, cómo se usa, cómo se usaron agentes) ≤300 palabras cada uno, más la nota: 'Cauce (orchestration/) fue nuestra herramienta de trabajo para coordinar agentes de código durante el evento; no forma parte del producto'.",
  "Una persona ajena sigue el README en una Mac limpia y llega al resumen de la demo; los enlaces del README existen (script de verificación de enlaces locales).",
  "El propio README.",
  ["README.md", "docs/entrega.md"],
  deps=["demo_script", "architecture_diagram"], tier="standard", kind="docs")

T("privacy_audit",
  "Auditoría final de privacidad y secretos antes de congelar",
  "Checklist ejecutada y documentada en docs/auditoria.md: (1) grep de logs: ningún logger imprime description de transacciones (busca 'description' en llamadas a log); (2) llm.py recibe siempre already_redacted desde los agentes (grep de complete( sin el flag ⇒ listar); (3) check_secrets --all limpio; (4) data/ sin PII real (revisión manual de los CSV y samples); (5) outbox/ y bond.db en .gitignore; (6) el 'antes' de la muestra de privacidad nunca es crudo (lee privacy.pipeline). Corrige lo que encuentres dentro de tu scope y reporta lo demás en el handoff.",
  "python scripts/check_secrets.py --all sale 0; los greps de (1) y (2) no devuelven casos sin justificar.",
  "docs/auditoria.md con cada punto, resultado y fecha.",
  ["docs/auditoria.md"],
  deps=["e2e_core"], tier="light", kind="tests")

T("freeze_cleanup",
  "Congelación: retirar orchestration/ de main, verificar check_all.sh y etiquetar v1.0",
  "SOLO cuando el equipo lo indique (esta tarea debe reclamarse a mano al final): elimina orchestration/ y EQUIPO.md del árbol de main con git rm (sin reescribir historial), asegúrate de que Makefile y scripts no lo referencien, corre bash scripts/check_all.sh y verifica verde, actualiza README 'Equipo y herramientas' mencionando Cauce como herramienta externa, crea tag v1.0-deskathon. NO hagas push de tags ni merges a main: deja el commit en la rama de la tarea y reporta en el handoff.",
  "scripts/check_all.sh verde; git ls-files no lista orchestration/.",
  "docs/entrega.md: confirma la nota sobre Cauce y añade el commit final.",
  ["EQUIPO.md", "docs/entrega.md"],
  deps=["readme", "privacy_audit", "web_mobile_qa"], tier="light", kind="infra", agents=["human"])

# =====================================================================
# Validación local
# =====================================================================


MERGES = [  # (destino, [fusionadas]) — tareas chicas que no ameritan sesión propia
    ("config", ["ledger"]),
    ("ingest_pipeline", ["dedupe"]),
    ("privacy_verify", ["header_strip"]),
    ("privacy_pipeline", ["privacy_bench"]),
    ("readme", ["api_docs", "architecture_diagram"]),
    ("host_web_list", ["host_web_detail"]),
    ("synthetic_gen", ["bank_formats"]),
]


def apply_merges():
    global TASKS
    by = {t["key"]: t for t in TASKS}
    for into, others in MERGES:
        dst = by[into]
        parts = [dst["description"].replace(PRE, "", 1)]
        titles = [dst["title"]]
        for o in others:
            src = by[o]
            parts.append(src["description"].replace(PRE, "", 1))
            titles.append(src["title"])
            dst["scope"] = list(dict.fromkeys(dst["scope"] + src["scope"]))
            dst["test_paths"] = list(dict.fromkeys(dst["test_paths"] + src["test_paths"]))
            dst["depends_on"] = list(dict.fromkeys(dst["depends_on"] + src["depends_on"]))
            order = {"light": 0, "standard": 1, "heavy": 2}
            if order[src["tier"]] > order[dst["tier"]]:
                dst["tier"] = src["tier"]
        dst["title"] = " + ".join(titles)[:180]
        dst["description"] = PRE + "Esta tarea agrupa " + str(len(parts)) + " partes; termina TODAS antes de cerrar. " + " ".join(
            f"PARTE {i + 1}: {p}" for i, p in enumerate(parts))
        gone = set(others)
        for t in TASKS:
            if t["key"] in gone:
                continue
            deps = [into if d in gone else d for d in t["depends_on"]]
            t["depends_on"] = [d for d in dict.fromkeys(deps) if d != t["key"]]
        TASKS = [t for t in TASKS if t["key"] not in gone]
        by = {t["key"]: t for t in TASKS}
    # una tarea no puede depender de algo que va después de ella en el archivo: reordena topológicamente
    order, seen = [], set()
    by = {t["key"]: t for t in TASKS}
    def visit(k):
        if k in seen:
            return
        seen.add(k)
        for d in by[k]["depends_on"]:
            visit(d)
        order.append(by[k])
    for t in TASKS:
        visit(t["key"])
    TASKS = order


def overlap(a: list[str], b: list[str]) -> bool:
    def n(p): return p.strip().rstrip("/")
    for x in a:
        for y in b:
            x2, y2 = n(x), n(y)
            if x2 == y2 or x2.startswith(y2 + "/") or y2.startswith(x2 + "/"):
                return True
    return False


def ancestors(key, by):
    seen, stack = set(), list(by[key]["depends_on"])
    while stack:
        c = stack.pop()
        if c in seen:
            continue
        seen.add(c)
        stack.extend(by[c]["depends_on"])
    return seen


def main():
    apply_merges()
    by = {t["key"]: t for t in TASKS}
    warns = []
    for i, a in enumerate(TASKS):
        for b in TASKS[i + 1:]:
            if b["key"] in ancestors(a["key"], by) or a["key"] in ancestors(b["key"], by):
                continue
            if overlap(a["scope"], b["scope"]):
                warns.append(f"{a['key']} <-> {b['key']}: " + ", ".join(sorted(set(a["scope"]) & set(b["scope"])) or ["(prefijo)"]))
    tiers = {}
    for t in TASKS:
        tiers[t["tier"]] = tiers.get(t["tier"], 0) + 1
    print(f"{len(TASKS)} tareas; tiers={tiers}; con test_paths={sum(1 for t in TASKS if t['test_paths'])}")
    for w in warns:
        print("WARN overlap", w)
    out = sys.argv[1] if len(sys.argv) > 1 else "plan.json"
    with open(out, "w", encoding="utf-8") as f:
        json.dump(TASKS, f, ensure_ascii=False, indent=1)
    print("escrito", out)
    return 1 if warns else 0


if __name__ == "__main__":
    sys.exit(main())
