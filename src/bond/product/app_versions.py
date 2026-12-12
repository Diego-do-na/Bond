"""Versiones de mini-apps y diff unificado de specs (docs/contratos-v2.md §3.9).

Lee directamente de `app_specs` (`storage.AppSpecRow`) sin requerir tablas
adicionales. El diff se genera con `difflib.unified_diff` sobre el JSON
canónico con llaves ordenadas (`sort_keys=True`), de modo que cada cambio de
campo, tabla, vista o semilla aparece de forma determinista y legible.
"""
from __future__ import annotations

import difflib
import json
from datetime import UTC, datetime
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from sqlalchemy import select

from bond.core import storage
from bond.core.models import Leak, MiniAppSpec
from bond.replace.compare import normalize_family

_CENTS = Decimal("0.01")

_TABLE_FAMILY_HINTS: tuple[tuple[str, str], ...] = (
    ("cotizaciones", "cotizador"),
    ("partidas", "cotizador"),
    ("movimientos", "inventario"),
    ("articulos", "inventario"),
    ("citas", "agenda"),
    ("gastos", "gastos_compartidos"),
    ("participantes", "gastos_compartidos"),
    ("suscripciones", "suscripciones"),
    ("miembros", "suscripciones"),
    ("categorias", "presupuesto"),
)


def canonical_json(spec: MiniAppSpec) -> str:
    """JSON determinista con llaves ordenadas para comparar versiones de una spec."""
    return json.dumps(spec.model_dump(mode="json"), indent=2, sort_keys=True, ensure_ascii=False) + "\n"


def spec_diff(spec_from: MiniAppSpec, spec_to: MiniAppSpec) -> dict[str, Any]:
    """Diff unificado entre dos `MiniAppSpec` ya cargadas."""
    lines_a = canonical_json(spec_from).splitlines(keepends=True)
    lines_b = canonical_json(spec_to).splitlines(keepends=True)
    unified = "".join(
        difflib.unified_diff(
            lines_a,
            lines_b,
            fromfile=f"{spec_from.id} v{spec_from.version}",
            tofile=f"{spec_to.id} v{spec_to.version}",
        )
    )
    return {"from": spec_from.version, "to": spec_to.version, "unified": unified}


def infer_family(spec: MiniAppSpec) -> str:
    """Infere la `AppFamily` v2 a partir del id o de las tablas de la spec."""
    spec_id = spec.id.lower()
    for prefix in (
        "gastos_compartidos",
        "suscripciones_familia",
        "suscripciones",
        "agenda_citas",
        "agenda",
        "cotizaciones",
        "cotizador",
        "inventario",
        "presupuesto",
    ):
        if spec_id == prefix or spec_id.startswith(f"{prefix}_") or spec_id.startswith(f"app-{prefix}"):
            return normalize_family(prefix)
    table_names = {t.name for t in spec.tables}
    for table_name, family in _TABLE_FAMILY_HINTS:
        if table_name in table_names:
            return family
    return "cotizador"


def _rows_for_app(app_id: str) -> list[storage.AppSpecRow]:
    with storage._transaction() as session:
        rows = list(
            session.scalars(
                select(storage.AppSpecRow)
                .where(storage.AppSpecRow.id == app_id)
                .order_by(storage.AppSpecRow.version.asc())
            )
        )
        session.expunge_all()
    return rows


def _all_app_rows() -> dict[str, list[storage.AppSpecRow]]:
    with storage._transaction() as session:
        rows = list(
            session.scalars(
                select(storage.AppSpecRow).order_by(storage.AppSpecRow.id.asc(), storage.AppSpecRow.version.asc())
            )
        )
        session.expunge_all()
    grouped: dict[str, list[storage.AppSpecRow]] = {}
    for row in rows:
        grouped.setdefault(row.id, []).append(row)
    return grouped


def _ensure_utc(ts: datetime) -> datetime:
    return ts if ts.tzinfo is not None else ts.replace(tzinfo=UTC)


def _version_timestamp(row: storage.AppSpecRow) -> datetime:
    if row.run_id:
        for event in storage.load_events(row.run_id):
            data = event.data or {}
            if (data.get("app_id") == row.id or data.get("spec_id") == row.id) and data.get("version") == row.version:
                return _ensure_utc(event.ts)
        run = storage.load_run(row.run_id)
        if run is not None:
            return _ensure_utc(run.created_at)
    return datetime.now(UTC)


def _summarize_change(prev: MiniAppSpec, curr: MiniAppSpec) -> str:
    prev_tables = {t.name: t for t in prev.tables}
    curr_tables = {t.name: t for t in curr.tables}

    added_tables = [name for name in curr_tables if name not in prev_tables]
    removed_tables = [name for name in prev_tables if name not in curr_tables]
    added_fields: list[tuple[str, str]] = []
    removed_fields: list[tuple[str, str]] = []
    for name, table in curr_tables.items():
        if name not in prev_tables:
            continue
        old_names = {f.name for f in prev_tables[name].fields}
        new_names = {f.name for f in table.fields}
        for fname in sorted(new_names - old_names):
            added_fields.append((name, fname))
        for fname in sorted(old_names - new_names):
            removed_fields.append((name, fname))

    parts: list[str] = []
    if added_tables:
        parts.append(f"Agregó tabla {', '.join(added_tables)}")
    if removed_tables:
        parts.append(f"Quitó tabla {', '.join(removed_tables)}")
    if len(added_fields) == 1:
        tname, fname = added_fields[0]
        parts.append(f"Agregó campo {fname} en {tname}")
    elif added_fields:
        parts.append(f"Agregó {len(added_fields)} campos")
    if len(removed_fields) == 1:
        tname, fname = removed_fields[0]
        parts.append(f"Quitó campo {fname} en {tname}")
    elif removed_fields:
        parts.append(f"Quitó {len(removed_fields)} campos")
    if not parts and prev.name != curr.name:
        parts.append(f"Renombró a {curr.name}")
    if not parts and prev.views != curr.views:
        parts.append("Actualizó vistas")
    if not parts and prev.seed != curr.seed:
        parts.append("Actualizó datos iniciales")
    return "; ".join(parts) if parts else f"Actualizó la versión {curr.version}"


def _source_leak(app_id: str, run_id: str | None) -> Leak | None:
    if not run_id:
        return None
    leaks = {lk.id: lk for lk in storage.load_leaks(run_id)}
    if not leaks:
        return None
    for action in storage.load_actions(run_id):
        payload = action.payload or {}
        if payload.get("spec_id") == app_id or payload.get("app_id") == app_id:
            if action.leak_id in leaks:
                return leaks[action.leak_id]
    return None


def list_versions(app_id: str) -> list[dict[str, Any]]:
    """Lista las versiones guardadas de `app_id` en orden ascendente."""
    rows = _rows_for_app(app_id)
    if not rows:
        raise LookupError(f"Mini-app desconocida: {app_id}")
    specs = [MiniAppSpec.model_validate_json(r.json) for r in rows]
    items: list[dict[str, Any]] = []
    for idx, (row, spec) in enumerate(zip(rows, specs)):
        if idx == 0:
            summary = "Primera versión creada por el constructor" if row.run_id else "Creada desde la plantilla"
            author = "builder"
        else:
            summary = _summarize_change(specs[idx - 1], spec)
            author = "user"
        items.append(
            {
                "version": row.version,
                "created_at": _version_timestamp(row),
                "summary": summary,
                "author": author,
            }
        )
    return items


def app_diff(app_id: str, from_version: int | None = None, to_version: int | None = None) -> dict[str, Any]:
    """Devuelve `SpecDiffText` (dict con llaves `from`, `to`, `unified`) entre dos versiones.

    Sin `from_version` ni `to_version`, compara las dos últimas versiones (o la
    única versión consigo misma si solo existe una).
    """
    rows = _rows_for_app(app_id)
    if not rows:
        raise LookupError(f"Mini-app desconocida: {app_id}")
    by_version = {r.version: MiniAppSpec.model_validate_json(r.json) for r in rows}
    versions = sorted(by_version)

    target_to = versions[-1] if to_version is None else to_version
    if target_to not in by_version:
        raise LookupError(f"Versión {target_to} no encontrada para {app_id}")

    if from_version is None:
        earlier = [v for v in versions if v < target_to]
        target_from = earlier[-1] if earlier else target_to
    else:
        target_from = from_version
        if target_from not in by_version:
            raise LookupError(f"Versión {target_from} no encontrada para {app_id}")

    return spec_diff(by_version[target_from], by_version[target_to])


def _card_from_rows(app_id: str, rows: list[storage.AppSpecRow]) -> dict[str, Any]:
    first, latest = rows[0], rows[-1]
    spec = MiniAppSpec.model_validate_json(latest.json)
    leak = _source_leak(app_id, latest.run_id or first.run_id)
    return {
        "id": spec.id,
        "name": spec.name,
        "description": spec.description,
        "family": infer_family(spec),
        "version": latest.version,
        "url": latest.url,
        "source_leak_id": leak.id if leak is not None else None,
        "saas_replaced": leak.merchant if leak is not None else None,
        "saas_annual": leak.annual_amount.quantize(_CENTS, rounding=ROUND_HALF_UP) if leak is not None else None,
        "created_at": _version_timestamp(first),
        "updated_at": _version_timestamp(latest),
    }


def app_card(app_id: str) -> dict[str, Any]:
    """Construye la tarjeta `AppCard` de la versión más reciente de `app_id`."""
    rows = _rows_for_app(app_id)
    if not rows:
        raise LookupError(f"Mini-app desconocida: {app_id}")
    return _card_from_rows(app_id, rows)


def list_apps() -> list[dict[str, Any]]:
    """Lista todas las mini-apps guardadas en `app_specs` (versión más reciente de cada una)."""
    grouped = _all_app_rows()
    return [_card_from_rows(app_id, rows) for app_id, rows in grouped.items()]


__all__ = [
    "app_card",
    "app_diff",
    "canonical_json",
    "infer_family",
    "list_apps",
    "list_versions",
    "spec_diff",
]
