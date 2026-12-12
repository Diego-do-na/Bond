"""Plantilla de mini-app: Presupuesto mensual alimentado por el workspace de Bond.

Siembra una fila por categoría de gasto con el monto real del último mes en el
workspace y una meta mensual editable (redondeada hacia arriba al múltiplo de
$100 para dar margen inicial). Si todavía no hay movimientos en el workspace,
siembra las categorías en $0.00 para que la app sea utilizable desde el inicio.
"""
from __future__ import annotations

import math
from decimal import ROUND_HALF_UP, Decimal

from bond.api.v2.schemas import CATEGORIES, Period
from bond.core.models import Field, FieldType, MiniAppSpec, Table, View, ViewKind
from bond.insights import categorize as cat
from bond.product import workspace

TEMPLATE_META = {
    "family": "presupuesto",
    "name": "Presupuesto",
    "description": "Topes por categoría con tu gasto real de Bond.",
    "fields_preview": ["categoría", "tope", "gastado", "disponible"],
    "saas_examples": ["YNAB", "Fintonic"],
    "uses_categories": True,
}

EXPENSE_CATEGORIES: tuple[str, ...] = tuple(c for c in CATEGORIES if c != "Ingresos")
_CENTS = Decimal("0.01")
_ZERO = Decimal("0.00")


def _money_str(value: Decimal) -> str:
    return str(value.quantize(_CENTS, rounding=ROUND_HALF_UP))


def _default_goal(spent: Decimal) -> Decimal:
    if spent <= 0:
        return _ZERO
    hundreds = math.ceil(float(spent) / 100.0)
    return Decimal(hundreds * 100).quantize(_CENTS)


def workspace_category_totals(period: Period | None = None) -> tuple[dict[str, Decimal], Period | None]:
    """Suma los cargos (amount > 0) por categoría en el último mes del workspace."""
    totals = {name: _ZERO for name in EXPENSE_CATEGORIES}
    try:
        selected = period or workspace.parse_period("month")
    except workspace.NoData:
        return totals, None
    txs = [tx for tx in workspace.transactions(selected) if tx.amount > 0]
    if not txs:
        return totals, selected
    for tx, result in zip(txs, cat.categorize_many(txs)):
        name = result["category"]
        if name in totals:
            totals[name] += tx.amount
        elif name != "Ingresos":
            totals["Otros"] += tx.amount
    return {k: v.quantize(_CENTS, rounding=ROUND_HALF_UP) for k, v in totals.items()}, selected


def build_spec(
    spec_id: str = "presupuesto",
    name: str | None = None,
    *,
    category_amounts: dict[str, Decimal] | None = None,
    period: Period | None = None,
) -> MiniAppSpec:
    """Construye el spec de Presupuesto sembrado con las categorías reales del workspace."""
    selected: Period | None = period
    if category_amounts is None:
        amounts, selected = workspace_category_totals(period)
    else:
        amounts = {cat_name: _ZERO for cat_name in EXPENSE_CATEGORIES}
        for cat_name, value in category_amounts.items():
            if cat_name != "Ingresos":
                amounts[cat_name] = Decimal(str(value)).quantize(_CENTS, rounding=ROUND_HALF_UP)

    period_note = f"Base: {selected.ref}" if selected is not None else "Sin movimientos aún"
    rows = []
    for idx, cat_name in enumerate(amounts, start=1):
        spent = amounts[cat_name]
        goal = _default_goal(spent)
        rows.append(
            {
                "id": idx,
                "categoria": cat_name,
                "gasto_mes": _money_str(spent),
                "meta": _money_str(goal),
                "notas": period_note,
            }
        )

    return MiniAppSpec(
        id=spec_id,
        name=name or "Presupuesto mensual",
        description="Topes por categoría alimentados con tu gasto real del mes en Bond.",
        version=1,
        tables=[
            Table(
                name="categorias",
                label="Categorías",
                fields=[
                    Field(name="categoria", label="Categoría", type=FieldType.text, required=True),
                    Field(name="gasto_mes", label="Gastado en el mes", type=FieldType.money, required=True),
                    Field(name="meta", label="Meta mensual", type=FieldType.money, required=True),
                    Field(
                        name="disponible",
                        label="Disponible",
                        type=FieldType.computed,
                        formula="meta-gasto_mes",
                    ),
                    Field(name="notas", label="Notas", type=FieldType.text),
                ],
            )
        ],
        views=[
            View(
                name="categorias_list",
                kind=ViewKind.list,
                table="categorias",
                columns=["categoria", "gasto_mes", "meta", "disponible"],
                title="Presupuesto mensual",
            ),
            View(
                name="categorias_form",
                kind=ViewKind.form,
                table="categorias",
                columns=["categoria", "gasto_mes", "meta", "notas"],
                title="Editar categoría",
            ),
            View(name="categorias_detail", kind=ViewKind.detail, table="categorias", columns=None, title="Detalle de categoría"),
        ],
        seed={"categorias": rows},
    )
