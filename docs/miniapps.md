# Mini-apps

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
