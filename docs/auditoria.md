# Auditoría final de privacidad y secretos

- **Tarea:** T075 (rama `task/T075`)
- **Fecha:** 2026-12-11
- **Alcance:** lectura de `src/bond/`, `data/`, `.gitignore`, `scripts/check_secrets.py` y tests de privacidad. No se cambió código: el alcance del agente era solo este documento.

## Resumen

| # | Punto | Resultado |
|---|---|---|
| 1 | Logs sin descripciones de transacciones | **PASA** (lectura estática) |
| 2 | `complete(` siempre con `already_redacted` y texto que salió de `privacy.pipeline` | **FALLA**: 2 flujos mandan texto de usuario sin tachar con la guardia apagada |
| 3 | `check_secrets.py --all` sale 0 | **NO EJECUTADO** (ver nota). Equivalente con `grep`: sin secretos reales |
| 4 | `data/` sin PII real | **PASA** con observaciones (datos declarados ficticios) |
| 5 | `outbox/` y `bond.db` en `.gitignore` | **PASA** en `.gitignore`; `git check-ignore` y `git ls-files` **NO EJECUTADOS** |
| 6 | El "antes" de la muestra de privacidad nunca es crudo | **PASA** (con una nota sobre nombres y un hallazgo funcional) |

Tests: **no se ejecutó ninguno** en esta auditoría (`pytest` requiere aprobación de la herramienta en este entorno). Ver "Pendientes".

---

## 1. Logs: ningún logger imprime descripciones de transacciones

**Comando:** búsqueda de `logger.` / `logging` / `print(` en `src/` y `scripts/`, y revisión de las líneas siguientes a cada llamada de logger (`-A4`) para capturar llamadas multilínea.

**Resultado: PASA.**

- Hay 24 llamadas de logger en `src/`. Ninguna recibe `description`, `Transaction` ni un valor de transacción. Argumentos reales: `provider`, `message_id`, `status`, nombre de excepción, conteos de lotes, código HTTP.
  - `actions/sender.py:154-224`: solo proveedor, nombre de archivo `.eml`, `message_id`, tipo de excepción o estado HTTP. El docstring dice que nunca registra el cuerpo.
  - `privacy/llm_redact.py:163-181`: solo cuenta de descripciones (`kept %d descriptions`), nunca el texto.
  - `core/ollama.py:82-98`: solo timeout, tipo de excepción, código HTTP.
  - `api/errors.py:72`: solo el nombre de la excepción.
- Las únicas apariciones de la palabra "description" junto a un log son los mensajes `kept %d descriptions` (conteo) y comentarios que prohíben loguearlas (`privacy/pipeline.py:8`, `leaks/*.py`, `ingest/dedupe.py`, `agents/auditor.py:39`).
- `print(` aparece solo en un docstring (`actions/sender.py:7`) y en `scripts/` (salida de herramientas de desarrollo). No hay `print` en el camino de la API.
- `grep "\.description"` en `src/` muestra accesos a `description` solo para normalizar, tachar, deduplicar o comparar. Ninguno escribe en un log.

**Nota (no bloqueante):** `privacy/pipeline.py` y `privacy/audit.py` dicen que nunca guardan valores redactados. Esto se cumple: el audit log guarda solo conteos por token (`[TARJETA]`, etc.), validados por regex.

---

## 2. `llm.py` recibe `already_redacted` desde los agentes

**Comando:** `grep "complete("` en `src/`, `scripts/` y `tests/`, y lectura del contexto de cada llamada de `src/`.

**Resultado: FALLA** (hallazgos de privacidad que requieren corrección fuera de este alcance).

### 2.1 Llamadas de producción (`src/`)

Todas las llamadas vivas pasan `already_redacted=True`. No hay ninguna llamada de producción sin el flag.

| Archivo:línea | Agente | Qué entra al prompt | ¿Viene de `privacy.pipeline`? |
|---|---|---|---|
| `leaks/explain.py:28` | leaks | `leak.summary` (comercio, montos, fechas) | Sí (leaks salen de transacciones tachadas) |
| `replace/evaluator.py:136` | builder | comercio canónico y monto | Sí |
| `replace/generator.py:167` | builder | `merchant` (del leak), **`business` y `notes` del usuario** | **No, ver hallazgo A** |
| `replace/nl_edit.py:183` | builder | **instrucción en texto libre del usuario** | **No, ver hallazgo B** |
| `agents/negotiator.py:284` | negotiator | asunto y cuerpo del correo, con nombre, correo y últimos 4 del usuario enmascarados (`_mask_user_pii`) | Parcial: la plantilla viene de `cancel_steps.yaml` y leaks; enmascara solo `name`, `email` y `last4` |

### 2.2 Hallazgos

**Hallazgo A (importante): texto de usuario sin tachar llega a Claude con la guardia apagada.**
- Ruta: `POST /apps/propose` (`api/routes_apps.py:108`) pasa `body.get("business_context")` sin validar → `Builder.run` → `_context()` (`agents/builder.py:109-115`) toma `business` y `notes` → `propose_spec` (`replace/generator.py:155`) → `llm.complete(..., already_redacted=True)` (`generator.py:167`).
- `generator.py:25-27` dice "Only redacted data may go in it: the prompt goes out with the PII guard off", pero ningún llamador lo garantiza.
- Escenario: el usuario escribe en "giro del negocio" algo como `Taller de Juan Pérez, RFC GORM900101AB3, juan@correo.com`. Ese texto sale a la API de Claude sin tachado ni guardia. La regla 6 de `AGENTS.md` y `SPEC.md` §4 (`llm.py`) lo prohíben.

**Hallazgo B (importante): la instrucción de edición llega sin tachar.**
- Ruta: `POST /apps/{id}/edit` (`api/routes_apps.py:140-157`) → `propose_diff(spec, instruction)` (`replace/nl_edit.py:170`) → `_live_diff` → `llm.complete(..., already_redacted=True)` (`nl_edit.py:183`).
- No pasa por `privacy.pipeline` ni por `regex_redact`/`verify`.
- Escenario: "agrega el campo correo de maria@example.com". El correo sale sin guardia.
- Nota: en modo `dry` no sale nada; el problema es solo en `live`.

**Recomendación (fuera de alcance, para la tarea de API/replace):** antes de `llm.complete`, pasar el texto del usuario por `regex_redact.redact` + `verify.enforce` (o por `redact_transactions`-equivalente para texto libre), o llamar con `already_redacted=False` y convertir `PIIGuardError` en un 422 con mensaje en español. Para `business_context`, además validar longitud y tipo en `routes_apps.propose`.

### 2.3 Llamadas en tests

- `tests/test_privacy_pipeline.py:207-208` compara `already_redacted=False` (debe lanzar) contra `True`. Es intencional.
- `tests/test_core_llm.py:22-39,56,125,137` cubre la guardia y el flag. Intencional.
- `tests/test_replace_generator.py`, `tests/test_leaks_explain.py`, `tests/test_agents_negotiator.py` usan `fake_complete` que intercepta la función. No cambian la política.

### 2.4 Llamadas en `scripts/`

- `scripts/gen_plan.py` solo contiene texto de tareas que menciona `complete(`. No ejecuta llamadas.

---

## 3. `check_secrets.py --all` sale 0

**Estado: NO EJECUTADO.** Al intentar `python3 scripts/check_secrets.py --all`, la herramienta de Bash respondió "requires approval" y no se pudo correr. No se intentó evadir la aprobación.

**Equivalente manual (grep sobre el worktree, excluyendo `.git`, `.venv`, `node_modules`, `__pycache__`):**

Patrones de `check_secrets.SECRET_PATTERNS`: `sk-ant-`, `re_[A-Za-z0-9]{20,}`, `AKIA[0-9A-Z]{16}`, `password\s*=\s*["'][^"']{6,}`.

- `sk-ant-` aparece en `SPEC.md:240`, `scripts/gen_plan.py:69,72`, `orchestration/tasks.yaml:329,336,503,511` y `tests/fixtures_secrets/bad.txt:1`. Se verificó con `grep -o` que solo se ven prefijos cortos: los de `gen_plan.py`/`tasks.yaml`/`SPEC.md` son texto que describe el patrón, y los de `bad.txt` y `FAKE` son el fixture de prueba marcado como falso.
- `re_[A-Za-z0-9]{20,}` y `AKIA…` no aparecen en el worktree.
- `password = "…"`: sin resultados.
- `.env`: no existe en el worktree (`ls -la`). `.env.example` solo tiene placeholders (revisión por lectura de la cabecera).

**Pendiente:** el chequeo de números financieros (18 dígitos o tarjetas válidas por Luhn) no se corrió. Los dígitos de 10+ en `data/` solo aparecen en `data/synthetic/` (exento por `check_secrets._is_financial_exempt`). Para cerrar el punto: `python3 scripts/check_secrets.py --all; echo $?` debe imprimir 0.

---

## 4. `data/` sin PII real

**Resultado: PASA** con observaciones. Revisión manual de los CSV y los archivos de muestra.

### 4.1 `data/samples/` (4 CSV + README)

- Titulares: `PERSONA DE EJEMPLO` (`bbva.csv`) y `EMPRESA INVENTADA` (`santander.csv`). Comercios genéricos o de catálogo.
- Referencias `1001`–`2010`: números de secuencia, no cuentas.
- No hay correos, CLABE, tarjetas ni RFC.
- El README dice "Datos ficticios para probar el parser".
- `santander.csv` y `banorte.csv` están en Latin-1; la herramienta de lectura lo marca como no UTF-8, es esperado.

### 4.2 `data/synthetic/` (6 CSV + `expected.json` + README)

- Titular y domicilio de encabezado: `LUCIA FERNANDA ROBLES FICTICIA`, `CALLE INVENTADA 100`, `No. de cliente 00000000`.
- PII plantada, listada en `expected.json` → `pii_values` y en `README.md`:
  - nombres `MARIA GOMEZ RUIZ`, `JUAN PEREZ LOPEZ`, `ANA LUISA TORRES`;
  - CLABE `012180001234567897`;
  - tarjeta `4152313412345678`;
  - correo `maria.gomez@example.com` (dominio reservado);
  - teléfono `3312345678`;
  - RFC `GORM900101AB3`.
- El README declara "Todo es inventado" y el generador es `scripts/gen_synthetic.py`.
- Observaciones:
  - La CLABE y la tarjeta tienen formato válido. No se verificó que sean de una persona real; la declaración del README y el origen del generador lo sostienen. Confirmar con `gen_synthetic.py --seed 42` que se regeneran idénticas.
  - El RFC tiene fecha `900101` (1 de enero): es un patrón de placeholder, no de una persona conocida.
  - `data/synthetic/README.md` menciona `pdf/estado_2026-06.pdf`, pero no existe en `data/synthetic/`. Es un documento desactualizado, no una fuga.

### 4.3 `data/cancel_steps.yaml`

- Los `email_contact` están vacíos. Las URLs son públicas de servicios conocidos. No hay correos personales.

### 4.4 Búsqueda en `data/`

- Correos: solo `maria.gomez@example.com` (en `expected.json` y `2026-08.csv`, ambos planted).
- Secuencias de 10+ dígitos: solo las PII planted listadas arriba.

---

## 5. `outbox/` y `bond.db` en `.gitignore`

**Resultado: PASA** por lectura de `.gitignore`. `git check-ignore` no se pudo ejecutar.

- `.gitignore` contiene `bond.db` y `outbox/`. Como no tienen `/` inicial, aplican en cualquier nivel del repo.
- También contiene `.env` y `.venv`.
- En el worktree no existen `outbox/`, `bond.db` ni `.env`.
- **Segunda sesión (2026-12-11):** `git ls-files | grep -E "bond[.]db|outbox/|[.]env$|cauce-handoff"` devuelve solo `.cauce-handoff.md`. No hay `bond.db`, `outbox/` ni `.env` trackeados. Pero `.cauce-handoff.md` **sí está trackeado**, aunque `.gitignore` lo excluye: un commit anterior lo añadió antes de la regla. Como ese archivo no contiene secretos, no lo cambié, pero debe salir del índice (`git rm --cached .cauce-handoff.md`) en una tarea de mantenimiento. No lo commiteé en esta tarea.
- **Pendiente:** `git check-ignore -v outbox/x.eml bond.db .env` no se pudo ejecutar en la segunda sesión (aprobación requerida).

---

## 6. El "antes" de la muestra de privacidad nunca es crudo

**Lectura de `privacy/pipeline.py`.**

**Resultado: PASA**, con una nota y un hallazgo funcional.

- `_build_sample(after_regex, final_descriptions, regex_touched)` toma el "antes" de `after_regex`, que es la salida de `regex_redact.redact(tx.description)` (`pipeline.py:110`). Nunca es `tx.description` original.
- Cada "antes" pasa por `verify.enforce(before)` (`pipeline.py:61`). Si contiene 10+ dígitos, `@` o un patrón de `PATTERNS`, se reemplaza entero por `[DESCRIPCION_TACHADA]`.
- El "después" es `final_descriptions`, ya verificado.
- Las cabeceras descartadas por `header_strip` no entran a la muestra.

**Nota:** el "antes" está después de `regex_redact` y antes de `llm_redact`. Por eso puede contener nombres de personas sin tachar (regex no los detecta; `llm_redact` sí, pero corre después). Esto es lo que dice `SPEC.md` §4 ("el 'antes' solo con regex aplicado, nunca crudo"), así que cumple la especificación. Aun así, la muestra se expone en `GET /runs/{id}/privacy/sample` (`api/routes_runs.py:99-108`); decidir si el frontend debe mostrarla.

**Hallazgo funcional (no de privacidad):** `save_privacy_result` (`api/routes_runs.py:44`) no tiene llamadas en `src/`. `agents/runs.py:73-85` llama `redact_transactions` pero no guarda el resultado de la muestra. Por eso `GET /runs/{id}/privacy/sample` siempre devuelve `{"sample": []}`.

**Hallazgo menor:** `privacy/pipeline.py:25` `_REDACTED_IDS` es un conjunto global que crece sin límite, y `is_redacted()` (`pipeline.py:38`) solo se usa en tests. No protege nada en producción, porque la guardia de `llm.py` no depende de él.

---

## Pendientes

1. Ejecutar `python3 scripts/check_secrets.py --all` y dejar constancia de la salida 0. En ambas sesiones la herramienta pidió aprobación; no se corrió.
2. Ejecutar `git check-ignore -v outbox/x.eml bond.db .env .cauce-handoff.md`. Tampoco se corrió.
3. Ejecutar `pytest -q tests/test_core_llm.py tests/test_privacy_pipeline.py tests/test_privacy_verify.py tests/test_privacy_llm.py tests/test_check_secrets.py`. Tampoco se corrió: pidió aprobación en ambas sesiones.
3b. Sacar `.cauce-handoff.md` del índice (`git rm --cached`), porque está trackeado pese a `.gitignore`.
4. Corregir hallazgos A y B (ver §2.2) en la tarea de API/replace. Son cambios de código fuera del alcance de T075.
5. Decidir si la muestra de privacidad se persiste (hallazgo funcional de §6).
