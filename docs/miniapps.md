# Mini-apps

## Plantillas v2 (`bond.replace.templates`)

Catálogo disponible en `GET /v2/apps/templates` y creable con `POST /v2/apps/from-template` (`{"family": "...", "name": null}`). Cada plantilla devuelve un `MiniAppSpec` válido para `bond.replace.validator` y se publica automáticamente en el runtime local (`/a/{id}`):

| Familia | Módulo | Tablas | Semilla |
|---|---|---|---|
| `cotizador` | `bond.replace.examples.cotizador` | `clientes`, `productos`, `cotizaciones`, `partidas` | Datos sintéticos de cotizaciones con subtotal, IVA (16 %) y total |
| `inventario` | `bond.replace.templates.inventario` | `productos`, `movimientos` | Productos y movimientos de entrada/salida con existencia y valor calculados |
| `agenda` | `bond.replace.templates.agenda_citas` | `citas`, `clientes`, `servicios` | Clientes, catálogo de servicios y citas con estado y recordatorio |
| `gastos_compartidos` | `bond.replace.templates.gastos_compartidos` | `gastos`, `participantes` | Gastos compartidos con monto por persona y total pagado por participante |
| `suscripciones` | `bond.replace.templates.suscripciones_familia` | `suscripciones`, `miembros` | Servicios familiares con costo anual calculado y gasto por miembro |
| `presupuesto` | `bond.replace.templates.presupuesto` | `categorias` | Una fila por categoría de gasto sembrada con el gasto real del último mes del workspace, meta mensual editable y `disponible = meta - gasto_mes` |

Si el workspace aún no tiene movimientos, `presupuesto` siembra las 12 categorías de gasto en `$0.00` para que la app sea utilizable desde el primer día.

## Comparativa honesta (`bond.replace.compare`)

`GET /v2/apps/compare/{family}` devuelve el SaaS de referencia, su costo anual, el costo de la mini-app local (`$0.00`) y las listas honestas `covers` (qué sí resuelve la mini-app) y `missing` (qué no cubre, por ejemplo el cotizador no timbra CFDI ni hace conciliación bancaria).

Cuando el usuario tiene una fuga activa en el workspace que coincide con la familia (p. ej. Alegra para `cotizador`), la comparativa usa el nombre del servicio y el costo anual real detectado en sus estados de cuenta.

## Versiones y diff (`bond.product.app_versions`)

Las versiones se leen directamente de `app_specs` (`(id, version)`):

- `GET /v2/apps`: lista las mini-apps guardadas (versión más reciente de cada una) como `AppCard`.
- `GET /v2/apps/{app_id}/versions`: historial ascendente con autor (`builder` en v1, `user` en ediciones posteriores) y resumen del cambio entre versiones consecutivas.
- `GET /v2/apps/{app_id}/diff?from=&to=`: diff unificado (`difflib.unified_diff`) sobre el JSON canónico con llaves ordenadas (`sort_keys=True`). Sin `from`/`to`, compara las dos últimas versiones.
- La edición en lenguaje natural sigue pasando por v1 `POST /apps/{spec_id}/edit`, que crea la siguiente versión y migra las tablas locales.

## Ejemplo: cotizador

Spec de referencia (`bond.replace.examples.cotizador.COTIZADOR`). `get_example(family)` devuelve una copia:
el cotizador para `cotizaciones` y versiones mínimas de una tabla para `agenda`, `inventario`, `crm` y `formularios`.

- Los campos `ref` guardan el `id` de la fila a la que apuntan.
- Los campos `computed` no se guardan: se calculan al leer, primero el importe de cada partida y luego `subtotal`, `iva` y `total`.
- Los importes y cantidades del seed van como texto para no perder precisión.
- El JSON omite los valores por defecto (por ejemplo, `required: false`).

```json
{
  "id": "cotizador",
  "name": "Cotizador",
  "description": "Crea cotizaciones con tus clientes y productos; calcula subtotal, IVA y total.",
  "version": 1,
  "tables": [
    {
      "name": "clientes",
      "label": "Clientes",
      "fields": [
        {
          "name": "nombre",
          "label": "Nombre",
          "type": "text",
          "required": true
        },
        {
          "name": "correo",
          "label": "Correo",
          "type": "text"
        },
        {
          "name": "telefono",
          "label": "Teléfono",
          "type": "text"
        }
      ]
    },
    {
      "name": "productos",
      "label": "Productos",
      "fields": [
        {
          "name": "nombre",
          "label": "Nombre",
          "type": "text",
          "required": true
        },
        {
          "name": "precio",
          "label": "Precio",
          "type": "money",
          "required": true
        },
        {
          "name": "unidad",
          "label": "Unidad",
          "type": "select",
          "required": true,
          "options": [
            "pza",
            "hr",
            "kg",
            "srv"
          ]
        }
      ]
    },
    {
      "name": "cotizaciones",
      "label": "Cotizaciones",
      "fields": [
        {
          "name": "cliente",
          "label": "Cliente",
          "type": "ref",
          "required": true,
          "ref_table": "clientes"
        },
        {
          "name": "fecha",
          "label": "Fecha",
          "type": "date",
          "required": true
        },
        {
          "name": "notas",
          "label": "Notas",
          "type": "text"
        },
        {
          "name": "subtotal",
          "label": "Subtotal",
          "type": "computed",
          "formula": "sum(partidas.total)"
        },
        {
          "name": "iva",
          "label": "IVA (16 %)",
          "type": "computed",
          "formula": "round(subtotal*0.16,2)"
        },
        {
          "name": "total",
          "label": "Total",
          "type": "computed",
          "formula": "subtotal+iva"
        },
        {
          "name": "estado",
          "label": "Estado",
          "type": "select",
          "required": true,
          "options": [
            "borrador",
            "enviada",
            "aceptada"
          ]
        }
      ]
    },
    {
      "name": "partidas",
      "label": "Partidas",
      "fields": [
        {
          "name": "cotizacion",
          "label": "Cotización",
          "type": "ref",
          "required": true,
          "ref_table": "cotizaciones"
        },
        {
          "name": "producto",
          "label": "Producto",
          "type": "ref",
          "required": true,
          "ref_table": "productos"
        },
        {
          "name": "cantidad",
          "label": "Cantidad",
          "type": "number",
          "required": true
        },
        {
          "name": "precio_unitario",
          "label": "Precio unitario",
          "type": "money",
          "required": true
        },
        {
          "name": "total",
          "label": "Importe",
          "type": "computed",
          "formula": "cantidad*precio_unitario"
        }
      ]
    }
  ],
  "views": [
    {
      "name": "cotizaciones_list",
      "kind": "list",
      "table": "cotizaciones",
      "columns": [
        "cliente",
        "fecha",
        "total",
        "estado"
      ],
      "title": "Cotizaciones"
    },
    {
      "name": "cotizaciones_form",
      "kind": "form",
      "table": "cotizaciones",
      "columns": [
        "cliente",
        "fecha",
        "notas",
        "estado"
      ],
      "title": "Nueva cotización"
    },
    {
      "name": "cotizaciones_detail",
      "kind": "detail",
      "table": "cotizaciones",
      "columns": null,
      "title": "Detalle de cotización"
    },
    {
      "name": "clientes_list",
      "kind": "list",
      "table": "clientes",
      "columns": null,
      "title": "Clientes"
    },
    {
      "name": "clientes_form",
      "kind": "form",
      "table": "clientes",
      "columns": null,
      "title": "Nuevo cliente"
    },
    {
      "name": "productos_list",
      "kind": "list",
      "table": "productos",
      "columns": null,
      "title": "Productos"
    },
    {
      "name": "productos_form",
      "kind": "form",
      "table": "productos",
      "columns": null,
      "title": "Nuevo producto"
    }
  ],
  "seed": {
    "clientes": [
      {
        "id": 1,
        "nombre": "Cafetería La Esquina",
        "correo": "compras@laesquina.example.com",
        "telefono": "55 0000 0001"
      },
      {
        "id": 2,
        "nombre": "Estudio Nopal",
        "correo": "hola@estudionopal.example.com",
        "telefono": "55 0000 0002"
      },
      {
        "id": 3,
        "nombre": "Ferretería El Tornillo",
        "correo": "ventas@eltornillo.example.com",
        "telefono": "55 0000 0003"
      }
    ],
    "productos": [
      {
        "id": 1,
        "nombre": "Diseño de logotipo",
        "precio": "3500.00",
        "unidad": "srv"
      },
      {
        "id": 2,
        "nombre": "Hora de consultoría",
        "precio": "650.00",
        "unidad": "hr"
      },
      {
        "id": 3,
        "nombre": "Tarjetas de presentación (ciento)",
        "precio": "280.00",
        "unidad": "pza"
      },
      {
        "id": 4,
        "nombre": "Café en grano",
        "precio": "320.50",
        "unidad": "kg"
      },
      {
        "id": 5,
        "nombre": "Lona impresa",
        "precio": "450.75",
        "unidad": "pza"
      }
    ],
    "cotizaciones": [
      {
        "id": 1,
        "cliente": 1,
        "fecha": "2026-12-01",
        "notas": "Entrega en 10 días hábiles.",
        "estado": "enviada"
      },
      {
        "id": 2,
        "cliente": 2,
        "fecha": "2026-12-05",
        "notas": "Precios válidos por 15 días.",
        "estado": "borrador"
      }
    ],
    "partidas": [
      {
        "id": 1,
        "cotizacion": 1,
        "producto": 1,
        "cantidad": "1",
        "precio_unitario": "3500.00"
      },
      {
        "id": 2,
        "cotizacion": 1,
        "producto": 3,
        "cantidad": "5",
        "precio_unitario": "280.00"
      },
      {
        "id": 3,
        "cotizacion": 1,
        "producto": 5,
        "cantidad": "2",
        "precio_unitario": "450.75"
      },
      {
        "id": 4,
        "cotizacion": 2,
        "producto": 2,
        "cantidad": "8",
        "precio_unitario": "650.00"
      },
      {
        "id": 5,
        "cotizacion": 2,
        "producto": 4,
        "cantidad": "2.5",
        "precio_unitario": "320.50"
      }
    ]
  }
}
```
