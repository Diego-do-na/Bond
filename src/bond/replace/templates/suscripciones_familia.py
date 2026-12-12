"""Plantilla de mini-app: Suscripciones de la familia."""
from __future__ import annotations

from bond.core.models import Field, FieldType, MiniAppSpec, Table, View, ViewKind

TEMPLATE_META = {
    "family": "suscripciones",
    "name": "Suscripciones de la familia",
    "description": "Servicios, costo, renovación y quién los usa.",
    "fields_preview": ["servicio", "costo", "renovación", "usuario", "compartido"],
    "saas_examples": ["Bobby", "Rocket Money"],
    "uses_categories": False,
}

SUSCRIPCIONES_FAMILIA = MiniAppSpec(
    id="suscripciones",
    name="Suscripciones de la familia",
    description="Lleva el control de qué paga cada quien, cuánto cuesta al año y cuándo se renueva.",
    version=1,
    tables=[
        Table(
            name="suscripciones",
            label="Suscripciones",
            fields=[
                Field(name="servicio", label="Servicio", type=FieldType.text, required=True),
                Field(
                    name="categoria",
                    label="Categoría",
                    type=FieldType.select,
                    options=["streaming", "musica", "nube", "software", "otro"],
                    required=True,
                ),
                Field(name="costo_mensual", label="Costo mensual", type=FieldType.money, required=True),
                Field(
                    name="costo_anual",
                    label="Costo anual",
                    type=FieldType.computed,
                    formula="round(costo_mensual*12,2)",
                ),
                Field(name="dia_renovacion", label="Día de cobro", type=FieldType.number, required=True),
                Field(name="responsable", label="Responsable", type=FieldType.ref, ref_table="miembros", required=True),
                Field(name="compartida", label="Plan familiar", type=FieldType.bool),
                Field(name="activa", label="Activa", type=FieldType.bool),
            ],
        ),
        Table(
            name="miembros",
            label="Miembros",
            fields=[
                Field(name="nombre", label="Nombre", type=FieldType.text, required=True),
                Field(name="parentesco", label="Parentesco", type=FieldType.text),
                Field(
                    name="gasto_mensual",
                    label="Gasto mensual",
                    type=FieldType.computed,
                    formula="sum(suscripciones.costo_mensual)",
                ),
            ],
        ),
    ],
    views=[
        View(
            name="suscripciones_list",
            kind=ViewKind.list,
            table="suscripciones",
            columns=["servicio", "costo_mensual", "costo_anual", "dia_renovacion", "responsable", "activa"],
            title="Suscripciones",
        ),
        View(
            name="suscripciones_form",
            kind=ViewKind.form,
            table="suscripciones",
            columns=["servicio", "categoria", "costo_mensual", "dia_renovacion", "responsable", "compartida", "activa"],
            title="Nueva suscripción",
        ),
        View(name="suscripciones_detail", kind=ViewKind.detail, table="suscripciones", columns=None, title="Detalle de suscripción"),
        View(
            name="miembros_list",
            kind=ViewKind.list,
            table="miembros",
            columns=["nombre", "parentesco", "gasto_mensual"],
            title="Miembros",
        ),
        View(
            name="miembros_form",
            kind=ViewKind.form,
            table="miembros",
            columns=["nombre", "parentesco"],
            title="Nuevo miembro",
        ),
    ],
    seed={
        "miembros": [
            {"id": 1, "nombre": "Elena", "parentesco": "Titular"},
            {"id": 2, "nombre": "Carlos", "parentesco": "Pareja"},
            {"id": 3, "nombre": "Lucía", "parentesco": "Hija"},
        ],
        "suscripciones": [
            {
                "id": 1,
                "servicio": "Spotify Familiar",
                "categoria": "musica",
                "costo_mensual": "199.00",
                "dia_renovacion": "15",
                "responsable": 1,
                "compartida": True,
                "activa": True,
            },
            {
                "id": 2,
                "servicio": "iCloud+ 200 GB",
                "categoria": "nube",
                "costo_mensual": "49.00",
                "dia_renovacion": "4",
                "responsable": 1,
                "compartida": True,
                "activa": True,
            },
            {
                "id": 3,
                "servicio": "Netflix Estándar",
                "categoria": "streaming",
                "costo_mensual": "219.00",
                "dia_renovacion": "22",
                "responsable": 2,
                "compartida": True,
                "activa": True,
            },
        ],
    },
)


def build_spec(spec_id: str = "suscripciones", name: str | None = None) -> MiniAppSpec:
    """Devuelve una copia del spec de Suscripciones de la familia."""
    updates: dict = {"id": spec_id, "version": 1}
    if name:
        updates["name"] = name
    return SUSCRIPCIONES_FAMILIA.model_copy(deep=True, update=updates)
