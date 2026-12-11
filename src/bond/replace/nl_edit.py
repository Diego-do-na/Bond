"""Edit a mini-app with a natural-language instruction: instruction -> SpecDiff -> new spec.

``propose_diff(spec, instruction, *, run_id=None) -> ProposedDiff``
    ``ProposedDiff`` is a ``SpecDiff`` plus ``reason_es`` (why it is empty, or a
    short summary). It never changes the spec.

    * **dry** (no ``ANTHROPIC_API_KEY``): simple rules, below.
    * **live**: one ``llm.complete(tier="standard",
      json_schema=ProposedDiff.model_json_schema(), already_redacted=True,
      agent="builder")`` with ``PROMPT_TEMPLATE``, which includes the current spec
      as JSON (without seed). An unusable answer (API error, invalid JSON)
      gives an empty diff with a reason.

``apply_diff(spec, diff) -> MiniAppSpec``
    A new spec with ``version + 1``, checked with ``validator.assert_valid``.
    If the result is invalid, or the diff names a table or field that does not
    exist, it raises ``SpecValidationError`` (Spanish messages) and ``spec`` is
    left untouched. Semantics:

    * ``add_fields``: appended to the table. Adding a hidden field of the same
      name shows it again (with the new definition).
    * ``remove_fields``: never deletes data. The field gets ``hidden=True`` and
      ``required=False`` and leaves the views' ``columns``; its column stays in
      the database.
    * ``rename``: changes the **label** of field ``old`` (by name or label) to
      ``new``. The field name, and so the database column, stays the same.
    * ``add_tables``: appended; ``change_views``: replaces the view with the same
      name, or appends it.

Instructions understood in dry mode (case and accents ignored; ``a``/``en``/
``de`` before the table; without a table, the main table or the one that has
the field)::

    agrega campo descuento a cotizaciones          -> descuento, money
    agrega el campo fecha de entrega a cotizaciones -> fecha_de_entrega, date
    añade campo anticipo tipo dinero en cotizaciones
    agrega campo urgente de tipo sí/no a cotizaciones -> bool
    agrega campo piezas número a partidas          -> number
    quita campo notas                              -> notas hidden
    elimina el campo telefono de clientes
    renombra notas a Comentarios                   -> label "Comentarios"

Types: ``texto`` (default), ``número``/``cantidad``, ``dinero``/``moneda``/
``monto``, ``fecha``, ``sí/no``/``casilla``/``booleano``. Without a type, names
like descuento, precio, costo, monto, importe, anticipo or total are money,
names starting with fecha are dates and cantidad/piezas are numbers. Anything
else gives an empty diff with ``reason_es``.

Live mode understands free phrasing, e.g. "ponle a las cotizaciones un campo
de vigencia en días", "ya no quiero ver el teléfono de los clientes" or "agrega
una tabla de pagos con monto y fecha ligada a cotizaciones".

The ``hidden`` flag: ``models.Field`` is frozen and has no such field, so this
module switches ``Field`` to ``extra="allow"`` at import (``enable_hidden_fields``,
idempotent) and rebuilds the models that contain it. ``hidden`` then survives
``model_dump``/``model_validate`` and storage round trips. Read it with
``is_hidden(field)``. Any process that loads specs with hidden fields must
import this module first (the API and bond-host do, to edit).
"""

from __future__ import annotations

import json
import re
import unicodedata

from pydantic import ValidationError as PydanticValidationError

from bond.core import llm, models
from bond.core.config import get_settings
from bond.core.models import (
    AddField,
    Field,
    FieldType,
    MiniAppSpec,
    RemoveField,
    Rename,
    SpecDiff,
    Table,
)
from bond.replace.validator import SpecValidationError, ValidationError, assert_valid

__all__ = [
    "PROMPT_TEMPLATE",
    "ProposedDiff",
    "apply_diff",
    "enable_hidden_fields",
    "is_hidden",
    "propose_diff",
]


def enable_hidden_fields() -> None:
    """Let ``Field`` carry ``hidden`` (and other extras) without editing models.py."""
    if models.Field.model_config.get("extra") == "allow":
        return
    models.Field.model_config["extra"] = "allow"
    # Parent models inline Field's schema: rebuild them after it.
    for model in (models.Field, models.Table, models.MiniAppSpec, models.AddField, models.SpecDiff):
        model.model_rebuild(force=True)


enable_hidden_fields()


class ProposedDiff(SpecDiff):
    """A ``SpecDiff`` with a Spanish note: why it is empty, or what it does."""

    reason_es: str = ""



def is_hidden(field: Field) -> bool:
    return bool((field.model_extra or {}).get("hidden"))


# --- propose ---------------------------------------------------------------------

PROMPT_TEMPLATE = """\
Eres el editor de mini-apps de Bond. El usuario pidió este cambio:

«{instruction}»

Mini-app actual (JSON):
{spec}

Responde con un SpecDiff:
- add_fields: campos nuevos {{table, field}}. Nombres en snake_case sin acentos; tipos:
  text, number, money, date, bool, select (con options), ref (con ref_table),
  computed (con formula).
- remove_fields: {{table, field_name}}. No se borran datos: el campo se oculta.
- rename: {{table, old, new}} cambia la etiqueta visible del campo old a new.
- add_tables: tablas nuevas completas. change_views: vistas nuevas o reemplazos.
- reason_es: una frase en español de México con lo que hiciste, o por qué no se
  puede hacer el cambio (en ese caso deja todo lo demás vacío).
Usa solo tablas y campos que existen, salvo los que agregas.
"""

_KEYWORDS_ADD = r"(?:agrega|agregar|agregale|anade|anadir|anadele|pon|ponle|crea|incluye)"
_KEYWORDS_REMOVE = r"(?:quita|quitar|elimina|eliminar|borra|borrar|oculta|ocultar)"
_KEYWORDS_RENAME = r"(?:renombra|renombrar|cambia el nombre de|cambiale el nombre a)"

_TYPE_WORDS = [
    (FieldType.money, r"dinero|moneda|monto|money|pesos"),
    (FieldType.number, r"numero|numerico|cantidad|entero|number"),
    (FieldType.date, r"fecha|date"),
    (FieldType.bool, r"si/no|si o no|casilla|booleano|bool|checkbox"),
    (FieldType.text, r"texto|text"),
]
_TYPE_RE = "|".join(f"(?:{words})" for _, words in _TYPE_WORDS)

_ADD_RE = re.compile(
    rf"^{_KEYWORDS_ADD}\s+(?:el\s+|un\s+)?campo\s+(?P<name>.+?)"
    rf"(?:\s+(?:de\s+tipo|tipo|como)?\s*(?P<type>{_TYPE_RE}))?"
    r"(?:\s+(?:a|en|de)\s+(?:la\s+tabla\s+)?(?:las?\s+|los?\s+)?(?P<table>[a-z0-9_]+))?$"
)
_REMOVE_RE = re.compile(
    rf"^{_KEYWORDS_REMOVE}\s+(?:el\s+)?campo\s+(?P<name>[a-z0-9_ ]+?)"
    r"(?:\s+(?:de|en|a)\s+(?:la\s+tabla\s+)?(?:las?\s+|los?\s+)?(?P<table>[a-z0-9_]+))?$"
)
_RENAME_RE = re.compile(
    rf"^{_KEYWORDS_RENAME}\s+(?:el\s+campo\s+)?(?P<old>[a-z0-9_ ]+?)\s+(?:a|por)\s+(?P<new>.+?)"
    r"(?:\s+en\s+(?:la\s+tabla\s+)?(?P<table>[a-z0-9_]+))?$"
)

_MONEY_NAMES = re.compile(r"^(?:descuento|precio|costo|monto|importe|anticipo|total|subtotal|pago|saldo|tarifa)")
_NUMBER_NAMES = re.compile(r"^(?:cantidad|piezas|unidades|numero|edad|dias|horas)")


def propose_diff(spec: MiniAppSpec, instruction: str, *, run_id: str | None = None) -> ProposedDiff:
    """A diff for ``instruction``; see the module docstring. Never changes ``spec``."""
    text = " ".join((instruction or "").split())
    if not text:
        return ProposedDiff(reason_es="La instrucción está vacía.")
    if get_settings().llm_mode != "live":
        return _dry_diff(spec, text)
    return _live_diff(spec, text, run_id)


def _live_diff(spec: MiniAppSpec, instruction: str, run_id: str | None) -> ProposedDiff:
    spec_json = json.dumps(spec.model_dump(mode="json", exclude={"seed"}), ensure_ascii=False)
    try:
        result = llm.complete(
            PROMPT_TEMPLATE.format(instruction=instruction, spec=spec_json),
            tier="standard",
            json_schema=ProposedDiff.model_json_schema(),
            already_redacted=True,
            run_id=run_id,
            agent="builder",
            max_tokens=4096,
        )
    except llm.LLMError:
        return ProposedDiff(reason_es="No pudimos interpretar el cambio en este momento; intenta de nuevo.")
    raw = result.json if isinstance(result.json, dict) else {}
    if raw.get("stub"):
        return _dry_diff(spec, instruction)
    try:
        return ProposedDiff.model_validate({k: v for k, v in raw.items() if k != "stub"})
    except PydanticValidationError:
        return ProposedDiff(reason_es="No entendimos el cambio; intenta decirlo de otra forma.")


def _dry_diff(spec: MiniAppSpec, instruction: str) -> ProposedDiff:
    text = _plain(instruction).rstrip(".!")
    if m := _ADD_RE.match(text):
        return _dry_add(spec, m, instruction)
    if m := _REMOVE_RE.match(text):
        name = _snake(m["name"])
        table = _resolve_table(spec, m["table"], name)
        if table is None:
            return ProposedDiff(reason_es=f"No encontramos el campo «{m['name']}».")
        return ProposedDiff(remove_fields=[RemoveField(table=table.name, field_name=name)],
                            reason_es=f"Ocultar el campo {name} de {table.label}.")
    if m := _RENAME_RE.match(text):
        old = _snake(m["old"])
        table = _resolve_table(spec, m["table"], old)
        if table is None:
            return ProposedDiff(reason_es=f"No encontramos el campo «{m['old']}».")
        new_label = _original_tail(instruction, m["new"])
        return ProposedDiff(rename=[Rename(table=table.name, old=old, new=new_label)],
                            reason_es=f"Mostrar {old} como «{new_label}».")
    return ProposedDiff(reason_es=(
        "No entendí el cambio. Prueba con «agrega campo X a TABLA», «quita campo X» "
        "o «renombra X a Y»."
    ))


def _dry_add(spec: MiniAppSpec, m: re.Match, instruction: str) -> ProposedDiff:
    name = _snake(m["name"])
    if not name:
        return ProposedDiff(reason_es="Falta el nombre del campo.")
    if m["table"]:
        table = _resolve_table(spec, m["table"], None)
        if table is None:
            return ProposedDiff(reason_es=f"No existe la tabla «{m['table']}».")
    else:
        table = spec.tables[0]
    field_type = _type_from_word(m["type"]) if m["type"] else _type_from_name(name)
    label = _original_tail(instruction, m["name"]).strip().capitalize() or name
    field = Field(name=name, label=label, type=field_type)
    return ProposedDiff(add_fields=[AddField(table=table.name, field=field)],
                        reason_es=f"Agregar el campo {label} ({field_type.value}) a {table.label}.")


def _type_from_word(word: str) -> FieldType:
    for field_type, words in _TYPE_WORDS:
        if re.fullmatch(words, word):
            return field_type
    return FieldType.text


def _type_from_name(name: str) -> FieldType:
    if _MONEY_NAMES.match(name):
        return FieldType.money
    if name.startswith("fecha"):
        return FieldType.date
    if _NUMBER_NAMES.match(name):
        return FieldType.number
    return FieldType.text


def _resolve_table(spec: MiniAppSpec, words: str | None, field_name: str | None) -> Table | None:
    """The table the user named (by name or label, singular or plural), else one that has the field."""
    if words:
        wanted = _snake(words)
        for table in spec.tables:
            names = {table.name, _snake(_plain(table.label))}
            if wanted in names or wanted.rstrip("s") in {n.rstrip("s") for n in names}:
                return table
        return None
    if field_name is None:
        return spec.tables[0]
    for table in spec.tables:
        if any(f.name == field_name or _snake(_plain(f.label)) == field_name for f in table.fields):
            return table
    return None


def _plain(text: str) -> str:
    """Lowercase, no accents, single spaces."""
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode().lower()
    return " ".join(text.split())


def _snake(text: str) -> str:
    return "_".join(re.sub(r"[^a-z0-9]+", " ", _plain(text)).split())


def _original_tail(instruction: str, plain_fragment: str) -> str:
    """The user's own spelling (accents, case) of a fragment matched on the plain text."""
    words = instruction.split()
    plain_words = [_plain(w) for w in words]
    target = plain_fragment.split()
    for i in range(len(plain_words) - len(target) + 1):
        if plain_words[i:i + len(target)] == target:
            return " ".join(words[i:i + len(target)]).strip(".!¡¿?\"'«»")
    return plain_fragment


# --- apply -----------------------------------------------------------------------


def apply_diff(spec: MiniAppSpec, diff: SpecDiff) -> MiniAppSpec:
    """The edited spec (``version + 1``); see the module docstring."""
    new = spec.model_copy(deep=True)
    tables = {t.name: t for t in new.tables}
    errors: list[ValidationError] = []

    for add in diff.add_fields:
        table = tables.get(add.table)
        if table is None:
            errors.append(ValidationError(f"tables.{add.table}", f"No existe la tabla «{add.table}»."))
            continue
        index = next((i for i, f in enumerate(table.fields) if f.name == add.field.name), None)
        if index is None:
            table.fields.append(add.field.model_copy(deep=True))
        elif is_hidden(table.fields[index]):
            table.fields[index] = add.field.model_copy(deep=True)
        else:
            errors.append(ValidationError(f"tables.{add.table}.fields.{add.field.name}",
                                          f"El campo «{add.field.name}» ya existe."))

    for remove in diff.remove_fields:
        table = tables.get(remove.table)
        index = None if table is None else next(
            (i for i, f in enumerate(table.fields) if f.name == remove.field_name), None)
        if index is None:
            errors.append(ValidationError(f"tables.{remove.table}.fields.{remove.field_name}",
                                          f"No existe el campo «{remove.field_name}» en «{remove.table}»."))
            continue
        data = table.fields[index].model_dump()
        data.update(hidden=True, required=False)
        table.fields[index] = Field(**data)
        for view in new.views:
            if view.table == remove.table and view.columns:
                view.columns = [c for c in view.columns if c != remove.field_name]

    for rename in diff.rename:
        table = tables.get(rename.table)
        field = None if table is None else next(
            (f for f in table.fields if rename.old in (f.name, f.label)), None)
        if field is None or not rename.new.strip():
            errors.append(ValidationError(f"tables.{rename.table}.fields.{rename.old}",
                                          f"No se puede renombrar «{rename.old}» en «{rename.table}»."))
            continue
        field.label = rename.new.strip()

    for table in diff.add_tables:
        if table.name in tables:
            errors.append(ValidationError(f"tables.{table.name}", f"La tabla «{table.name}» ya existe."))
            continue
        copy = table.model_copy(deep=True)
        new.tables.append(copy)
        tables[copy.name] = copy

    for view in diff.change_views:
        index = next((i for i, v in enumerate(new.views) if v.name == view.name), None)
        if index is None:
            new.views.append(view.model_copy(deep=True))
        else:
            new.views[index] = view.model_copy(deep=True)

    if errors:
        raise SpecValidationError(errors)
    new.version = spec.version + 1
    assert_valid(new)
    return new
