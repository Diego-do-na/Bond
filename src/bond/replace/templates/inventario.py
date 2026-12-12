"""Plantilla de mini-app: Inventario (productos, existencias, entradas y salidas)."""
from __future__ import annotations

from bond.core.models import Field, FieldType, MiniAppSpec, Table, View, ViewKind

TEMPLATE_META = {
    "family": "inventario",
    "name": "Inventario",
    "description": "Productos, existencias, entradas y salidas.",
    "fields_preview": ["producto", "sku", "existencia", "mínimo", "costo"],
    "saas_examples": ["Sortly", "Zoho Inventory"],
    "uses_categories": False,
}

INVENTARIO = MiniAppSpec(
    id="inventario",
    name="Inventario",
    description="Controla tus productos, existencias, mínimos y movimientos de entrada y salida.",
    version=1,
    tables=[
        Table(
            name="productos",
            label="Productos",
            fields=[
                Field(name="sku", label="SKU", type=FieldType.text, required=True),
                Field(name="nombre", label="Producto", type=FieldType.text, required=True),
                Field(
                    name="categoria",
                    label="Categoría",
                    type=FieldType.select,
                    options=["insumos", "terminado", "empaque", "otro"],
                    required=True,
                ),
                Field(name="costo", label="Costo unitario", type=FieldType.money, required=True),
                Field(name="precio", label="Precio venta", type=FieldType.money, required=True),
                Field(name="minimo", label="Stock mínimo", type=FieldType.number, required=True),
                Field(
                    name="existencia",
                    label="Existencia",
                    type=FieldType.computed,
                    formula="sum(movimientos.cambio)",
                ),
                Field(
                    name="valor_inventario",
                    label="Valor en inventario",
                    type=FieldType.computed,
                    formula="round(existencia*costo,2)",
                ),
            ],
        ),
        Table(
            name="movimientos",
            label="Movimientos",
            fields=[
                Field(name="producto", label="Producto", type=FieldType.ref, ref_table="productos", required=True),
                Field(name="fecha", label="Fecha", type=FieldType.date, required=True),
                Field(
                    name="tipo",
                    label="Tipo",
                    type=FieldType.select,
                    options=["entrada", "salida", "ajuste"],
                    required=True,
                ),
                Field(name="cambio", label="Cantidad (+/-)", type=FieldType.number, required=True),
                Field(name="nota", label="Nota", type=FieldType.text),
            ],
        ),
    ],
    views=[
        View(
            name="productos_list",
            kind=ViewKind.list,
            table="productos",
            columns=["sku", "nombre", "existencia", "minimo", "costo", "valor_inventario"],
            title="Productos",
        ),
        View(
            name="productos_form",
            kind=ViewKind.form,
            table="productos",
            columns=["sku", "nombre", "categoria", "costo", "precio", "minimo"],
            title="Nuevo producto",
        ),
        View(name="productos_detail", kind=ViewKind.detail, table="productos", columns=None, title="Detalle de producto"),
        View(
            name="movimientos_list",
            kind=ViewKind.list,
            table="movimientos",
            columns=["producto", "fecha", "tipo", "cambio", "nota"],
            title="Movimientos",
        ),
        View(name="movimientos_form", kind=ViewKind.form, table="movimientos", columns=None, title="Registrar movimiento"),
    ],
    seed={
        "productos": [
            {
                "id": 1,
                "sku": "CAF-001",
                "nombre": "Café en grano 1 kg",
                "categoria": "insumos",
                "costo": "210.00",
                "precio": "340.00",
                "minimo": "5",
            },
            {
                "id": 2,
                "sku": "VAS-012",
                "nombre": "Vaso térmico 12 oz (paq. 50)",
                "categoria": "empaque",
                "costo": "95.00",
                "precio": "150.00",
                "minimo": "10",
            },
            {
                "id": 3,
                "sku": "TAZ-004",
                "nombre": "Taza de cerámica",
                "categoria": "terminado",
                "costo": "68.50",
                "precio": "149.00",
                "minimo": "8",
            },
        ],
        "movimientos": [
            {"id": 1, "producto": 1, "fecha": "2026-12-01", "tipo": "entrada", "cambio": "15", "nota": "Compra inicial"},
            {"id": 2, "producto": 1, "fecha": "2026-12-04", "tipo": "salida", "cambio": "-4", "nota": "Consumo semana"},
            {"id": 3, "producto": 2, "fecha": "2026-12-02", "tipo": "entrada", "cambio": "20", "nota": "Pedido proveedor"},
            {"id": 4, "producto": 3, "fecha": "2026-12-03", "tipo": "entrada", "cambio": "12", "nota": "Lote nuevo"},
        ],
    },
)


def build_spec(spec_id: str = "inventario", name: str | None = None) -> MiniAppSpec:
    """Devuelve una copia del spec de Inventario lista para guardar o publicar."""
    updates: dict = {"id": spec_id, "version": 1}
    if name:
        updates["name"] = name
    return INVENTARIO.model_copy(deep=True, update=updates)
