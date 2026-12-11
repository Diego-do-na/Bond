# Bond mini-app runtime

Runtime React responsivo que lee la especificación de una mini-app de `bond-host`. La interfaz está en español y funciona en móvil y escritorio.

## Rutas

El router usa el hash para que el servidor pueda entregar el mismo `index.html` para todas las vistas:

- `#/apps/{id}/{view}` — abre una vista definida en la especificación.
- `#/apps/{id}/{view}/{rowId}` — abre el detalle de una fila o el formulario en modo edición.
- Ejemplo: `#/apps/cotizador/cotizaciones_list`.

Vite publica assets en `/` de forma predeterminada. Configura `VITE_BASE_PATH` al compilar si el runtime se monta bajo una ruta como `/a/{id}/`. El cliente usa el origen de la URL actual para las llamadas a `/apps/...`; `VITE_API_BASE_URL` permite indicar un origen de API distinto.

## Contrato de vistas

Cada `ViewConfig` de `MiniAppSpec.views` declara `name`, `kind` (`list`, `form` o `detail`), `table`, `columns` y `title`. El nombre en la ruta debe coincidir con `name`. Las vistas de lista cargan las filas de su tabla y muestran las columnas indicadas; si `columns` es `null`, se usan los campos de la tabla. El contrato completo y el spec de ejemplo están en [docs/miniapps.md](../../docs/miniapps.md).

## Flujo completo

1. **Barra de navegación** (`src/components/Nav.tsx`): muestra el nombre de la app y un enlace por cada vista `list` cuya tabla existe, en el orden del spec (igual que `GET /apps/{id}/nav`). La vista abierta queda marcada con `aria-current="page"`; un formulario o detalle marca la lista de su tabla.
2. **Lista** (`src/views/ListView.tsx`): tabla en escritorio y tarjetas en móvil (menos de 640 px, el mismo DOM cambia con CSS). Los valores se formatean por tipo con `src/format.ts`: `money` como `$1,624.00` (Intl es-MX, MXN), `date` como `dd/mm/aaaa`, `bool` como ✓/—, `ref` con la etiqueta de la fila referida y los `computed` hechos con montos también como dinero. El buscador espera 300 ms y pide `GET /apps/{id}/{tabla}?q=…`. **Nuevo** abre la primera vista `form` de la tabla; un clic en la fila abre la vista `detail` (`#/apps/{id}/{detalle}/{rowId}`) o, si la tabla no tiene detalle, el formulario en modo edición.
3. **Formulario** (`src/views/FormView.tsx`): alta y edición con subformulario de tablas hijas (ver T047). `#/apps/{id}/{form}` crea; `#/apps/{id}/{form}/{rowId}` edita.
4. **Detalle** (`src/views/DetailView.tsx`): secciones campo/valor, una tabla por cada tabla hija (por ejemplo, las partidas de una cotización) y los totales calculados por el host. **Imprimir** llama `window.print()`; `src/print.css` oculta todo lo que no sea el detalle (`.print-root`) y los elementos `.no-print` (navegación, caja de edición y botones), así que la hoja sólo lleva la cotización. **Editar** abre el formulario con la fila; **Volver** regresa a la lista.
5. **Caja de edición** (`src/components/EditBox.tsx`): campo “Pide un cambio…”. Envía `POST /apps/{id}/edit` con `{ "instruction": "…" }`, muestra “Aplicando…”, vuelve a leer el spec con `GET /apps/{id}/spec` y muestra “Listo: versión N”. Quien la usa recibe el spec nuevo en `onApplied(spec)` y vuelve a pintar la vista; por ejemplo, “agrega campo descuento” hace que el formulario muestre el campo Descuento. Si el host no entiende el cambio, se muestra su `error.message`.

Rutas con fila: `#/apps/{id}/{vista}/{rowId}`. Los ayudantes `viewHref(appId, vista, rowId?)`, `parseAppHash(hash)` y `findView(spec, tabla, tipo)` están en `src/components/Nav.tsx`.

## API

El cliente en `src/api.ts` llama `GET /apps/{id}/spec`, operaciones CRUD en `/apps/{id}/{table}[/{row_id}]` y `POST /apps/{id}/edit` con `{ "instruction": "..." }`. Los errores del host usan `{"error":{"code","message"}}`.

## Desarrollo

```sh
npm install
npm run dev
npm run build
npm test -- --run
```
