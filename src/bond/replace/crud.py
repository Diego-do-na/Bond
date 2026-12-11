"""Generic CRUD over a materialized mini-app (``engine.AppDB``), with validation.

Signatures (``table`` is the spec table name, e.g. ``"cotizaciones"``)::

    list_rows(appdb, table, *, q=None, limit=100, offset=0) -> list[dict]
    count_rows(appdb, table, *, q=None) -> int
    get_row(appdb, table, row_id) -> dict
    create_row(appdb, table, data: dict) -> dict
    update_row(appdb, table, row_id, data: dict) -> dict
    delete_row(appdb, table, row_id) -> None

Writing
    ``data`` maps field names to values. Keys ``id``, ``created_at``,
    ``updated_at`` and computed fields are ignored. ``create_row`` checks every
    field; ``update_row`` only the keys given (a partial update). Rules per
    ``Field``:

    * ``required``: present and not ``None`` / ``""`` (on update, cannot be
      emptied).
    * ``text``: a string. ``number``: a finite number or numeric string.
      ``money``: same, at most 2 decimals. ``date``: a ``date`` or ISO
      ``YYYY-MM-DD``. ``bool``: a bool, 0/1 or "true"/"false"/"sí"/"no".
    * ``select``: one of ``options``.
    * ``ref``: the id of an existing row of ``ref_table``.

    Unknown keys are errors. ``delete_row`` refuses to delete a row that other
    rows still point to through a ``ref``.

Reading
    Rows come back as JSON-ready dicts: ``id``, every field and the system
    columns. Computed fields are calculated with ``formulas.evaluate``, in
    dependency order, including ``sum(child.field)`` over the child rows that
    point to this row (child computed fields are calculated first). A formula
    that cannot be evaluated gives ``None``. ``q`` searches (case-insensitive
    substring) over ``text`` fields; rows are ordered by ``id``.

Serialization
    ``money`` and ``computed`` -> string with 2 decimals (half up), e.g.
    ``"1624.00"``. ``number`` -> string with 2 decimals, or with up to 4 when it
    has them (``"2.50"``, ``"0.1250"`` -> ``"0.125"``). ``date`` and datetimes ->
    ISO strings. ``ref`` and ``id`` -> int. ``bool`` -> bool.

Errors
    ``ValidationError`` (a ``ValueError``): ``errors`` is a list of
    ``{"field": name, "message": "texto en español"}``; ``str(exc)`` joins them
    as ``"Etiqueta: mensaje; ..."``. All problems of one write are reported
    together.
    ``NotFoundError`` (a ``LookupError``): unknown table or row id.
    Messages never include the submitted values.
"""

from __future__ import annotations

from datetime import date, datetime
from decimal import ROUND_HALF_UP, Decimal, DecimalException
from typing import Any

from sqlalchemy import func, or_, select

from bond.core.models import Field, FieldType
from bond.core.models import Table as SpecTable
from bond.replace import formulas
from bond.replace.engine import RESERVED_COLUMNS, AppDB

__all__ = [
    "MAX_LIMIT",
    "NotFoundError",
    "ValidationError",
    "count_rows",
    "create_row",
    "delete_row",
    "get_row",
    "list_rows",
    "update_row",
]

MAX_LIMIT = 500
_CENT = Decimal("0.01")
_TRUE = {"1", "true", "si", "sí", "yes", "verdadero"}
_FALSE = {"0", "false", "no", "falso"}


class ValidationError(ValueError):
    """Invalid data for a write. ``errors``: ``[{"field", "message"}]``."""

    def __init__(self, errors: list[dict[str, str]], labels: dict[str, str] | None = None) -> None:
        self.errors = errors
        labels = labels or {}
        super().__init__("; ".join(f"{labels.get(e['field'], e['field'])}: {e['message']}" for e in errors))


class NotFoundError(LookupError):
    """Unknown table or row."""


# --- reading ----------------------------------------------------------------------


def list_rows(appdb: AppDB, table: str, *, q: str | None = None, limit: int = 100, offset: int = 0) -> list[dict]:
    """Rows of ``table`` ordered by id, optionally filtered by ``q``."""
    spec_table, sa_table = _table(appdb, table)
    limit = max(1, min(int(limit), MAX_LIMIT))
    offset = max(0, int(offset))
    query = select(sa_table).order_by(sa_table.c.id).limit(limit).offset(offset)
    condition = _search(spec_table, sa_table, q)
    if condition is not None:
        query = query.where(condition)
    with appdb.engine.connect() as conn:
        rows = [dict(r._mapping) for r in conn.execute(query)]
        rows = _with_computed(appdb, conn, spec_table, rows)
    return [_serialize(spec_table, r) for r in rows]


def count_rows(appdb: AppDB, table: str, *, q: str | None = None) -> int:
    """How many rows ``list_rows`` would return without ``limit``/``offset``."""
    spec_table, sa_table = _table(appdb, table)
    query = select(func.count()).select_from(sa_table)
    condition = _search(spec_table, sa_table, q)
    if condition is not None:
        query = query.where(condition)
    with appdb.engine.connect() as conn:
        return int(conn.execute(query).scalar() or 0)


def get_row(appdb: AppDB, table: str, row_id: int) -> dict:
    """One row with its computed fields; ``NotFoundError`` if it does not exist."""
    spec_table, sa_table = _table(appdb, table)
    with appdb.engine.connect() as conn:
        found = conn.execute(select(sa_table).where(sa_table.c.id == _id(row_id))).first()
        if found is None:
            raise NotFoundError(f"No existe el registro {row_id} en {spec_table.label}.")
        row = _with_computed(appdb, conn, spec_table, [dict(found._mapping)])[0]
    return _serialize(spec_table, row)


# --- writing ----------------------------------------------------------------------


def create_row(appdb: AppDB, table: str, data: dict) -> dict:
    """Validate and insert ``data``; returns the stored row."""
    spec_table, sa_table = _table(appdb, table)
    with appdb.engine.begin() as conn:
        values = _validate(appdb, conn, spec_table, data, partial=False)
        new_id = conn.execute(sa_table.insert().values(**values)).inserted_primary_key[0]
    return get_row(appdb, table, new_id)


def update_row(appdb: AppDB, table: str, row_id: int, data: dict) -> dict:
    """Validate and apply the keys of ``data`` to row ``row_id``; returns the row."""
    spec_table, sa_table = _table(appdb, table)
    row_id = _id(row_id)
    with appdb.engine.begin() as conn:
        if conn.execute(select(sa_table.c.id).where(sa_table.c.id == row_id)).first() is None:
            raise NotFoundError(f"No existe el registro {row_id} en {spec_table.label}.")
        values = _validate(appdb, conn, spec_table, data, partial=True)
        if values:
            conn.execute(sa_table.update().where(sa_table.c.id == row_id).values(**values))
    return get_row(appdb, table, row_id)


def delete_row(appdb: AppDB, table: str, row_id: int) -> None:
    """Delete row ``row_id``, unless other rows still reference it."""
    spec_table, sa_table = _table(appdb, table)
    row_id = _id(row_id)
    with appdb.engine.begin() as conn:
        if conn.execute(select(sa_table.c.id).where(sa_table.c.id == row_id)).first() is None:
            raise NotFoundError(f"No existe el registro {row_id} en {spec_table.label}.")
        errors = []
        for other in appdb.spec.tables:
            for field in other.fields:
                if field.type == FieldType.ref and field.ref_table == table:
                    column = appdb.tables[other.name].c[field.name]
                    used = conn.execute(select(func.count()).where(column == row_id)).scalar()
                    if used:
                        errors.append({
                            "field": "id",
                            "message": f"No se puede borrar: lo usan {used} registro(s) de {other.label}.",
                        })
        if errors:
            raise ValidationError(errors, {"id": spec_table.label})
        conn.execute(sa_table.delete().where(sa_table.c.id == row_id))


# --- validation -------------------------------------------------------------------


def _validate(appdb: AppDB, conn, spec_table: SpecTable, data: dict, *, partial: bool) -> dict:
    if not isinstance(data, dict):
        raise ValidationError([{"field": "datos", "message": "Se esperaba un objeto con los campos."}])
    fields = {f.name: f for f in spec_table.fields}
    labels = {f.name: f.label for f in spec_table.fields}
    errors: list[dict[str, str]] = []
    values: dict[str, Any] = {}

    for key in data:
        if key not in fields and key not in RESERVED_COLUMNS:
            errors.append({"field": key, "message": "Campo desconocido."})

    for field in spec_table.fields:
        if field.type == FieldType.computed:
            continue
        if partial and field.name not in data:
            continue
        raw = data.get(field.name)
        if raw is None or (isinstance(raw, str) and not raw.strip()):
            if field.required:
                errors.append({"field": field.name, "message": "Es obligatorio."})
            elif field.name in data:
                values[field.name] = None
            continue
        try:
            values[field.name] = _coerce(appdb, conn, field, raw)
        except ValueError as exc:
            errors.append({"field": field.name, "message": str(exc)})

    if errors:
        raise ValidationError(errors, labels)
    return values


def _coerce(appdb: AppDB, conn, field: Field, raw: Any) -> Any:
    t = field.type
    if t == FieldType.text:
        if not isinstance(raw, str):
            raise ValueError("Debe ser texto.")
        return raw.strip()
    if t in (FieldType.number, FieldType.money):
        value = _decimal(raw)
        if t == FieldType.money:
            if value.as_tuple().exponent < -2 and value != value.quantize(_CENT):
                raise ValueError("Debe tener como máximo 2 decimales.")
            return value.quantize(_CENT)
        return value
    if t == FieldType.date:
        if isinstance(raw, datetime):
            return raw.date()
        if isinstance(raw, date):
            return raw
        try:
            return date.fromisoformat(str(raw).strip())
        except ValueError:
            raise ValueError("Debe ser una fecha AAAA-MM-DD.") from None
    if t == FieldType.bool:
        if isinstance(raw, bool):
            return raw
        text = str(raw).strip().lower()
        if text in _TRUE:
            return True
        if text in _FALSE:
            return False
        raise ValueError("Debe ser sí o no.")
    if t == FieldType.select:
        if not isinstance(raw, str) or raw not in (field.options or []):
            raise ValueError(f"Debe ser una de estas opciones: {', '.join(field.options or [])}.")
        return raw
    if t == FieldType.ref:
        try:
            target_id = _id(raw)
        except NotFoundError:
            raise ValueError("Debe ser el id de un registro.") from None
        target = appdb.tables[field.ref_table]
        if conn.execute(select(target.c.id).where(target.c.id == target_id)).first() is None:
            label = next((t.label for t in appdb.spec.tables if t.name == field.ref_table), field.ref_table)
            raise ValueError(f"No existe ese registro en {label}.")
        return target_id
    raise ValueError("Tipo de campo no editable.")


def _decimal(raw: Any) -> Decimal:
    try:
        value = Decimal("NaN") if isinstance(raw, bool) else Decimal(str(raw).strip())
    except DecimalException:
        raise ValueError("Debe ser un número.") from None
    if not value.is_finite():
        raise ValueError("Debe ser un número.")
    return value


def _id(raw: Any) -> int:
    if isinstance(raw, bool):
        raise NotFoundError("Id inválido.")
    try:
        value = int(str(raw).strip())
    except ValueError:
        raise NotFoundError("Id inválido.") from None
    if value < 1:
        raise NotFoundError("Id inválido.")
    return value


# --- computed fields --------------------------------------------------------------


def _with_computed(appdb: AppDB, conn, spec_table: SpecTable, rows: list[dict]) -> list[dict]:
    """Fill in the computed fields of ``rows`` (raw DB rows of ``spec_table``)."""
    computed = [f for f in spec_table.fields if f.type == FieldType.computed and f.formula]
    if not computed or not rows:
        return rows
    parsed: dict[str, Any] = {}
    deps: dict[str, set[str]] = {}
    for field in computed:
        try:
            parsed[field.name] = formulas.parse(field.formula)
            deps[field.name] = formulas.fields_referenced(field.formula)
        except formulas.FormulaError:
            parsed[field.name] = None
            deps[field.name] = set()

    children = _children(appdb, conn, spec_table, deps, [r["id"] for r in rows])
    order = _computed_order(computed, deps)
    for row in rows:
        kids = {name: by_parent.get(row["id"], []) for name, by_parent in children.items()}
        for field in order:
            ast = parsed[field.name]
            try:
                row[field.name] = None if ast is None else formulas.evaluate(ast, row, kids)
            except formulas.FormulaError:
                row[field.name] = None
    return rows


def _children(appdb: AppDB, conn, spec_table: SpecTable, deps: dict[str, set[str]], ids: list[int]
              ) -> dict[str, dict[int, list[dict]]]:
    """Child rows (computed filled in) of each table used in ``sum()``, by parent id."""
    child_names = {ref.split(".", 1)[0] for refs in deps.values() for ref in refs if "." in ref}
    spec_tables = {t.name: t for t in appdb.spec.tables}
    result: dict[str, dict[int, list[dict]]] = {}
    for name in child_names:
        child = spec_tables.get(name)
        if child is None:
            continue
        link = next((f for f in child.fields if f.type == FieldType.ref and f.ref_table == spec_table.name), None)
        if link is None:
            continue
        sa_child = appdb.tables[name]
        query = select(sa_child).where(sa_child.c[link.name].in_(ids)).order_by(sa_child.c.id)
        rows = _with_computed(appdb, conn, child, [dict(r._mapping) for r in conn.execute(query)])
        grouped: dict[int, list[dict]] = {}
        for row in rows:
            grouped.setdefault(row[link.name], []).append(row)
        result[name] = grouped
    return result


def _computed_order(computed: list[Field], deps: dict[str, set[str]]) -> list[Field]:
    """Computed fields ordered so each comes after the computed fields it reads."""
    names = {f.name for f in computed}
    done: set[str] = set()
    order: list[Field] = []
    pending = list(computed)
    while pending:
        ready = [f for f in pending if (deps[f.name] & names) <= done]
        if not ready:  # a cycle: the validator rejects these; keep spec order
            order += pending
            break
        order += ready
        done |= {f.name for f in ready}
        pending = [f for f in pending if f.name not in done]
    return order


# --- helpers ----------------------------------------------------------------------


def _table(appdb: AppDB, table: str):
    spec_table = next((t for t in appdb.spec.tables if t.name == table), None)
    if spec_table is None or table not in appdb.tables:
        raise NotFoundError(f"La mini-app no tiene la tabla {table!r}.")
    return spec_table, appdb.tables[table]


def _search(spec_table: SpecTable, sa_table, q: str | None):
    text = (q or "").strip().lower()
    if not text:
        return None
    columns = [sa_table.c[f.name] for f in spec_table.fields if f.type == FieldType.text]
    if not columns:
        return sa_table.c.id.is_(None)  # nothing to search: no matches
    return or_(*(func.lower(c).contains(text, autoescape=True) for c in columns))


def _serialize(spec_table: SpecTable, row: dict) -> dict:
    types = {f.name: f.type for f in spec_table.fields}
    out: dict[str, Any] = {}
    for key, value in row.items():
        kind = types.get(key)
        if value is None:
            out[key] = None
        elif kind in (FieldType.money, FieldType.computed):
            out[key] = str(Decimal(value).quantize(_CENT, rounding=ROUND_HALF_UP))
        elif kind == FieldType.number:
            out[key] = _number(Decimal(value))
        elif isinstance(value, datetime | date):
            out[key] = value.isoformat()
        elif isinstance(value, Decimal):
            out[key] = str(value)
        else:
            out[key] = value
    return out


def _number(value: Decimal) -> str:
    """2 decimals, or up to 4 when the value needs them."""
    two = value.quantize(_CENT, rounding=ROUND_HALF_UP)
    if two == value:
        return str(two)
    return str(value.quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP).normalize())
