# Contratos de datos de Bond

Los modelos viven en `src/bond/core/models.py` (Pydantic v2) y están **congelados** (SPEC sección 4): cambiarlos exige una tarea nueva. Sus JSON Schema están en `docs/schemas/<Modelo>.json`.

## Convenciones

- **Montos:** `Decimal` redondeado a 2 decimales (mitad hacia arriba). Positivo = cargo (sale dinero); negativo = abono. En JSON se escriben como texto (`"219.00"`).
- **Fechas:** ISO 8601. `date` es `YYYY-MM-DD`; `datetime` es `YYYY-MM-DDTHH:MM:SS`.
- **Enums:** heredan de `str`; en JSON viajan como su valor.
- **Diccionarios libres** (`details`, `payload`, `result`, `data`, `seed`): su contenido no se valida ni se redondea. Un `Decimal` guardado ahí regresa como texto después de pasar por JSON.
- **Campos "o null" sin valor por defecto:** hay que pasarlos siempre, aunque sea con `None`.
- Si la columna "Por defecto" está vacía, el campo es obligatorio.

## Transaction (movimiento de un estado de cuenta)

| Campo | Tipo | Por defecto | Significado |
|---|---|---|---|
| `id` | str | | `sha1(fecha\|monto\|descripcion_normalizada\|fuente)[:16]`; usa `Transaction.make_id` |
| `date` | date | | Fecha del movimiento |
| `amount` | Decimal | | Monto; positivo = cargo |
| `currency` | str | `"MXN"` | Moneda ISO |
| `description` | str | | Descripción; **ya tachada** cuando sale de `privacy` |
| `merchant` | str o null | | Comercio canónico: "Netflix", "Spotify", "Telcel" |
| `category` | str o null | | `streaming`, `telecom`, `gym`, `software`, `bank_fee`, `other` |
| `source` | str | | Nombre del archivo de origen |
| `raw_hash` | str | | `sha256` de la línea original; la línea cruda nunca se guarda |

Funciones auxiliares:

- `Transaction.make_id(date, amount, description_norm, source) -> str`: determinista; `219` y `219.00` dan el mismo id.
- `Transaction.hash_raw(line: str) -> str`: `sha256` en hexadecimal (64 caracteres).

Dos cargos idénticos (misma fecha, monto, descripción y fuente) producen el mismo `id`.

## LeakKind (tipo de fuga)

| Valor | Significado |
|---|---|
| `ghost_subscription` | Suscripción fantasma: se paga y probablemente no se usa |
| `price_increase` | Aumento de precio |
| `duplicate_charge` | Cargo duplicado |
| `avoidable_fee` | Comisión evitable |

## Leak (fuga detectada)

| Campo | Tipo | Por defecto | Significado |
|---|---|---|---|
| `id` | str | | Identificador de la fuga |
| `kind` | LeakKind | | Tipo de fuga |
| `merchant` | str | | Comercio |
| `monthly_amount` | Decimal | | Monto mensual |
| `annual_amount` | Decimal | | Monto anual |
| `confidence` | float | | Confianza, de 0 a 1 |
| `evidence` | list[str] | | Ids de `Transaction` que la prueban |
| `summary` | str | | Una frase para el usuario, en español de México |
| `details` | dict | | Datos según el tipo, p. ej. `old_price`, `new_price`, `since` |

## ActionKind (qué hacer con una fuga)

| Valor | Significado |
|---|---|
| `cancel_email` | Enviar correo de baja |
| `claim_email` | Enviar reclamo |
| `replace_with_miniapp` | Reemplazar el servicio por una mini-app |
| `ignore` | No hacer nada |

## Action (acción propuesta o ejecutada)

| Campo | Tipo | Por defecto | Significado |
|---|---|---|---|
| `id` | str | | Identificador de la acción |
| `leak_id` | str | | Fuga que atiende |
| `kind` | ActionKind | | Qué se va a hacer |
| `status` | `proposed`, `confirmed`, `sent`, `failed`, `skipped` | | Estado |
| `rationale` | str | | Por qué el coordinador eligió esta acción |
| `payload` | dict | | Baja o reclamo: `to`, `subject`, `body`, `steps`. Reemplazo: `app_spec_id` |
| `executed_at` | datetime o null | | Cuándo se ejecutó |
| `result` | dict o null | | Resultado, p. ej. `provider`, `message_id` |

## FieldType (tipo de campo de una mini-app)

| Valor | Significado |
|---|---|
| `text` | Texto |
| `number` | Número |
| `money` | Dinero |
| `date` | Fecha |
| `bool` | Sí / no |
| `select` | Una opción de una lista (`options`) |
| `ref` | Referencia a un registro de otra tabla (`ref_table`) |
| `computed` | Calculado con una fórmula (`formula`) |

## Field (campo)

| Campo | Tipo | Por defecto | Significado |
|---|---|---|---|
| `name` | str | | Nombre interno (snake_case) |
| `label` | str | | Etiqueta visible |
| `type` | FieldType | | Tipo |
| `required` | bool | `False` | Si es obligatorio |
| `options` | list[str] o null | `None` | Opciones de un `select` |
| `ref_table` | str o null | `None` | Tabla referida por un `ref` |
| `formula` | str o null | `None` | Expresión sobre campos de la misma fila, p. ej. `qty * unit_price` |

`models.py` no valida las reglas entre campos (snake_case, `ref_table` existente, fórmulas, opciones): eso le toca a `replace.validator`.

## Table (tabla)

| Campo | Tipo | Por defecto | Significado |
|---|---|---|---|
| `name` | str | | Nombre interno |
| `label` | str | | Etiqueta visible |
| `fields` | list[Field] | | Campos |

## ViewKind (tipo de vista)

| Valor | Significado |
|---|---|
| `list` | Lista |
| `form` | Formulario |
| `detail` | Detalle (imprimible) |

## View (vista)

| Campo | Tipo | Por defecto | Significado |
|---|---|---|---|
| `name` | str | | Nombre interno |
| `kind` | ViewKind | | Tipo de vista |
| `table` | str | | Tabla que muestra |
| `columns` | list[str] o null | | Campos a mostrar; `null` deja la elección al renderizador |
| `title` | str | | Título visible |

## MiniAppSpec (especificación de una mini-app)

| Campo | Tipo | Por defecto | Significado |
|---|---|---|---|
| `id` | str | | Identificador de la app |
| `name` | str | | Nombre visible |
| `description` | str | | Descripción |
| `version` | int | | Versión; sube con cada edición |
| `tables` | list[Table] | | Tablas |
| `views` | list[View] | | Vistas |
| `seed` | dict[str, list[dict]] | `{}` | Datos iniciales por nombre de tabla |

## SpecDiff (cambios a una especificación)

Todas las listas son opcionales y vacías por defecto.

| Campo | Tipo | Por defecto | Significado |
|---|---|---|---|
| `add_fields` | list[AddField] | `[]` | Campos a agregar |
| `remove_fields` | list[RemoveField] | `[]` | Campos a quitar (la migración los oculta, no borra datos) |
| `add_tables` | list[Table] | `[]` | Tablas nuevas |
| `rename` | list[Rename] | `[]` | Renombres de campos |
| `change_views` | list[View] | `[]` | Vistas nuevas o modificadas |

### AddField

| Campo | Tipo | Por defecto | Significado |
|---|---|---|---|
| `table` | str | | Tabla donde se agrega |
| `field` | Field | | Campo nuevo |

### RemoveField

| Campo | Tipo | Por defecto | Significado |
|---|---|---|---|
| `table` | str | | Tabla |
| `field_name` | str | | Campo a quitar |

### Rename

| Campo | Tipo | Por defecto | Significado |
|---|---|---|---|
| `table` | str | | Tabla |
| `old` | str | | Nombre actual del campo |
| `new` | str | | Nombre nuevo |

## AgentEvent (evento en vivo de los agentes)

| Campo | Tipo | Por defecto | Significado |
|---|---|---|---|
| `run_id` | str | | Ejecución a la que pertenece |
| `ts` | datetime | | Momento del evento |
| `agent` | `coordinator`, `auditor`, `negotiator`, `builder`, `privacy` | | Quién lo emite |
| `type` | `started`, `tool_call`, `tool_result`, `decision`, `finished`, `error` | | Qué pasó |
| `message` | str | | Mensaje para mostrar |
| `data` | dict | `{}` | Datos adicionales |

## Report (reporte de una ejecución)

| Campo | Tipo | Por defecto | Significado |
|---|---|---|---|
| `run_id` | str | | Ejecución |
| `period_start` | date | | Inicio del periodo analizado |
| `period_end` | date | | Fin del periodo analizado |
| `leaks` | list[Leak] | | Fugas detectadas |
| `total_monthly` | Decimal | | Ahorro mensual total |
| `total_annual` | Decimal | | Ahorro anual total |
| `transactions_count` | int | | Movimientos analizados |
