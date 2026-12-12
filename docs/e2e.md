# Prueba de punta a punta del core (`tests/test_e2e_core.py`)

Recorre el flujo completo de Bond dentro del proceso con `TestClient`, en modo
`dry`: sin red, sin claves y con SQLite en `tmp_path`.

```bash
.venv/bin/pytest tests/test_e2e_core.py -q          # solo el e2e
.venv/bin/pytest tests/test_e2e_core.py -q -s       # además imprime los tiempos
.venv/bin/pytest -m e2e -q                          # todo lo marcado e2e
```

## Entorno que fija el fixture

| Variable | Valor | Por qué |
|---|---|---|
| `ANTHROPIC_API_KEY`, `BOND_HOST_URL`, `BOND_HOST_TOKEN`, `BOND_SECRET`, `EMAIL_ALLOWLIST` | sin definir | modo dry, runtime local y lista blanca vacía (en dry se permite todo) |
| `EMAIL_PROVIDER` | `dry` | los correos se escriben en `outbox/*.eml` |
| `BOND_DB_URL` | `sqlite:///<tmp>/bond.db` | base de datos en archivo, compartida con el runtime local `/a/{id}` |
| `OLLAMA_URL` | `http://127.0.0.1:9` | puerto cerrado: falla de inmediato, nunca sale a la red |

El cwd es `tmp_path`, así que `outbox/` no ensucia el repositorio.

## Secuencia

1. `POST /runs {"demo": true}` → `202 {run_id}`. Copia `data/synthetic/*.csv` y
   corre `agents.runs.execute_run` en segundo plano.
2. Poll a `GET /runs/{id}` cada 0.1 s hasta `done`/`failed`, con un límite de 30 s.
3. `GET /runs/{id}/report` → cada fuga de `data/synthetic/expected.json`
   aparece con su `kind` y su comercio. Las comisiones se comparan por `fee_type`,
   porque su comercio es `Comisión bancaria: <etiqueta>`. Además, `expected.json`
   usa nombres en inglés (`account_maintenance`, `annual_fee`) y `leaks.fees` usa
   nombres en español (`manejo_de_cuenta`, `anualidad`); la prueba los traduce.
   Las suscripciones fantasma también se comparan por monto mensual.
4. `GET /runs/{id}/actions` → al menos un `cancel_email` y un `claim_email`,
   todas las acciones en `proposed` y con `confirm_token`.
5. Segundo run: `POST /runs` multipart con los mismos `data/synthetic/*.csv` y un
   perfil ficticio (`name`, `email`, `last4`), poll hasta `done`. Después,
   `POST /actions/{id}/confirm {token}` sobre una de sus cancelaciones → `sent`, y
   queda un `.eml` en `outbox/`. Hace falta este segundo run porque el demo corre con
   un `UserProfile` vacío y todos los `email_contact` de `data/cancel_steps.yaml`
   están vacíos. Así, una cancelación del demo no tiene destinatario y trae
   `missing_fields`, y al confirmarla queda en `failed`.
6. `POST /apps/propose` → `spec_id`. Luego `POST /apps/{spec_id}/publish` →
   `{url: http://localhost:8000/a/{spec_id}, mode: local, version: 1}`.
7. `GET /a/{spec_id}/spec` → `200` con el spec.
8. `POST /apps/{spec_id}/edit {"instruction": "agrega campo descuento a <tabla>"}`
   → `version: 2`. El runtime local también sirve la versión 2.

## Hueco conocido: no hay SaaS reemplazable en los datos sintéticos

Ninguna suscripción de `data/synthetic/` (Sports World, Netflix, Spotify, Disney+,
HBO Max, Canva, Microsoft 365) está en las familias de `replace.evaluator.FAMILIES`
(Alegra, Calendly, Bind, Zoho, HubSpot, Jotform…). Por eso la política nunca
propone `replace_with_miniapp` en el run demo.

- `test_demo_run_proposes_miniapp` deja esto registrado como `xfail` no estricto.
  Pasará a `XPASS` cuando los datos incluyan, por ejemplo, Alegra.
- `test_demo_run_end_to_end` usa la acción `replace_with_miniapp` del run si existe.
  Si no existe, agrega al mismo run una fuga de software reemplazable (Alegra) y
  sigue con propose → publish → runtime → edit.
- Arreglo pendiente, fuera del alcance de T071: agregar un cargo mensual de un SaaS
  reemplazable en `scripts/gen_synthetic.py` y regenerar `data/synthetic/` y
  `expected.json`.

## Tiempos medidos

El agente de T071 no pudo ejecutar pytest: el entorno de trabajo pedía aprobación
para cada comando de pytest o venv. La única medición real viene del verificador
de Cauce (intento 1, 2026-12-11): el archivo completo tardó **3.61 s**
(`1 failed, 1 xfailed`). Ese intento falló en el paso 3, por los nombres de
`fee_type`, pero el run demo y el xfail sí corrieron completos: cada run tarda
pocos segundos, muy por debajo del límite de 30 s.

Para medir cada paso, corre la prueba con `-s`. La última línea imprime
`e2e timings (s), family=...: run=..., report+actions=..., actions+apps=..., total=...`.
`actions+apps` incluye el segundo run (con perfil), la confirmación y
propose/publish/edit.

| Paso | Tiempo (s) |
|---|---|
| archivo completo, intento 1 (falló en el paso 3) | 3.61 |
| run demo hasta `done` | pendiente (`-s`) |
| reporte + acciones | pendiente (`-s`) |
| segundo run + confirmar + propose/publish/edit | pendiente (`-s`) |
| total del archivo, en verde | pendiente; objetivo < 60 |

## E2E v2: bandeja a respuesta del Consultor

`tests/test_e2e_v2.py` recorre el flujo v2 completo con `TestClient`, en modo
`dry` y sin red:

1. `POST /v2/demo/reset` siembra cinco meses de historial sintético y prepara
   noviembre en un directorio de drop temporal.
2. Copia `2026-11.csv` a `BOND_WATCH_DIR`, espera a que el watcher cree una
   corrida `done` y comprueba la bandeja procesada, el cambio de Inicio, una
   fuga nueva y su propuesta.
3. Pregunta «¿cuánto gasté en comida este trimestre?» y «¿y el trimestre
   pasado?» en la misma conversación. Verifica los importes contra
   `/v2/money/summary` para 2026-Q4 y 2026-Q3, y fija la primera consulta como
   widget.
4. Crea un agente desde texto, prueba el historial con backtest y lo activa.
   Activa el modo avión, llama `resumen_dinero` del servidor MCP en proceso,
   compara sus gastos con Dinero y finalmente borra los datos con
   `DELETE /v2/data?confirm=BORRAR`.

El fixture usa SQLite bajo `tmp_path`, `EMAIL_PROVIDER=dry`, borra las claves,
apunta Ollama a `http://127.0.0.1:9` para fallar rápido y cierra el runtime
local al terminar. El flujo completo debe tardar menos de 20 segundos; la
espera del watcher tiene un límite propio de 14 segundos.

```bash
pytest tests/test_e2e_v2.py -q
pytest tests/test_e2e_v2.py -q -s  # imprime el tiempo total
```
