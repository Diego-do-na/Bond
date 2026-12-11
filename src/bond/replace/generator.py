"""Propose a MiniAppSpec for a family, using the family's example as the base.

``propose_spec(family, context, *, run_id) -> MiniAppSpec``

* **dry** (no ``ANTHROPIC_API_KEY``): the family example
  (``examples.cotizador.get_example``) with a unique id.
* **live**: one ``llm.complete`` call (``tier="heavy"``,
  ``json_schema=MiniAppSpec.model_json_schema()``, ``already_redacted=True``,
  ``agent="builder"``) with the prompt below. The answer is checked with
  ``validator.assert_valid``; if it is invalid (or does not even parse as a
  ``MiniAppSpec``), the call is repeated once with the errors appended. If the
  second answer is also invalid, or the API fails, the family example is
  returned.

Whatever the path, the returned spec is valid, has ``version == 1`` and an id
made by this module, never by the model: ``{family}_{6 hex chars}``, for
example ``cotizaciones_3f9a1c``. The id becomes part of SQL table names
(``app_{id}_{table}``), so it must stay snake_case.

Seed data: structured output closes every object, so the model can only send
``seed = {}``. When that happens, rows of the example's seed are carried over
for tables that kept the same name, if every key of the row is still a field
of that table (plus ``id``).

``context`` is free data about the case, all optional: ``merchant`` (the SaaS
being replaced), ``business`` (the user's line of business), ``notes``. Only
redacted data may go in it: the prompt goes out with the PII guard off.

Families without an example raise ``ValueError`` (today ``facturacion_simple``
has none; see ``examples/cotizador.py``).

Full prompt (``PROMPT_TEMPLATE``; ``{...}`` are filled in, the example is sent
as JSON without its seed)::

    Eres el constructor de Bond. Diseña una mini-app que reemplace un SaaS de pago
    para un negocio pequeño en México.

    Familia: {family}
    Servicio que reemplaza: {merchant}
    Giro del negocio: {business}
    Notas: {notes}

    Parte de este ejemplo de la familia y adáptalo al caso. Conserva lo que sirva,
    quita lo que sobre y agrega solo lo necesario:

    {example}

    Reglas (si una no se cumple, la mini-app se rechaza):
    1. Entre 1 y {max_tables} tablas; la primera es la principal.
    2. Nombres de tablas, campos y vistas en snake_case: minúsculas sin acentos,
       números y guiones bajos, empezando con letra. Sin repetir.
    3. Cada tabla tiene entre 1 y {max_fields} campos. No declares un campo "id":
       ya existe.
    4. Tipos de campo: text, number, money, date, bool, select, ref, computed.
    5. Un campo ref indica en ref_table una tabla que existe.
    6. Un campo select trae options: una lista de opciones no vacías.
    7. Un campo computed trae formula: aritmética (+ - * /, paréntesis,
       round(x, 2)) con campos de la misma fila, o sum(tabla_hija.campo) si
       tabla_hija tiene un campo ref hacia esta tabla. Sin ciclos entre calculados.
    8. Cada vista muestra una tabla que existe; sus columns, si las das, son campos
       de esa tabla. kind es list, form o detail.
    9. La tabla principal tiene al menos una vista list y una form.
    10. Etiquetas (label, title, name, description) en español de México.
    11. seed: deja {{}}.
    12. id: "{family}" y version: 1.
    {errors}
    Responde solo con el objeto JSON de la mini-app.

On the retry, ``{errors}`` becomes a block listing every validation error
(``- path: message``) under "Tu propuesta anterior se rechazó por:"; on the first
attempt it is empty.
"""

from __future__ import annotations

import json
import secrets
from typing import Any

from pydantic import ValidationError as PydanticValidationError

from bond.core import llm
from bond.core.config import get_settings
from bond.core.models import MiniAppSpec
from bond.replace.examples.cotizador import get_example
from bond.replace.validator import MAX_FIELDS, MAX_TABLES, ValidationError, validate

__all__ = ["PROMPT_TEMPLATE", "build_prompt", "new_spec_id", "propose_spec"]

PROMPT_TEMPLATE = """\
Eres el constructor de Bond. Diseña una mini-app que reemplace un SaaS de pago
para un negocio pequeño en México.

Familia: {family}
Servicio que reemplaza: {merchant}
Giro del negocio: {business}
Notas: {notes}

Parte de este ejemplo de la familia y adáptalo al caso. Conserva lo que sirva,
quita lo que sobre y agrega solo lo necesario:

{example}

Reglas (si una no se cumple, la mini-app se rechaza):
1. Entre 1 y {max_tables} tablas; la primera es la principal.
2. Nombres de tablas, campos y vistas en snake_case: minúsculas sin acentos,
   números y guiones bajos, empezando con letra. Sin repetir.
3. Cada tabla tiene entre 1 y {max_fields} campos. No declares un campo "id":
   ya existe.
4. Tipos de campo: text, number, money, date, bool, select, ref, computed.
5. Un campo ref indica en ref_table una tabla que existe.
6. Un campo select trae options: una lista de opciones no vacías.
7. Un campo computed trae formula: aritmética (+ - * /, paréntesis,
   round(x, 2)) con campos de la misma fila, o sum(tabla_hija.campo) si
   tabla_hija tiene un campo ref hacia esta tabla. Sin ciclos entre calculados.
8. Cada vista muestra una tabla que existe; sus columns, si las das, son campos
   de esa tabla. kind es list, form o detail.
9. La tabla principal tiene al menos una vista list y una form.
10. Etiquetas (label, title, name, description) en español de México.
11. seed: deja {{}}.
12. id: "{family}" y version: 1.
{errors}
Responde solo con el objeto JSON de la mini-app.
"""

_UNKNOWN = "no se sabe"
MAX_ATTEMPTS = 2


def new_spec_id(family: str) -> str:
    """Unique, SQL-safe spec id: ``{family}_{6 hex chars}``."""
    return f"{family}_{secrets.token_hex(3)}"


def build_prompt(family: str, context: dict, example: MiniAppSpec,
                 errors: list[ValidationError] | None = None) -> str:
    """The prompt of ``PROMPT_TEMPLATE``, filled in (see the module docstring)."""
    example_json = json.dumps(example.model_dump(mode="json", exclude={"seed"}), ensure_ascii=False, indent=2)
    error_block = ""
    if errors:
        lines = "\n".join(f"- {e.path}: {e.message}" for e in errors)
        error_block = f"\nTu propuesta anterior se rechazó por:\n{lines}\nCorrígelo.\n"
    return PROMPT_TEMPLATE.format(
        family=family,
        merchant=_text(context.get("merchant")),
        business=_text(context.get("business")),
        notes=_text(context.get("notes")),
        example=example_json,
        max_tables=MAX_TABLES,
        max_fields=MAX_FIELDS,
        errors=error_block,
    )


def propose_spec(family: str, context: dict, *, run_id: str | None) -> MiniAppSpec:
    """Return a valid MiniAppSpec for ``family``; see the module docstring."""
    example = get_example(family)  # ValueError for a family without an example
    spec_id = new_spec_id(family)
    fallback = example.model_copy(update={"id": spec_id, "version": 1})

    if get_settings().llm_mode != "live":
        return fallback

    errors: list[ValidationError] | None = None
    for _ in range(MAX_ATTEMPTS):
        try:
            result = llm.complete(
                build_prompt(family, context, example, errors),
                json_schema=MiniAppSpec.model_json_schema(),
                tier="heavy",
                already_redacted=True,
                run_id=run_id,
                agent="builder",
                max_tokens=8192,
            )
        except llm.LLMError:
            return fallback
        candidate, errors = _parse(result.json, spec_id, example)
        if candidate is not None:
            return candidate
    return fallback


def _parse(raw: Any, spec_id: str, example: MiniAppSpec) -> tuple[MiniAppSpec | None, list[ValidationError]]:
    """The model's answer as a valid spec, or ``None`` and the reasons."""
    if not isinstance(raw, dict):
        return None, [ValidationError("spec", "La respuesta no es un objeto JSON.")]
    data = {k: v for k, v in raw.items() if k != "stub"}
    data.update(id=spec_id, version=1)
    try:
        spec = MiniAppSpec.model_validate(data)
    except PydanticValidationError as exc:
        return None, [
            ValidationError(".".join(str(p) for p in err["loc"]) or "spec", err["msg"])
            for err in exc.errors()[:20]
        ]
    if not spec.seed:
        spec = spec.model_copy(update={"seed": _carry_seed(example, spec)})
    errors = validate(spec)
    return (None, errors) if errors else (spec, [])


def _carry_seed(example: MiniAppSpec, spec: MiniAppSpec) -> dict[str, list[dict]]:
    """Example seed rows for tables that kept their name and still have every field."""
    fields = {t.name: {f.name for f in t.fields} | {"id"} for t in spec.tables}
    seed: dict[str, list[dict]] = {}
    for table, rows in example.seed.items():
        if table in fields and rows and all(set(row) <= fields[table] for row in rows):
            seed[table] = [dict(row) for row in rows]
    return _drop_dangling_refs(spec, seed)


def _drop_dangling_refs(spec: MiniAppSpec, seed: dict[str, list[dict]]) -> dict[str, list[dict]]:
    """Keep a carried table only if every table its ref fields point to was carried too."""
    refs = {t.name: {f.ref_table for f in t.fields if f.ref_table} for t in spec.tables}
    changed = True
    while changed:
        changed = False
        for table in list(seed):
            if not refs.get(table, set()) <= set(seed):
                del seed[table]
                changed = True
    return seed


def _text(value: Any) -> str:
    text = " ".join(str(value).split()) if value is not None else ""
    return text or _UNKNOWN
