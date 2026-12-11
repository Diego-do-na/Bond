# API de Bond

La API de `bond-core` corre localmente en `http://localhost:8000`. La forma más
sencilla de iniciar API y web es `make demo`; alternativamente, con el entorno
instalado, ejecuta `python -m bond.api`. FastAPI inicializa la base al arrancar
y permite CORS desde `http://localhost:5173`.

Los 11 métodos y rutas de la tabla son el conjunto de rutas publicadas por
`/openapi.json`. `{run_id}`, `{action_id}` y `{spec_id}` son segmentos de ruta,
no valores literales. Hay ejemplos ejecutables en [bond.http](bond.http).

## Rutas de OpenAPI

| Método | Ruta | Entrada | Respuesta de éxito |
|---|---|---|---|
| `GET` | `/health` | — | `200`: estado, modo del LLM y disponibilidad de Ollama |
| `POST` | `/runs` | JSON `{"demo": true}` o multipart con `files[]` y datos opcionales | `202 {"run_id": "…"}` |
| `GET` | `/runs/{run_id}` | — | `200`: estado, periodo, conteos de privacidad y costo |
| `GET` | `/runs/{run_id}/events` | `Accept: text/event-stream` | `200`: eventos SSE, termina con `done` |
| `GET` | `/runs/{run_id}/privacy/sample` | — | `200 {"sample": [...]}`: hasta tres pares seguros |
| `GET` | `/runs/{run_id}/report` | — | `200`: `Report` con fugas y totales |
| `GET` | `/runs/{run_id}/actions` | — | `200`: acciones propuestas con `confirm_token` |
| `POST` | `/actions/{action_id}/confirm` | JSON `{"token": "…"}` | `200`: acción actualizada; puede ser `failed` sin que la respuesta sea HTTP error |
| `POST` | `/apps/propose` | JSON `{"run_id", "leak_id", "business_context"?}` | `200`: `spec_id`, `spec`, `family`, `reason_es` |
| `POST` | `/apps/{spec_id}/publish` | JSON opcional `{"run_id": "…"}` | `200`: URL, app, versión y modo |
| `POST` | `/apps/{spec_id}/edit` | JSON `{"instruction": "…"}` | `200`: spec editada, URL, versión y razón |

`POST /runs` admite entre 1 y 12 archivos CSV/PDF, hasta 10 MiB cada uno.
Para una corrida cargada a mano, `files[]` es el nombre del campo multipart.
El cuerpo JSON solo sirve para solicitar el corpus de demo.

## Ejemplos y respuestas observadas en modo `dry`

Los cuerpos siguientes son ejemplos capturados con `TestClient` contra
`create_app()`, sin clave de Claude y con una base temporal. Los IDs varían en
cada corrida. El corpus incluido contiene 147 movimientos ficticios. El
endpoint de eventos transmite SSE, no JSON.

### Salud

```http
GET /health
```

```json
{"status":"ok","mode":"dry","ollama":false}
```

### Iniciar el corpus de demo

```http
POST /runs
Content-Type: application/json

{"demo":true}
```

```http
HTTP/1.1 202 Accepted
Content-Type: application/json

{"run_id":"c966bcd85379474a9bfe4d702f32e4ae"}
```

### Estado y muestra de privacidad

```http
GET /runs/dcfc9a9409954da8bf646f93bca77693
```

```json
{
  "status": "done",
  "period_start": "2026-06-01",
  "period_end": "2026-11-30",
  "transactions_count": 147,
  "privacy_counts": {"[CLABE]": 1, "[TARJETA]": 1, "[EMAIL]": 1, "[TEL]": 1, "[RFC]": 1},
  "llm_used": false,
  "cost": {
    "by_agent": {
      "system": {"calls": 11, "input_tokens": 0, "output_tokens": 0, "cached_tokens": 0, "total_tokens": 0, "estimated_usd": 0.0},
      "builder": {"calls": 1, "input_tokens": 0, "output_tokens": 0, "cached_tokens": 0, "total_tokens": 0, "estimated_usd": 0.0}
    },
    "total_tokens": 0,
    "estimated_usd": 0.0
  }
}
```

```http
GET /runs/dcfc9a9409954da8bf646f93bca77693/privacy/sample
```

```json
{"sample":[]}
```

La muestra puede estar vacía si esa corrida no guardó pares de muestra; nunca
debe interpretarse como texto crudo.

### Ejemplos con curl

```bash
# Salud
curl --silent --show-error http://localhost:8000/health

# Solicitar los CSV ficticios; copia run_id de la respuesta.
curl --silent --show-error \
  -H 'Content-Type: application/json' \
  -d '{"demo":true}' \
  http://localhost:8000/runs

# Cargar un CSV propio en vez del corpus demo.
curl --silent --show-error \
  -F 'files[]=@./estado.csv' \
  -F 'name=Persona de prueba' \
  -F 'email=prueba@example.test' \
  http://localhost:8000/runs

# Sustituye RUN_ID por el identificador de la respuesta anterior.
curl --silent --show-error \
  http://localhost:8000/runs/RUN_ID/report

# SSE: -N desactiva el buffering de curl mientras llegan eventos.
curl --silent --show-error -N \
  -H 'Accept: text/event-stream' \
  http://localhost:8000/runs/RUN_ID/events
```

Para confirmar una acción, primero copia el `id` y `confirm_token` de
`GET /runs/{run_id}/actions`; nunca publiques ese token:

```bash
curl --silent --show-error \
  -H 'Content-Type: application/json' \
  -d '{"token":"TOKEN_COPIADO_DE_LA_RESPUESTA"}' \
  http://localhost:8000/actions/ACTION_ID/confirm
```

### Eventos SSE

```http
GET /runs/dcfc9a9409954da8bf646f93bca77693/events
Accept: text/event-stream
```

Extracto observado (el stream completo incluye los demás agentes y termina en
`done`):

```text
event: started
data: {"run_id":"dcfc9a9409954da8bf646f93bca77693","ts":"2026-12-11T06:43:25.423968Z","agent":"privacy","type":"started","message":"Privacidad inició el tachado de 147 movimientos","data":{"transactions_count":147}}
```

### Reporte

```http
GET /runs/dcfc9a9409954da8bf646f93bca77693/report
```

Extracto real del JSON; se conserva la primera fuga de la respuesta y se omiten
las demás entradas de `leaks`:

```json
{
  "run_id": "dcfc9a9409954da8bf646f93bca77693",
  "period_start": "2026-06-01",
  "period_end": "2026-11-30",
  "leaks": [{
    "id": "7cb1903ededd",
    "kind": "ghost_subscription",
    "merchant": "Sports World",
    "monthly_amount": "1099.00",
    "annual_amount": "13188.00",
    "confidence": 0.7,
    "evidence": ["e0cd854462a7289f", "421d3e550610cd88", "3aec4d66d4fd765b", "260dedd32726c874", "48436e98fff4c2cd", "cefe731897d8ea4c"],
    "summary": "Pagas $1,099.00 al mes por Sports World desde hace 6 meses",
    "details": {"months": 6, "same_category": [], "category": "gym"}
  }],
  "total_monthly": "2824.33",
  "total_annual": "28402.96",
  "transactions_count": 147
}
```

### Acciones y confirmación

```http
GET /runs/dcfc9a9409954da8bf646f93bca77693/actions
```

Cada acción incluye un token efímero para que la UI lo envíe solo después del
clic de confirmación. Extracto de un objeto real:

```json
{
  "id": "act_a036951658cdcc08",
  "leak_id": "7cb1903ededd",
  "kind": "cancel_email",
  "status": "proposed",
  "rationale": "La categoría es gym, la confianza es 0.70 y la categoría no es software y el servicio es sin evaluación de reemplazo; se propone cancelar el gasto anual de 13188.00 MXN.",
  "payload": {"to": "", "to_is_user": true, "subject": "Solicitud de cancelación de suscripción - Sports World"},
  "executed_at": null,
  "result": null,
  "confirm_token": "<token devuelto por la API>"
}
```

```http
POST /actions/act_a036951658cdcc08/confirm
Content-Type: application/json

{"token":"<token devuelto por GET /runs/{run_id}/actions>"}
```

En la prueba real, el endpoint respondió `200` con `status: "failed"` y
`result.missing_fields` con `user_name`, `last4` y `email`: el usuario de esa
corrida de demo no había proporcionado esos datos. Un fallo de envío de la
acción se representa en el objeto `Action`, no como error HTTP.

Extracto de esa respuesta real:

```json
{
  "id": "act_a036951658cdcc08",
  "status": "failed",
  "result": {
    "ok": false,
    "error": "Faltan datos para enviar el correo: user_name, last4, email.",
    "missing_fields": ["user_name", "last4", "email"]
  }
}
```

### Proponer, publicar y editar una mini-app

```http
POST /apps/propose
Content-Type: application/json

{"run_id":"dcfc9a9409954da8bf646f93bca77693","leak_id":"16926b298de9"}
```

La solicitud de prueba para Canva respondió `422`:

```json
{"error":{"code":"not_replaceable","message":"No pudimos confirmar que este servicio se pueda reemplazar."}}
```

La familia se valida con reglas; en modo `dry` un SaaS fuera de las familias
reconocidas no se considera reemplazable. Para probar publicación y edición sin proveedor remoto,
se guardó previamente el ejemplo `COTIZADOR` del módulo
`bond.replace.examples.cotizador` en el almacenamiento temporal y se llamó a la
API:

```http
POST /apps/cotizador/publish
Content-Type: application/json

{"run_id":"dcfc9a9409954da8bf646f93bca77693"}
```

```json
{"url":"http://localhost:8000/a/cotizador","app_id":"cotizador","version":1,"mode":"local"}
```

```http
POST /apps/cotizador/edit
Content-Type: application/json

{"instruction":"agrega campo descuento"}
```

Extracto real de la respuesta:

```json
{
  "url": "http://localhost:8000/a/cotizador",
  "version": 2,
  "reason_es": "Agregar el campo Descuento (money) a Clientes.",
  "spec": {"id": "cotizador", "version": 2}
}
```

El endpoint devuelve el objeto `spec` completo; el extracto de arriba muestra
solo los campos relevantes.

## Errores

El formato común es `{"error":{"code":"…","message":"…"}}`. Los mensajes están
en español; los errores internos no incluyen excepciones ni trazas.

| Ruta | HTTP | Código | Cuándo |
|---|---:|---|---|
| Todas | `422` | `validation_error` | Cuerpo o campos inválidos; algunas rutas responden códigos específicos abajo |
| Todas | `500` | `internal_server_error` | Error no manejado |
| `POST /runs` | `422` | `validation_error` | Tipo de contenido, cantidad, tamaño o extensión no válidos; no hay corpus demo |
| `GET /runs/{run_id}`, `/events`, `/privacy/sample`, `/actions` | `404` | `not_found` | Corrida inexistente |
| `GET /runs/{run_id}/report` | `404` `409` | `not_found` `run_not_finished` | Corrida inexistente o aún no terminada (incluye fallida) |
| `GET /runs/{run_id}/actions` | `503` | `misconfigured` | Falta `BOND_SECRET` para generar tokens |
| `POST /actions/{action_id}/confirm` | `403` `404` `409` `503` | `invalid_token`, `not_found`, `not_confirmable`, `misconfigured` | Token inválido, acción inexistente, estado no confirmable o proveedor mal configurado |
| `POST /apps/propose` | `404` `422` `502` | `not_found`, `validation_error` / `not_replaceable`, `builder_failed` | Fuga inexistente, cuerpo inválido, familia no elegible o falla del Constructor |
| `POST /apps/{spec_id}/publish` | `404` `502` | `not_found`, `publish_failed` | Spec inexistente o fallo al publicar |
| `POST /apps/{spec_id}/edit` | `404` `422` `502` | `not_found`, `validation_error` / `not_understood` / `invalid_spec`, `edit_failed` | Spec inexistente, instrucción o spec inválida, o falla del host |

Las rutas de runtime local están excluidas del esquema OpenAPI:

- `GET /a/{app_id}` sirve la página React (o una nota para compilarla).
- `GET /assets/{name}` sirve un archivo del runtime compilado.
- `POST /a/{app_id}/edit` recibe `{"instruction": "…"}` y edita la spec local.
- `GET|POST|PUT|DELETE /a/{app_id}/{rest:path}` reenvía CRUD al motor local de
  `bond-host` bajo `/apps/{app_id}/{rest}`.

La [guía del host](host.md) describe el contrato de datos que usa ese runtime.
