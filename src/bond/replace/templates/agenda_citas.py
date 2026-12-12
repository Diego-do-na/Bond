"""Plantilla de mini-app: Agenda de citas (clientes, servicios y citas)."""
from __future__ import annotations

from bond.core.models import Field, FieldType, MiniAppSpec, Table, View, ViewKind

TEMPLATE_META = {
    "family": "agenda",
    "name": "Agenda de citas",
    "description": "Clientes, servicios y citas con recordatorio.",
    "fields_preview": ["cliente", "servicio", "fecha", "hora", "estado"],
    "saas_examples": ["Calendly", "AgendaPro"],
    "uses_categories": False,
}

AGENDA_CITAS = MiniAppSpec(
    id="agenda",
    name="Agenda de citas",
    description="Organiza tus clientes, catálogo de servicios y citas sin pagar suscripciones.",
    version=1,
    tables=[
        Table(
            name="citas",
            label="Citas",
            fields=[
                Field(name="cliente", label="Cliente", type=FieldType.ref, ref_table="clientes", required=True),
                Field(name="servicio", label="Servicio", type=FieldType.ref, ref_table="servicios", required=True),
                Field(name="fecha", label="Fecha", type=FieldType.date, required=True),
                Field(name="hora", label="Hora", type=FieldType.text, required=True),
                Field(
                    name="estado",
                    label="Estado",
                    type=FieldType.select,
                    options=["pendiente", "confirmada", "completada", "cancelada"],
                    required=True,
                ),
                Field(name="recordatorio", label="Recordatorio enviado", type=FieldType.bool),
                Field(name="notas", label="Notas", type=FieldType.text),
            ],
        ),
        Table(
            name="clientes",
            label="Clientes",
            fields=[
                Field(name="nombre", label="Nombre", type=FieldType.text, required=True),
                Field(name="telefono", label="Teléfono", type=FieldType.text),
                Field(name="correo", label="Correo", type=FieldType.text),
            ],
        ),
        Table(
            name="servicios",
            label="Servicios",
            fields=[
                Field(name="nombre", label="Servicio", type=FieldType.text, required=True),
                Field(name="duracion_min", label="Duración (min)", type=FieldType.number, required=True),
                Field(name="precio", label="Precio", type=FieldType.money, required=True),
            ],
        ),
    ],
    views=[
        View(
            name="citas_list",
            kind=ViewKind.list,
            table="citas",
            columns=["cliente", "servicio", "fecha", "hora", "estado"],
            title="Citas",
        ),
        View(
            name="citas_form",
            kind=ViewKind.form,
            table="citas",
            columns=["cliente", "servicio", "fecha", "hora", "estado", "recordatorio", "notas"],
            title="Nueva cita",
        ),
        View(name="citas_detail", kind=ViewKind.detail, table="citas", columns=None, title="Detalle de cita"),
        View(name="clientes_list", kind=ViewKind.list, table="clientes", columns=None, title="Clientes"),
        View(name="clientes_form", kind=ViewKind.form, table="clientes", columns=None, title="Nuevo cliente"),
        View(name="servicios_list", kind=ViewKind.list, table="servicios", columns=None, title="Servicios"),
        View(name="servicios_form", kind=ViewKind.form, table="servicios", columns=None, title="Nuevo servicio"),
    ],
    seed={
        "clientes": [
            {"id": 1, "nombre": "Ana Morales", "telefono": "55 0000 1001", "correo": "ana@ejemplo.com"},
            {"id": 2, "nombre": "Luis Herrera", "telefono": "55 0000 1002", "correo": "luis@ejemplo.com"},
            {"id": 3, "nombre": "Sofía Campos", "telefono": "55 0000 1003", "correo": "sofia@ejemplo.com"},
        ],
        "servicios": [
            {"id": 1, "nombre": "Consulta inicial", "duracion_min": "45", "precio": "600.00"},
            {"id": 2, "nombre": "Sesión de seguimiento", "duracion_min": "30", "precio": "400.00"},
            {"id": 3, "nombre": "Asesoría completa", "duracion_min": "60", "precio": "850.00"},
        ],
        "citas": [
            {
                "id": 1,
                "cliente": 1,
                "servicio": 1,
                "fecha": "2026-12-14",
                "hora": "10:00",
                "estado": "confirmada",
                "recordatorio": True,
                "notas": "Primera visita.",
            },
            {
                "id": 2,
                "cliente": 2,
                "servicio": 2,
                "fecha": "2026-12-15",
                "hora": "16:30",
                "estado": "pendiente",
                "recordatorio": False,
                "notas": "Confirmar un día antes.",
            },
        ],
    },
)


def build_spec(spec_id: str = "agenda", name: str | None = None) -> MiniAppSpec:
    """Devuelve una copia del spec de Agenda de citas."""
    updates: dict = {"id": spec_id, "version": 1}
    if name:
        updates["name"] = name
    return AGENDA_CITAS.model_copy(deep=True, update=updates)
