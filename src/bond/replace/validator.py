"""Validity rules for a MiniAppSpec. Messages are in Spanish: the UI shows them.

Rules:

1. A spec has at least 1 and at most 8 tables.
2. Table names are snake_case (ASCII) and unique.
3. A table has at least 1 and at most 30 fields.
4. Field names are snake_case (ASCII) and unique within their table.
5. A ``ref`` field names an existing table in ``ref_table``.
6. A ``select`` field has a non-empty list of non-blank ``options``.
7. A ``computed`` field has a formula that ``formulas.parse`` accepts.
8. A formula only reads fields of its own row, or ``sum(child.field)`` where
   ``child`` is a table with a ``ref`` field pointing back to this table.
9. Computed fields do not depend on each other in a cycle.
10. View names are unique, each view shows an existing table and its
    ``columns``, if given, are fields of that table.
11. The first table (the main one) has at least one ``list`` and one ``form`` view.
12. ``seed`` keys are existing tables and its rows only use fields of that
    table, plus the implicit ``id``. Seed values are not checked.
"""

import re
from collections import Counter
from dataclasses import dataclass

from bond.core.models import FieldType, MiniAppSpec, Table, ViewKind
from bond.replace.formulas import FormulaError, fields_referenced

MAX_TABLES = 8
MAX_FIELDS = 30

_SNAKE_CASE = re.compile(r"[a-z][a-z0-9]*(?:_[a-z0-9]+)*")

# (table name, field name) of a computed field
_Key = tuple[str, str]


@dataclass(frozen=True)
class ValidationError:
    """One broken rule: ``path`` locates it, ``message`` explains it in Spanish."""

    path: str
    message: str


class SpecValidationError(ValueError):
    """Raised by ``assert_valid``; ``errors`` holds every broken rule."""

    def __init__(self, errors: list[ValidationError]):
        super().__init__("; ".join(f"{e.path}: {e.message}" for e in errors))
        self.errors = errors


def validate(spec: MiniAppSpec) -> list[ValidationError]:
    """Return every broken rule of ``spec``; an empty list means it is valid."""
    errors: list[ValidationError] = []

    def error(path: str, message: str) -> None:
        errors.append(ValidationError(path, message))

    tables = {t.name: t for t in spec.tables}

    if not spec.tables:
        error("tables", "La mini-app necesita al menos una tabla.")
    elif len(spec.tables) > MAX_TABLES:
        error("tables", f"Hay {len(spec.tables)} tablas; el máximo es {MAX_TABLES}.")
    for name, count in Counter(t.name for t in spec.tables).items():
        if count > 1:
            error(f"tables.{name}", f"El nombre de tabla «{name}» está repetido.")

    graph: dict[_Key, set[_Key]] = {}
    for table in spec.tables:
        _check_table(table, tables, graph, error)
    _check_cycles(graph, error)
    _check_views(spec, tables, error)
    _check_seed(spec, tables, error)
    return errors


def assert_valid(spec: MiniAppSpec) -> None:
    """Raise ``SpecValidationError`` if ``spec`` breaks any rule."""
    errors = validate(spec)
    if errors:
        raise SpecValidationError(errors)


def _check_name(name: str, what: str, path: str, error) -> None:
    if not _SNAKE_CASE.fullmatch(name):
        error(path, f"El nombre de {what} «{name}» debe ir en snake_case: "
                    "minúsculas sin acentos, números y guiones bajos, empezando con letra.")


def _check_table(table: Table, tables: dict[str, Table], graph: dict[_Key, set[_Key]], error) -> None:
    path = f"tables.{table.name}"
    _check_name(table.name, "tabla", path, error)
    if not table.fields:
        error(path, f"La tabla «{table.name}» necesita al menos un campo.")
    elif len(table.fields) > MAX_FIELDS:
        error(path, f"La tabla «{table.name}» tiene {len(table.fields)} campos; el máximo es {MAX_FIELDS}.")
    for name, count in Counter(f.name for f in table.fields).items():
        if count > 1:
            error(f"{path}.fields.{name}", f"El campo «{name}» está repetido en la tabla «{table.name}».")

    for field in table.fields:
        field_path = f"{path}.fields.{field.name}"
        _check_name(field.name, "campo", field_path, error)
        if field.type == FieldType.ref:
            if not field.ref_table:
                error(field_path, f"El campo «{field.name}» es una referencia y no indica a qué tabla.")
            elif field.ref_table not in tables:
                error(field_path, f"El campo «{field.name}» apunta a la tabla «{field.ref_table}», que no existe.")
        elif field.type == FieldType.select:
            if not field.options or not all(option.strip() for option in field.options):
                error(field_path, f"El campo «{field.name}» necesita opciones y ninguna puede estar vacía.")
        elif field.type == FieldType.computed:
            graph.setdefault((table.name, field.name), set()).update(
                _check_formula(table, field.name, field.formula, tables, field_path, error))


def _check_formula(table: Table, name: str, formula: str | None, tables: dict[str, Table],
                   path: str, error) -> set[_Key]:
    """Report problems in a formula and return the fields it reads."""
    if not formula or not formula.strip():
        error(path, f"El campo calculado «{name}» no tiene fórmula.")
        return set()
    try:
        references = fields_referenced(formula)
    except FormulaError:
        error(path, f"No se puede interpretar la fórmula del campo «{name}».")
        return set()

    read: set[_Key] = set()
    for reference in sorted(references):
        table_name, dot, field_name = reference.rpartition(".")
        source = tables.get(table_name) if dot else table
        if source is None or all(f.name != field_name for f in source.fields):
            error(path, f"La fórmula del campo «{name}» usa «{reference}», que no existe.")
            continue
        if dot and not any(f.type == FieldType.ref and f.ref_table == table.name for f in source.fields):
            error(path, f"La fórmula del campo «{name}» suma «{reference}», pero la tabla «{table_name}» "
                        f"no tiene una referencia a «{table.name}».")
            continue
        read.add((source.name, field_name))
    return read


def _check_cycles(graph: dict[_Key, set[_Key]], error) -> None:
    """Report each computed field that ends up depending on itself."""
    for start in graph:
        pending = list(graph[start])
        seen: set[_Key] = set()
        while pending:
            node = pending.pop()
            if node == start:
                error(f"tables.{start[0]}.fields.{start[1]}",
                      f"El campo «{start[1]}» forma un ciclo: su fórmula depende de sí misma.")
                break
            if node not in seen:
                seen.add(node)
                pending.extend(graph.get(node, ()))


def _check_views(spec: MiniAppSpec, tables: dict[str, Table], error) -> None:
    for name, count in Counter(v.name for v in spec.views).items():
        if count > 1:
            error(f"views.{name}", f"El nombre de vista «{name}» está repetido.")
    for view in spec.views:
        path = f"views.{view.name}"
        table = tables.get(view.table)
        if table is None:
            error(path, f"La vista «{view.name}» muestra la tabla «{view.table}», que no existe.")
            continue
        names = {f.name for f in table.fields}
        for column in view.columns or []:
            if column not in names:
                error(path, f"La vista «{view.name}» usa la columna «{column}», que no existe.")

    if spec.tables:
        main = spec.tables[0].name
        kinds = {v.kind for v in spec.views if v.table == main}
        for kind, label in ((ViewKind.list, "lista"), (ViewKind.form, "formulario")):
            if kind not in kinds:
                error("views", f"La tabla principal «{main}» necesita una vista de {label}.")


def _check_seed(spec: MiniAppSpec, tables: dict[str, Table], error) -> None:
    for table_name, rows in spec.seed.items():
        table = tables.get(table_name)
        if table is None:
            error(f"seed.{table_name}", f"Hay datos de ejemplo para la tabla «{table_name}», que no existe.")
            continue
        names = {f.name for f in table.fields} | {"id"}
        for index, row in enumerate(rows):
            for key in row:
                if key not in names:
                    error(f"seed.{table_name}.{index}.{key}",
                          f"Los datos de ejemplo de «{table_name}» usan el campo «{key}», que no existe.")
