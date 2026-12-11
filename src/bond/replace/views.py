"""Resolve a mini-app's views into JSON configs ready for the React runtime.

``resolve_view(spec, view_name) -> dict`` (a ViewConfig) and
``nav(spec) -> list[dict]``. Both return plain JSON-ready dicts; this is the
contract with ``host/web`` (and with the local runtime served by bond-core).

Common keys of every ViewConfig: ``name``, ``kind`` (``list`` | ``form`` |
``detail``), ``title``, ``table``, ``table_label``.

``list``
    ``columns``: the view's ``columns`` or, by default, the first 5 fields that
    are not computed plus every computed field. Each column is
    ``{name, label, type}`` (+ ``ref_table``/``ref_label_field`` for refs);
    computed fields have ``type: "money"`` (crud returns them with 2 decimals).
    ``search``: true if the table has ``text`` fields (crud's ``q``).
    ``actions``: ``nuevo`` (opens the table's form view) and ``ver`` (opens the
    detail view, or the form if there is none); ``view`` is ``null`` when the
    spec has no such view and the runtime should fall back to a generic one.

``form``
    ``fields``: editable fields (the view's ``columns`` or all non-computed
    ones) as ``{name, label, type, widget, required}`` plus ``options``
    (select) or ``ref_table`` / ``ref_label_field`` (ref). Widgets: ``text``,
    ``number``, ``money``, ``date``, ``checkbox``, ``select``, ``ref-picker``.
    ``totals``: the table's computed fields, read-only.
    ``subforms``: one per child table (a table with a ``ref`` to this one):
    ``{table, label, ref_field, fields, totals}``, where ``fields`` excludes
    the ref back to the parent (the runtime fills it in).
    ``submit_label``: "Guardar".

``detail``
    ``sections``: ``Datos`` (the view's ``columns`` or every non-computed
    field) and, if any, ``Totales`` (computed fields); each field is
    ``{name, label, type}``. ``children``: child tables as ``{table, label,
    ref_field, columns}``. ``actions``: ``imprimir`` and ``editar`` (the form
    view, or ``null``).

``nav``
    One entry per ``list`` view, in spec order: ``{view, title, table}``.

The label shown for a ``ref`` (``ref_label_field``) is the first required
``text`` field of the target table, else its first ``text`` field, else
``id``. An unknown view name raises ``LookupError``.

Cotizador (``examples.cotizador.COTIZADOR``): ``nav`` and the three views of
``cotizaciones``, keyed by view name. ``tests/test_replace_views.py`` keeps this
JSON equal to the real output::

    {
      "nav": [
        {"view": "cotizaciones_list", "title": "Cotizaciones", "table": "cotizaciones"},
        {"view": "clientes_list", "title": "Clientes", "table": "clientes"},
        {"view": "productos_list", "title": "Productos", "table": "productos"}
      ],
      "cotizaciones_list": {
        "name": "cotizaciones_list",
        "kind": "list",
        "title": "Cotizaciones",
        "table": "cotizaciones",
        "table_label": "Cotizaciones",
        "columns": [
          {"name": "cliente", "label": "Cliente", "type": "ref", "ref_table": "clientes", "ref_label_field": "nombre"},
          {"name": "fecha", "label": "Fecha", "type": "date"},
          {"name": "total", "label": "Total", "type": "money"},
          {"name": "estado", "label": "Estado", "type": "select"}
        ],
        "search": true,
        "actions": [
          {"id": "nuevo", "label": "Nuevo", "view": "cotizaciones_form"},
          {"id": "ver", "label": "Ver", "view": "cotizaciones_detail"}
        ]
      },
      "cotizaciones_form": {
        "name": "cotizaciones_form",
        "kind": "form",
        "title": "Nueva cotización",
        "table": "cotizaciones",
        "table_label": "Cotizaciones",
        "fields": [
          {"name": "cliente", "label": "Cliente", "type": "ref", "widget": "ref-picker", "required": true, "ref_table": "clientes", "ref_label_field": "nombre"},
          {"name": "fecha", "label": "Fecha", "type": "date", "widget": "date", "required": true},
          {"name": "notas", "label": "Notas", "type": "text", "widget": "text", "required": false},
          {"name": "estado", "label": "Estado", "type": "select", "widget": "select", "required": true, "options": ["borrador", "enviada", "aceptada"]}
        ],
        "totals": [
          {"name": "subtotal", "label": "Subtotal", "type": "money"},
          {"name": "iva", "label": "IVA (16 %)", "type": "money"},
          {"name": "total", "label": "Total", "type": "money"}
        ],
        "subforms": [
          {
            "table": "partidas",
            "label": "Partidas",
            "ref_field": "cotizacion",
            "fields": [
              {"name": "producto", "label": "Producto", "type": "ref", "widget": "ref-picker", "required": true, "ref_table": "productos", "ref_label_field": "nombre"},
              {"name": "cantidad", "label": "Cantidad", "type": "number", "widget": "number", "required": true},
              {"name": "precio_unitario", "label": "Precio unitario", "type": "money", "widget": "money", "required": true}
            ],
            "totals": [
              {"name": "total", "label": "Importe", "type": "money"}
            ]
          }
        ],
        "submit_label": "Guardar"
      },
      "cotizaciones_detail": {
        "name": "cotizaciones_detail",
        "kind": "detail",
        "title": "Detalle de cotización",
        "table": "cotizaciones",
        "table_label": "Cotizaciones",
        "sections": [
          {
            "title": "Datos",
            "fields": [
              {"name": "cliente", "label": "Cliente", "type": "ref", "ref_table": "clientes", "ref_label_field": "nombre"},
              {"name": "fecha", "label": "Fecha", "type": "date"},
              {"name": "notas", "label": "Notas", "type": "text"},
              {"name": "estado", "label": "Estado", "type": "select"}
            ]
          },
          {
            "title": "Totales",
            "fields": [
              {"name": "subtotal", "label": "Subtotal", "type": "money"},
              {"name": "iva", "label": "IVA (16 %)", "type": "money"},
              {"name": "total", "label": "Total", "type": "money"}
            ]
          }
        ],
        "children": [
          {
            "table": "partidas",
            "label": "Partidas",
            "ref_field": "cotizacion",
            "columns": [
              {"name": "producto", "label": "Producto", "type": "ref", "ref_table": "productos", "ref_label_field": "nombre"},
              {"name": "cantidad", "label": "Cantidad", "type": "number"},
              {"name": "precio_unitario", "label": "Precio unitario", "type": "money"},
              {"name": "total", "label": "Importe", "type": "money"}
            ]
          }
        ],
        "actions": [
          {"id": "imprimir", "label": "Imprimir"},
          {"id": "editar", "label": "Editar", "view": "cotizaciones_form"}
        ]
      }
    }
"""

from __future__ import annotations

from typing import Any

from bond.core.models import Field, FieldType, MiniAppSpec, Table, View, ViewKind

__all__ = ["DEFAULT_LIST_COLUMNS", "nav", "resolve_view"]

DEFAULT_LIST_COLUMNS = 5

_WIDGETS = {
    FieldType.text: "text",
    FieldType.number: "number",
    FieldType.money: "money",
    FieldType.date: "date",
    FieldType.bool: "checkbox",
    FieldType.select: "select",
    FieldType.ref: "ref-picker",
}


def nav(spec: MiniAppSpec) -> list[dict]:
    """Top-level entries: every list view, in spec order."""
    return [
        {"view": v.name, "title": v.title, "table": v.table}
        for v in spec.views
        if v.kind == ViewKind.list and _find_table(spec, v.table) is not None
    ]


def resolve_view(spec: MiniAppSpec, view_name: str) -> dict:
    """The ViewConfig of ``view_name``; see the module docstring."""
    view = next((v for v in spec.views if v.name == view_name), None)
    if view is None:
        raise LookupError(f"La mini-app no tiene la vista {view_name!r}.")
    table = _find_table(spec, view.table)
    if table is None:
        raise LookupError(f"La vista {view_name!r} muestra una tabla que no existe.")
    base = {
        "name": view.name,
        "kind": view.kind.value,
        "title": view.title,
        "table": table.name,
        "table_label": table.label,
    }
    if view.kind == ViewKind.list:
        return {**base, **_list(spec, table, view)}
    if view.kind == ViewKind.form:
        return {**base, **_form(spec, table, view)}
    return {**base, **_detail(spec, table, view)}


# --- per kind ------------------------------------------------------------------------


def _list(spec: MiniAppSpec, table: Table, view: View) -> dict:
    if view.columns:
        fields = _pick(table, view.columns)
    else:
        plain = [f for f in table.fields if f.type != FieldType.computed][:DEFAULT_LIST_COLUMNS]
        fields = plain + [f for f in table.fields if f.type == FieldType.computed]
    form = _view_of(spec, table.name, ViewKind.form)
    detail = _view_of(spec, table.name, ViewKind.detail) or form
    return {
        "columns": [_column(spec, f) for f in fields],
        "search": any(f.type == FieldType.text for f in table.fields),
        "actions": [
            {"id": "nuevo", "label": "Nuevo", "view": form},
            {"id": "ver", "label": "Ver", "view": detail},
        ],
    }


def _form(spec: MiniAppSpec, table: Table, view: View) -> dict:
    editable = _pick(table, view.columns) if view.columns else table.fields
    return {
        "fields": [_input(spec, f) for f in editable if f.type != FieldType.computed],
        "totals": [_column(spec, f) for f in table.fields if f.type == FieldType.computed],
        "subforms": [
            {
                "table": child.name,
                "label": child.label,
                "ref_field": link.name,
                "fields": [_input(spec, f) for f in child.fields
                           if f.type != FieldType.computed and f.name != link.name],
                "totals": [_column(spec, f) for f in child.fields if f.type == FieldType.computed],
            }
            for child, link in _children(spec, table)
        ],
        "submit_label": "Guardar",
    }


def _detail(spec: MiniAppSpec, table: Table, view: View) -> dict:
    shown = _pick(table, view.columns) if view.columns else table.fields
    sections = [{"title": "Datos", "fields": [_column(spec, f) for f in shown if f.type != FieldType.computed]}]
    computed = [f for f in table.fields if f.type == FieldType.computed]
    if computed:
        sections.append({"title": "Totales", "fields": [_column(spec, f) for f in computed]})
    return {
        "sections": sections,
        "children": [
            {
                "table": child.name,
                "label": child.label,
                "ref_field": link.name,
                "columns": [_column(spec, f) for f in child.fields if f.name != link.name],
            }
            for child, link in _children(spec, table)
        ],
        "actions": [
            {"id": "imprimir", "label": "Imprimir"},
            {"id": "editar", "label": "Editar", "view": _view_of(spec, table.name, ViewKind.form)},
        ],
    }


# --- pieces --------------------------------------------------------------------------


def _column(spec: MiniAppSpec, field: Field) -> dict:
    out: dict[str, Any] = {
        "name": field.name,
        "label": field.label,
        "type": "money" if field.type == FieldType.computed else field.type.value,
    }
    if field.type == FieldType.ref:
        out["ref_table"] = field.ref_table
        out["ref_label_field"] = _label_field(spec, field.ref_table)
    return out


def _input(spec: MiniAppSpec, field: Field) -> dict:
    out: dict[str, Any] = {
        "name": field.name,
        "label": field.label,
        "type": field.type.value,
        "widget": _WIDGETS[field.type],
        "required": field.required,
    }
    if field.type == FieldType.select:
        out["options"] = list(field.options or [])
    if field.type == FieldType.ref:
        out["ref_table"] = field.ref_table
        out["ref_label_field"] = _label_field(spec, field.ref_table)
    return out


def _children(spec: MiniAppSpec, table: Table) -> list[tuple[Table, Field]]:
    """Tables with a ref to ``table`` (self-references excluded), with that ref field."""
    out = []
    for other in spec.tables:
        if other.name == table.name:
            continue
        link = next((f for f in other.fields if f.type == FieldType.ref and f.ref_table == table.name), None)
        if link is not None:
            out.append((other, link))
    return out


def _label_field(spec: MiniAppSpec, table_name: str | None) -> str:
    table = _find_table(spec, table_name)
    if table is None:
        return "id"
    texts = [f for f in table.fields if f.type == FieldType.text]
    required = [f for f in texts if f.required]
    return (required or texts)[0].name if texts else "id"


def _pick(table: Table, names: list[str]) -> list[Field]:
    """Fields named in ``names``, in that order; unknown names are skipped."""
    by_name = {f.name: f for f in table.fields}
    return [by_name[n] for n in names if n in by_name]


def _view_of(spec: MiniAppSpec, table: str, kind: ViewKind) -> str | None:
    return next((v.name for v in spec.views if v.table == table and v.kind == kind), None)


def _find_table(spec: MiniAppSpec, name: str | None) -> Table | None:
    return next((t for t in spec.tables if t.name == name), None)

