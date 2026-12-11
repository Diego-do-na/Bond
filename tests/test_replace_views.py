import json

import pytest

from bond.replace import views
from bond.replace.examples.cotizador import COTIZADOR, get_example
from bond.replace.views import nav, resolve_view


def by_name(items):
    return {i["name"]: i for i in items}


def test_nav_has_the_three_list_views():
    assert nav(COTIZADOR) == [
        {"view": "cotizaciones_list", "title": "Cotizaciones", "table": "cotizaciones"},
        {"view": "clientes_list", "title": "Clientes", "table": "clientes"},
        {"view": "productos_list", "title": "Productos", "table": "productos"},
    ]


def test_cotizaciones_form_has_partidas_subform():
    form = resolve_view(COTIZADOR, "cotizaciones_form")
    assert form["kind"] == "form" and form["submit_label"] == "Guardar"
    fields = by_name(form["fields"])
    assert list(fields) == ["cliente", "fecha", "notas", "estado"]
    assert fields["cliente"]["widget"] == "ref-picker"
    assert fields["cliente"]["ref_table"] == "clientes" and fields["cliente"]["ref_label_field"] == "nombre"
    assert fields["estado"]["widget"] == "select" and fields["estado"]["options"] == ["borrador", "enviada", "aceptada"]
    assert fields["fecha"]["widget"] == "date" and fields["fecha"]["required"] is True
    assert [t["name"] for t in form["totals"]] == ["subtotal", "iva", "total"]

    (sub,) = form["subforms"]
    assert sub["table"] == "partidas" and sub["ref_field"] == "cotizacion"
    sub_fields = by_name(sub["fields"])
    assert list(sub_fields) == ["producto", "cantidad", "precio_unitario"]  # no back-ref, no computed
    assert sub_fields["precio_unitario"]["widget"] == "money"
    assert sub_fields["producto"]["ref_table"] == "productos"
    assert sub["totals"] == [{"name": "total", "label": "Importe", "type": "money"}]


def test_productos_list_has_money_price_and_actions():
    view = resolve_view(COTIZADOR, "productos_list")
    columns = by_name(view["columns"])
    assert list(columns) == ["nombre", "precio", "unidad"]
    assert columns["precio"]["type"] == "money"
    assert view["search"] is True
    assert view["actions"] == [
        {"id": "nuevo", "label": "Nuevo", "view": "productos_form"},
        {"id": "ver", "label": "Ver", "view": "productos_form"},  # no detail view: falls back to the form
    ]


def test_default_list_columns_are_five_plain_plus_computed():
    spec = COTIZADOR.model_copy(deep=True)
    for view in spec.views:
        view.columns = None
    columns = [c["name"] for c in resolve_view(spec, "cotizaciones_list")["columns"]]
    assert columns == ["cliente", "fecha", "notas", "estado", "subtotal", "iva", "total"]
    types = {c["name"]: c["type"] for c in resolve_view(spec, "cotizaciones_list")["columns"]}
    assert types["total"] == "money"


def test_detail_has_sections_children_and_print():
    view = resolve_view(COTIZADOR, "cotizaciones_detail")
    assert [s["title"] for s in view["sections"]] == ["Datos", "Totales"]
    assert [f["name"] for f in view["sections"][1]["fields"]] == ["subtotal", "iva", "total"]
    (child,) = view["children"]
    assert child["table"] == "partidas" and child["ref_field"] == "cotizacion"
    assert [c["name"] for c in child["columns"]] == ["producto", "cantidad", "precio_unitario", "total"]
    assert {"id": "imprimir", "label": "Imprimir"} in view["actions"]


def test_other_families_resolve_and_are_json():
    for family in ("agenda", "inventario", "crm", "formularios"):
        spec = get_example(family)
        assert nav(spec)
        for view in spec.views:
            json.dumps(resolve_view(spec, view.name))


def test_unknown_view_raises():
    with pytest.raises(LookupError):
        resolve_view(COTIZADOR, "no_existe")


def test_docstring_json_matches_real_output():
    doc = views.__doc__
    start = doc.index("JSON equal to the real output::\n") + len("JSON equal to the real output::\n")
    documented = json.loads(doc[start:])
    actual = {
        "nav": nav(COTIZADOR),
        **{name: resolve_view(COTIZADOR, name)
           for name in ("cotizaciones_list", "cotizaciones_form", "cotizaciones_detail")},
    }
    assert documented == actual
