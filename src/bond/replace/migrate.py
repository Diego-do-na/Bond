"""Migrate a materialized mini-app from one spec version to the next.

``plan_migration(old, new, *, dialect=None) -> list[str]``
    The SQL that ``apply_migration`` will run, for showing or logging:
    ``CREATE TABLE`` for tables that are new in ``new`` and ``ALTER TABLE ...
    ADD COLUMN`` for fields that are new in an existing table. Compiled for
    ``dialect`` (default SQLite). Nothing is ever dropped or altered: a field
    removed with ``nl_edit`` is only hidden, and its column keeps the data.
    Computed fields have no column.

``apply_migration(appdb, old, new) -> AppDB``
    Checks that ``new`` is the same app (``id``) with a higher ``version`` and
    that it is valid (``validator.assert_valid``), then calls
    ``engine.materialize(new, appdb.engine)``, which creates missing tables and
    adds missing columns. Returns the new ``AppDB``. Raises
    ``SpecValidationError`` before touching the database if a check fails.
"""

from __future__ import annotations

from sqlalchemy.dialects import sqlite
from sqlalchemy.engine import Dialect
from sqlalchemy.schema import CreateColumn, CreateTable

from bond.core.models import MiniAppSpec
from bond.replace.engine import AppDB, build_metadata, materialize
from bond.replace.validator import SpecValidationError, ValidationError, assert_valid

__all__ = ["apply_migration", "plan_migration"]


def plan_migration(old: MiniAppSpec, new: MiniAppSpec, *, dialect: Dialect | None = None) -> list[str]:
    """SQL statements (CREATE TABLE / ADD COLUMN) to go from ``old`` to ``new``."""
    dialect = dialect or sqlite.dialect()
    _, new_tables = build_metadata(new)
    _, old_tables = build_metadata(old) if old.id == new.id else ({}, {})
    preparer = dialect.identifier_preparer
    statements: list[str] = []
    for name, table in new_tables.items():
        before = old_tables.get(name)
        if before is None:
            statements.append(str(CreateTable(table).compile(dialect=dialect)).strip())
            continue
        existing = {c.name for c in before.columns}
        for column in table.columns:
            if column.name not in existing:
                ddl = str(CreateColumn(column).compile(dialect=dialect))
                statements.append(f"ALTER TABLE {preparer.quote(table.name)} ADD COLUMN {ddl}")
    return statements


def apply_migration(appdb: AppDB, old: MiniAppSpec, new: MiniAppSpec) -> AppDB:
    """Validate ``new`` and materialize it on ``appdb``'s engine (adds only)."""
    errors = []
    if new.id != old.id:
        errors.append(ValidationError("id", "La versión nueva debe ser de la misma mini-app."))
    if new.version <= old.version:
        errors.append(ValidationError("version", "La versión nueva debe ser mayor que la actual."))
    if errors:
        raise SpecValidationError(errors)
    assert_valid(new)
    return materialize(new, appdb.engine)
