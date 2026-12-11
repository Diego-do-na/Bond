# bond-host

API en la nube que aloja las mini-apps publicadas por Bond. Reutiliza `bond.replace` (motor, CRUD, vistas, edición) como librería; no usa ingest ni privacy. Código: `host/app.py` (FastAPI) y `host/db.py` (registro de apps).

## Variables

| Variable          | Default                      | Para qué                                                                 |
|-------------------|------------------------------|--------------------------------------------------------------------------|
| `DATABASE_URL`    | `sqlite:///./bond_host.db`   | Base donde viven `host_apps` y las tablas `app_{id}_{tabla}`. Postgres en producción. |
| `BOND_HOST_TOKEN` | (vacía)                      | Token de servicio que bond-core manda en `X-Bond-Token`. **Vacía = nadie puede publicar.** Secreto. |
| `PUBLIC_URL`      | `http://localhost:8001`      | Base de las URLs que se devuelven: `{PUBLIC_URL}/a/{id}`.               |
| `ANTHROPIC_API_KEY` | (vacía)                    | Opcional. Con clave, `/edit` entiende frases libres; sin ella usa las reglas de modo dry. |

En bond-core, `BOND_HOST_URL` debe apuntar a `PUBLIC_URL` y `BOND_HOST_TOKEN` debe ser el mismo valor.

## Correr local

```bash
make install
BOND_HOST_TOKEN=un-token-local uvicorn host.app:app --port 8001
```

En Windows (PowerShell):

```powershell
$env:BOND_HOST_TOKEN = "un-token-local"; .venv\Scripts\uvicorn.exe host.app:app --port 8001
```

Si existe `host/web/dist` (build del runtime React), se sirve en `/` y en `/a/{id}` (cualquier ruta bajo `/a/` regresa `index.html`); `/assets/*` y los archivos sueltos de `dist` se sirven tal cual.

## Desplegar

Contenedor (`host/Dockerfile`), Render (`host/render.yaml`) y Fly (`host/fly.toml`) con Postgres: pasos exactos, cómo obtener la URL pública y cómo conectar bond-core en [host/deploy.md](../host/deploy.md).

## Endpoints

Errores siempre `{"error": {"code", "message"}}`; los errores de validación de filas agregan `fields: [{"field", "message"}]`. Los mensajes no repiten los valores enviados. CORS abierto (`*`) solo para `GET`.

| Método | Ruta | Token | Qué hace |
|--------|------|-------|----------|
| GET | `/health` | no | `{"status": "ok"}` |
| POST | `/apps` | **sí** | Body `{"spec": MiniAppSpec, "seed": {tabla: [filas]}}` (sin `seed` usa `spec.seed`). Valida, materializa, carga el seed solo si la app no tiene datos y guarda la versión. `201 {"id", "app_id", "version", "url"}`. Si la app ya existe se publica como versión siguiente, sin borrar datos. |
| GET | `/apps/{id}/spec` | no | Spec vigente (última versión). |
| GET | `/apps/{id}/nav` | no | `views.nav(spec)`: menú principal. |
| GET | `/apps/{id}/views/{vista}` | no | `views.resolve_view(spec, vista)`: ViewConfig para el runtime (contrato en el docstring de `bond/replace/views.py`). |
| POST | `/apps/{id}/edit` | no | Body `{"instruction"}`. `nl_edit.propose_diff` → `apply_diff` → `migrate.apply_migration`; guarda la nueva versión. `{"spec", "url", "version", "reason_es"}`. Si no entiende: `422 not_understood` con la razón. |
| GET | `/apps/{id}/{tabla}?q=&limit=100&offset=0` | no | `{"rows", "total", "limit", "offset"}`; `q` busca en campos de texto. |
| POST | `/apps/{id}/{tabla}` | no | Crea una fila; `201` con la fila (campos calculados incluidos). |
| GET | `/apps/{id}/{tabla}/{row_id}` | no | Una fila. |
| PUT | `/apps/{id}/{tabla}/{row_id}` | no | Actualización parcial; regresa la fila. |
| DELETE | `/apps/{id}/{tabla}/{row_id}` | no | `204`. `422` si otras filas la usan. |

Códigos de error: `unauthorized` (401), `not_found` (404), `method_not_allowed` (405), `validation_error`, `invalid_spec`, `invalid_seed`, `not_understood` (422), `internal_server_error` (500).

Formato de filas (de `bond.replace.crud`): dinero y calculados como texto con 2 decimales (`"6729.74"`), fechas ISO, ids y refs como enteros.

## Notas

- El id de la app (`[a-z][a-z0-9_]{0,59}`) es parte de los nombres de tabla SQL; bond-core lo genera (`cotizaciones_3f9a1c`).
- `spec`, `views`, `nav` y `edit` están reservados: una tabla con ese nombre no se puede leer ni crear por la ruta genérica.
- Solo publicar requiere token. CRUD y edición son abiertos para quien tenga la URL (el id lleva un sufijo aleatorio). Para algo más que la demo, agregar un token por app.
- `host_apps(id, version, spec_json, created_at)` guarda todas las versiones; la vigente es la mayor.
