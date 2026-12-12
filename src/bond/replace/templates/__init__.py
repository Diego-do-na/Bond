"""Catálogo de plantillas de mini-apps v2 (docs/spec-v2.md §3.4).

Cada plantilla produce un ``MiniAppSpec`` válido para ``bond.replace.validator``
y listo para materializarse en el runtime local. ``presupuesto`` se siembra con
las categorías y montos reales del último mes del workspace.
"""
from __future__ import annotations

from collections.abc import Callable
from typing import Any

from bond.core.models import MiniAppSpec
from bond.replace.examples.cotizador import COTIZADOR
from bond.replace.generator import new_spec_id
from bond.replace.templates import (
    agenda_citas,
    gastos_compartidos,
    inventario,
    presupuesto,
    suscripciones_familia,
)

COTIZADOR_META = {
    "family": "cotizador",
    "name": "Cotizador",
    "description": "Clientes, conceptos, IVA, descuentos y PDF de la cotización.",
    "fields_preview": ["cliente", "concepto", "cantidad", "precio", "iva", "total"],
    "saas_examples": ["Alegra", "Bind ERP"],
    "uses_categories": False,
}


def _build_cotizador(spec_id: str = "cotizador", name: str | None = None) -> MiniAppSpec:
    updates: dict[str, Any] = {"id": spec_id, "version": 1}
    if name:
        updates["name"] = name
    return COTIZADOR.model_copy(deep=True, update=updates)


_CATALOG: list[tuple[dict[str, Any], Callable[..., MiniAppSpec]]] = [
    (COTIZADOR_META, _build_cotizador),
    (inventario.TEMPLATE_META, inventario.build_spec),
    (agenda_citas.TEMPLATE_META, agenda_citas.build_spec),
    (gastos_compartidos.TEMPLATE_META, gastos_compartidos.build_spec),
    (suscripciones_familia.TEMPLATE_META, suscripciones_familia.build_spec),
    (presupuesto.TEMPLATE_META, presupuesto.build_spec),
]

_BY_FAMILY: dict[str, tuple[dict[str, Any], Callable[..., MiniAppSpec]]] = {
    meta["family"]: (meta, builder) for meta, builder in _CATALOG
}

FAMILIES: tuple[str, ...] = tuple(_BY_FAMILY)


def list_templates() -> list[dict[str, Any]]:
    """Devuelve los metadatos de todas las plantillas en orden estable."""
    return [dict(meta) for meta, _ in _CATALOG]


def build_template(family: str, *, name: str | None = None, spec_id: str | None = None) -> MiniAppSpec:
    """Construye un ``MiniAppSpec`` válido para ``family`` (con id único si no se da)."""
    if family not in _BY_FAMILY:
        raise ValueError(f"Plantilla desconocida: {family!r}")
    _, builder = _BY_FAMILY[family]
    clean_name = name.strip() if isinstance(name, str) and name.strip() else None
    resolved_id = spec_id or new_spec_id(family)
    return builder(spec_id=resolved_id, name=clean_name)


__all__ = ["FAMILIES", "build_template", "list_templates"]
