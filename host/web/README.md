# Bond mini-app runtime

Runtime React responsivo que lee la especificación de una mini-app de `bond-host`. La interfaz está en español y funciona en móvil y escritorio.

## Rutas

El router usa el hash para que el servidor pueda entregar el mismo `index.html` para todas las vistas:

- `#/apps/{id}/{view}` — abre una vista definida en la especificación.
- Ejemplo: `#/apps/cotizador/cotizaciones_list`.

Vite publica assets en `/` de forma predeterminada. Configura `VITE_BASE_PATH` al compilar si el runtime se monta bajo una ruta como `/a/{id}/`. El cliente usa el origen de la URL actual para las llamadas a `/apps/...`; `VITE_API_BASE_URL` permite indicar un origen de API distinto.

## Contrato de vistas

Cada `ViewConfig` de `MiniAppSpec.views` declara `name`, `kind` (`list`, `form` o `detail`), `table`, `columns` y `title`. El nombre en la ruta debe coincidir con `name`. Las vistas de lista cargan las filas de su tabla y muestran las columnas indicadas; si `columns` es `null`, se usan los campos de la tabla. El contrato completo y el spec de ejemplo están en [docs/miniapps.md](../../docs/miniapps.md).

## API

El cliente en `src/api.ts` llama `GET /apps/{id}/spec`, operaciones CRUD en `/apps/{id}/{table}[/{row_id}]` y `POST /apps/{id}/edit` con `{ "instruction": "..." }`. Los errores del host usan `{"error":{"code","message"}}`.

## Desarrollo

```sh
npm install
npm run dev
npm run build
npm test -- --run
```
