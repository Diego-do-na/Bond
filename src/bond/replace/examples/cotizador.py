"""Reference mini-app specs: the quote builder (SPEC D8) and minimal per-family ones.

Seed rows carry an explicit ``id`` and ``ref`` fields hold the id of the target
row. Money and quantities are strings so the spec stays exact in JSON. Computed
fields are never seeded: they are calculated on read. All data is synthetic.
"""

from bond.core.models import Field, FieldType, MiniAppSpec, Table, View, ViewKind


def _field(name: str, label: str, type: FieldType = FieldType.text, **extra) -> Field:
    return Field(name=name, label=label, type=type, **extra)


def _ref(name: str, label: str, table: str) -> Field:
    return _field(name, label, FieldType.ref, ref_table=table, required=True)


def _computed(name: str, label: str, formula: str) -> Field:
    return _field(name, label, FieldType.computed, formula=formula)


def _view(table: str, kind: ViewKind, title: str, columns: list[str] | None = None) -> View:
    return View(name=f"{table}_{kind.value}", kind=kind, table=table, columns=columns, title=title)


COTIZADOR = MiniAppSpec(
    id="cotizador",
    name="Cotizador",
    description="Crea cotizaciones con tus clientes y productos; calcula subtotal, IVA y total.",
    version=1,
    tables=[
        Table(name="clientes", label="Clientes", fields=[
            _field("nombre", "Nombre", required=True),
            _field("correo", "Correo"),
            _field("telefono", "Teléfono"),
        ]),
        Table(name="productos", label="Productos", fields=[
            _field("nombre", "Nombre", required=True),
            _field("precio", "Precio", FieldType.money, required=True),
            _field("unidad", "Unidad", FieldType.select, options=["pza", "hr", "kg", "srv"], required=True),
        ]),
        Table(name="cotizaciones", label="Cotizaciones", fields=[
            _ref("cliente", "Cliente", "clientes"),
            _field("fecha", "Fecha", FieldType.date, required=True),
            _field("notas", "Notas"),
            _computed("subtotal", "Subtotal", "sum(partidas.total)"),
            _computed("iva", "IVA (16 %)", "round(subtotal*0.16,2)"),
            _computed("total", "Total", "subtotal+iva"),
            _field("estado", "Estado", FieldType.select, options=["borrador", "enviada", "aceptada"],
                   required=True),
        ]),
        Table(name="partidas", label="Partidas", fields=[
            _ref("cotizacion", "Cotización", "cotizaciones"),
            _ref("producto", "Producto", "productos"),
            _field("cantidad", "Cantidad", FieldType.number, required=True),
            _field("precio_unitario", "Precio unitario", FieldType.money, required=True),
            _computed("total", "Importe", "cantidad*precio_unitario"),
        ]),
    ],
    views=[
        _view("cotizaciones", ViewKind.list, "Cotizaciones", ["cliente", "fecha", "total", "estado"]),
        _view("cotizaciones", ViewKind.form, "Nueva cotización", ["cliente", "fecha", "notas", "estado"]),
        _view("cotizaciones", ViewKind.detail, "Detalle de cotización"),
        _view("clientes", ViewKind.list, "Clientes"),
        _view("clientes", ViewKind.form, "Nuevo cliente"),
        _view("productos", ViewKind.list, "Productos"),
        _view("productos", ViewKind.form, "Nuevo producto"),
    ],
    seed={
        "clientes": [
            {"id": 1, "nombre": "Cafetería La Esquina", "correo": "compras@laesquina.example.com",
             "telefono": "55 0000 0001"},
            {"id": 2, "nombre": "Estudio Nopal", "correo": "hola@estudionopal.example.com",
             "telefono": "55 0000 0002"},
            {"id": 3, "nombre": "Ferretería El Tornillo", "correo": "ventas@eltornillo.example.com",
             "telefono": "55 0000 0003"},
        ],
        "productos": [
            {"id": 1, "nombre": "Diseño de logotipo", "precio": "3500.00", "unidad": "srv"},
            {"id": 2, "nombre": "Hora de consultoría", "precio": "650.00", "unidad": "hr"},
            {"id": 3, "nombre": "Tarjetas de presentación (ciento)", "precio": "280.00", "unidad": "pza"},
            {"id": 4, "nombre": "Café en grano", "precio": "320.50", "unidad": "kg"},
            {"id": 5, "nombre": "Lona impresa", "precio": "450.75", "unidad": "pza"},
        ],
        "cotizaciones": [
            {"id": 1, "cliente": 1, "fecha": "2026-12-01", "notas": "Entrega en 10 días hábiles.",
             "estado": "enviada"},
            {"id": 2, "cliente": 2, "fecha": "2026-12-05", "notas": "Precios válidos por 15 días.",
             "estado": "borrador"},
        ],
        "partidas": [
            {"id": 1, "cotizacion": 1, "producto": 1, "cantidad": "1", "precio_unitario": "3500.00"},
            {"id": 2, "cotizacion": 1, "producto": 3, "cantidad": "5", "precio_unitario": "280.00"},
            {"id": 3, "cotizacion": 1, "producto": 5, "cantidad": "2", "precio_unitario": "450.75"},
            {"id": 4, "cotizacion": 2, "producto": 2, "cantidad": "8", "precio_unitario": "650.00"},
            {"id": 5, "cotizacion": 2, "producto": 4, "cantidad": "2.5", "precio_unitario": "320.50"},
        ],
    },
)


def _minimal(family: str, name: str, description: str, table: str, label: str, fields: list[Field]) -> MiniAppSpec:
    return MiniAppSpec(
        id=family,
        name=name,
        description=description,
        version=1,
        tables=[Table(name=table, label=label, fields=fields)],
        views=[_view(table, ViewKind.list, label), _view(table, ViewKind.form, f"Capturar en {label.lower()}")],
    )


_EXAMPLES = {
    "cotizaciones": COTIZADOR,
    "agenda": _minimal("agenda", "Agenda", "Registra tus citas.", "citas", "Citas", [
        _field("cliente", "Cliente", required=True),
        _field("fecha", "Fecha", FieldType.date, required=True),
        _field("hora", "Hora"),
        _field("notas", "Notas"),
    ]),
    "inventario": _minimal("inventario", "Inventario", "Controla tus existencias.", "articulos", "Artículos", [
        _field("nombre", "Nombre", required=True),
        _field("existencia", "Existencia", FieldType.number, required=True),
        _field("costo", "Costo", FieldType.money),
    ]),
    "crm": _minimal("crm", "CRM", "Da seguimiento a tus contactos.", "contactos", "Contactos", [
        _field("nombre", "Nombre", required=True),
        _field("correo", "Correo"),
        _field("telefono", "Teléfono"),
        _field("etapa", "Etapa", FieldType.select, options=["prospecto", "cliente", "perdido"]),
    ]),
    "formularios": _minimal("formularios", "Formularios", "Recibe respuestas.", "respuestas", "Respuestas", [
        _field("nombre", "Nombre", required=True),
        _field("correo", "Correo"),
        _field("mensaje", "Mensaje", required=True),
    ]),
}


def get_example(family: str) -> MiniAppSpec:
    """Return a private copy of the example spec of ``family``.

    Raises ``ValueError`` for a family without an example.
    """
    if family not in _EXAMPLES:
        raise ValueError(f"no example for family {family!r}")
    return _EXAMPLES[family].model_copy(deep=True)
