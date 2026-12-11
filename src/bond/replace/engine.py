"""Materialize a ``MiniAppSpec`` into real SQLAlchemy tables (SPEC 5.6, ``engine``).

Table names
    Each spec table becomes ``app_{spec.id}_{table.name}``; e.g. the cotizador's
    ``partidas`` table is ``app_cotizador_partidas``.

System columns (every table)
    ``id``          Integer primary key, autoincrement.
    ``created_at``  DateTime(timezone=True), set on insert (UTC).
    ``updated_at``  DateTime(timezone=True), set on insert and refreshed on update.
    Field names ``id``, ``created_at`` and ``updated_at`` are reserved.

Field type mapping
    ============  =========================================================
    FieldType     Column
    ============  =========================================================
    text          String
    number        Numeric(18, 4)
    money         Numeric(18, 2)
    date          Date
    bool          Boolean
    select        String (options are validated by crud, not the database)
    ref           Integer, ForeignKey to ``app_{spec.id}_{ref_table}.id``
    computed      not persisted; calculated on read (see ``formulas``)
    ============  =========================================================

Every field column is nullable: ``required`` is enforced by crud, so columns
added later to tables that already hold rows never break.

Idempotence and migration
    ``materialize`` creates only missing tables. For an existing table it adds
    the columns the spec has and the database lacks with ``ALTER TABLE ... ADD
    COLUMN`` (works on SQLite and Postgres). It never drops or alters columns,
    so removed fields keep their data.

SQLite note: SQLite has no native decimal; SQLAlchemy stores Numeric as a float
and rounds back to the column scale on read, which is exact for 2-decimal money.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timezone
from decimal import Decimal

from sqlalchemy import (
    Boolean,
    Column,
    Date,
    DateTime,
    Engine,
    ForeignKey,
    Integer,
    MetaData,
    Numeric,
    String,
    Table,
    create_engine,
    func,
    inspect,
    select,
    text,
)
from sqlalchemy.schema import CreateColumn

from bond.core.models import Field, FieldType, MiniAppSpec

RESERVED_COLUMNS = frozenset({"id", "created_at", "updated_at"})

_SIMPLE_TYPES = {
    FieldType.text: String,
    FieldType.number: lambda: Numeric(18, 4),
    FieldType.money: lambda: Numeric(18, 2),
    FieldType.date: Date,
    FieldType.bool: Boolean,
    FieldType.select: String,
}


@dataclass
class AppDB:
    """A materialized mini-app: its spec, SQLAlchemy metadata and tables by spec table name."""

    spec: MiniAppSpec
    metadata: MetaData
    tables: dict[str, Table]
    engine: Engine


def table_name(spec_id: str, table: str) -> str:
    """Physical name of a spec table: ``app_{spec_id}_{table}``."""
    return f"app_{spec_id}_{table}"


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _column(spec: MiniAppSpec, field: Field) -> Column | None:
    if field.type == FieldType.computed:
        return None
    if field.name in RESERVED_COLUMNS:
        raise ValueError(f"field name '{field.name}' is reserved")
    if field.type == FieldType.ref:
        known = {t.name for t in spec.tables}
        if not field.ref_table or field.ref_table not in known:
            raise ValueError(f"field '{field.name}' references unknown table '{field.ref_table}'")
        target = table_name(spec.id, field.ref_table)
        return Column(field.name, Integer, ForeignKey(f"{target}.id"), nullable=True)
    return Column(field.name, _SIMPLE_TYPES[field.type](), nullable=True)


def build_metadata(spec: MiniAppSpec) -> tuple[MetaData, dict[str, Table]]:
    """Build (without touching any database) the metadata and tables for ``spec``."""
    metadata = MetaData()
    tables: dict[str, Table] = {}
    for t in spec.tables:
        columns = [
            Column("id", Integer, primary_key=True, autoincrement=True),
            Column("created_at", DateTime(timezone=True), nullable=False, default=_utcnow),
            Column("updated_at", DateTime(timezone=True), nullable=False, default=_utcnow,
                   onupdate=_utcnow),
        ]
        columns += [c for c in (_column(spec, f) for f in t.fields) if c is not None]
        tables[t.name] = Table(table_name(spec.id, t.name), metadata, *columns)
    return metadata, tables


def _add_missing_columns(engine: Engine, tables: dict[str, Table], existing: set[str]) -> None:
    inspector = inspect(engine)
    preparer = engine.dialect.identifier_preparer
    with engine.begin() as conn:
        for table in tables.values():
            if table.name not in existing:
                continue
            present = {c["name"] for c in inspector.get_columns(table.name)}
            for column in table.columns:
                if column.name in present:
                    continue
                ddl = str(CreateColumn(column).compile(dialect=engine.dialect))
                conn.execute(text(f"ALTER TABLE {preparer.quote(table.name)} ADD COLUMN {ddl}"))


def materialize(spec: MiniAppSpec, engine: Engine | str) -> AppDB:
    """Create (or migrate) the tables of ``spec`` in ``engine``; idempotent.

    ``engine`` may be an ``Engine`` or a database URL. Missing tables are
    created; existing ones only gain the columns they lack.
    """
    if isinstance(engine, str):
        engine = create_engine(engine)
    metadata, tables = build_metadata(spec)
    existing = set(inspect(engine).get_table_names())
    metadata.create_all(engine, checkfirst=True)
    _add_missing_columns(engine, tables, existing)
    return AppDB(spec=spec, metadata=metadata, tables=tables, engine=engine)


def _dependency_order(spec: MiniAppSpec) -> list[str]:
    """Spec tables ordered so a table comes after the tables its refs point to.

    Self-references are ignored; tables in a ref cycle keep spec order at the end.
    """
    deps = {
        t.name: {f.ref_table for f in t.fields
                 if f.type == FieldType.ref and f.ref_table and f.ref_table != t.name}
        for t in spec.tables
    }
    order: list[str] = []
    pending = [t.name for t in spec.tables]
    while pending:
        ready = [n for n in pending if deps[n] <= set(order)]
        if not ready:
            order += pending
            break
        order += ready
        pending = [n for n in pending if n not in ready]
    return order


def _coerce(field: Field, value):
    if value is None:
        return None
    t = field.type
    if t in (FieldType.number, FieldType.money):
        d = value if isinstance(value, Decimal) else Decimal(str(value))
        return d.quantize(Decimal("0.01")) if t == FieldType.money else d
    if t == FieldType.date:
        return value if isinstance(value, date) else date.fromisoformat(str(value))
    if t == FieldType.bool:
        if isinstance(value, str):
            return value.strip().lower() in {"1", "true", "si", "sí", "yes", "verdadero"}
        return bool(value)
    if t == FieldType.ref:
        return int(value)
    return str(value)


def load_seed(appdb: AppDB, seed: dict[str, list[dict]] | None = None) -> dict[str, int]:
    """Insert ``seed`` (default: ``appdb.spec.seed``) respecting ref dependencies.

    Rows may carry an explicit ``id`` (refs point to those ids). Values for
    computed fields are ignored; unknown keys raise ``ValueError``. Strings are
    coerced per field type (money/number to Decimal, date from ISO). Returns the
    number of rows inserted per spec table.
    """
    seed = appdb.spec.seed if seed is None else seed
    spec_tables = {t.name: t for t in appdb.spec.tables}
    unknown = set(seed) - set(spec_tables)
    if unknown:
        raise ValueError(f"seed has unknown tables: {sorted(unknown)}")
    counts: dict[str, int] = {}
    with appdb.engine.begin() as conn:
        for name in _dependency_order(appdb.spec):
            rows = seed.get(name) or []
            if not rows:
                continue
            fields = {f.name: f for f in spec_tables[name].fields}
            table = appdb.tables[name]
            values = []
            for row in rows:
                out = {}
                for key, value in row.items():
                    if key == "id":
                        out["id"] = int(value)
                        continue
                    field = fields.get(key)
                    if field is None:
                        raise ValueError(f"seed row for '{name}' has unknown field '{key}'")
                    if field.type == FieldType.computed:
                        continue
                    out[key] = _coerce(field, value)
                values.append(out)
            for out in values:
                conn.execute(table.insert().values(**out))
            counts[name] = len(values)
            if conn.dialect.name == "postgresql" and any("id" in v for v in values):
                max_id = conn.execute(select(func.max(table.c.id))).scalar()
                conn.execute(
                    text("SELECT setval(pg_get_serial_sequence(:t, 'id'), :v)"),
                    {"t": table.name, "v": max_id},
                )
    return counts


def drop_app(appdb: AppDB) -> None:
    """Drop every table of the app. For tests only: it deletes data."""
    appdb.metadata.drop_all(appdb.engine)
