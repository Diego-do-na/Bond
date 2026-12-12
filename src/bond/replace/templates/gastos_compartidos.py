"""Plantilla de mini-app: Gastos compartidos (quién pagó qué y cuánto toca)."""
from __future__ import annotations

from bond.core.models import Field, FieldType, MiniAppSpec, Table, View, ViewKind

TEMPLATE_META = {
    "family": "gastos_compartidos",
    "name": "Gastos compartidos",
    "description": "Quién pagó qué y quién le debe a quién.",
    "fields_preview": ["concepto", "monto", "pagó", "participantes", "saldo"],
    "saas_examples": ["Splitwise"],
    "uses_categories": False,
}

GASTOS_COMPARTIDOS = MiniAppSpec(
    id="gastos_compartidos",
    name="Gastos compartidos",
    description="Registra gastos de viajes, depa o cenas y calcula cuánto le toca a cada persona.",
    version=1,
    tables=[
        Table(
            name="gastos",
            label="Gastos",
            fields=[
                Field(name="concepto", label="Concepto", type=FieldType.text, required=True),
                Field(name="fecha", label="Fecha", type=FieldType.date, required=True),
                Field(name="monto", label="Monto", type=FieldType.money, required=True),
                Field(name="pago_por", label="Pagó", type=FieldType.ref, ref_table="participantes", required=True),
                Field(name="num_participantes", label="Participantes", type=FieldType.number, required=True),
                Field(
                    name="por_persona",
                    label="Por persona",
                    type=FieldType.computed,
                    formula="round(monto/num_participantes,2)",
                ),
                Field(name="liquidado", label="Liquidado", type=FieldType.bool),
                Field(name="notas", label="Notas", type=FieldType.text),
            ],
        ),
        Table(
            name="participantes",
            label="Participantes",
            fields=[
                Field(name="nombre", label="Nombre", type=FieldType.text, required=True),
                Field(name="correo", label="Correo", type=FieldType.text),
                Field(
                    name="total_pagado",
                    label="Total pagado",
                    type=FieldType.computed,
                    formula="sum(gastos.monto)",
                ),
            ],
        ),
    ],
    views=[
        View(
            name="gastos_list",
            kind=ViewKind.list,
            table="gastos",
            columns=["fecha", "concepto", "monto", "pago_por", "por_persona", "liquidado"],
            title="Gastos compartidos",
        ),
        View(
            name="gastos_form",
            kind=ViewKind.form,
            table="gastos",
            columns=["concepto", "fecha", "monto", "pago_por", "num_participantes", "liquidado", "notas"],
            title="Nuevo gasto",
        ),
        View(name="gastos_detail", kind=ViewKind.detail, table="gastos", columns=None, title="Detalle de gasto"),
        View(
            name="participantes_list",
            kind=ViewKind.list,
            table="participantes",
            columns=["nombre", "correo", "total_pagado"],
            title="Participantes",
        ),
        View(
            name="participantes_form",
            kind=ViewKind.form,
            table="participantes",
            columns=["nombre", "correo"],
            title="Nuevo participante",
        ),
    ],
    seed={
        "participantes": [
            {"id": 1, "nombre": "Camila", "correo": "camila@ejemplo.com"},
            {"id": 2, "nombre": "Mateo", "correo": "mateo@ejemplo.com"},
            {"id": 3, "nombre": "Valeria", "correo": "valeria@ejemplo.com"},
        ],
        "gastos": [
            {
                "id": 1,
                "concepto": "Despensa de la semana",
                "fecha": "2026-12-03",
                "monto": "1260.00",
                "pago_por": 1,
                "num_participantes": "3",
                "liquidado": False,
                "notas": "Súper del depa",
            },
            {
                "id": 2,
                "concepto": "Internet mensual",
                "fecha": "2026-12-05",
                "monto": "690.00",
                "pago_por": 2,
                "num_participantes": "3",
                "liquidado": False,
                "notas": "Recibo de diciembre",
            },
            {
                "id": 3,
                "concepto": "Cena tacos",
                "fecha": "2026-12-07",
                "monto": "540.00",
                "pago_por": 3,
                "num_participantes": "3",
                "liquidado": True,
                "notas": "Ya transferido",
            },
        ],
    },
)


def build_spec(spec_id: str = "gastos_compartidos", name: str | None = None) -> MiniAppSpec:
    """Devuelve una copia del spec de Gastos compartidos."""
    updates: dict = {"id": spec_id, "version": 1}
    if name:
        updates["name"] = name
    return GASTOS_COMPARTIDOS.model_copy(deep=True, update=updates)
