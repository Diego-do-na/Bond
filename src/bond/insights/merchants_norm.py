"""Group the variants of one merchant under a single canonical name.

Banks print the same merchant in many ways: ``UBER *TRIP``, ``UBER EATS MX``,
``UBR* PENDING``, ``FARMACIAS BENAVIDES SA DE CV 15/03/26``. This module turns
each raw description into a canonical name and clusters the transactions that
share one.

Resolution of one description (``resolve``), in this order:

1. **Catalog, raw.** ``normalize_description`` (upper case, no accents), then
   ``bond.ingest.merchants.classify``. If a catalog pattern matches, that
   canonical wins (``method="catalogo"``). ``UBER *TRIP`` -> Uber,
   ``UBER EATS MX`` -> Uber Eats (the catalog keeps the specific pattern first).
2. **Normalization** into a key:
   - dates removed (``dd/mm/yy``, ``dd-mm-yyyy``, ``yyyy-mm-dd``, ``05-DIC-26``);
   - every punctuation mark becomes a space (``*``, ``.``, ``,``, ``#``, ``-``,
     ``/``, ``'``), keeping ``&`` and ``+`` (``AT&T``, ``Disney+``);
   - trailing company suffixes removed: ``SA``, ``SAPI``, ``SRL``, ``SC``,
     ``DE CV`` (also ``S.A. DE C.V.``);
   - tokens containing a digit removed (branch numbers, ``SUC 12``, folios,
     references, ``#4411``);
   - noise words removed (``PENDING``, ``PENDIENTE``, ``MX``, ``MEXICO``,
     ``CDMX``, ``SUC``, ``SUCURSAL``, ``REF``, ``COMPRA``, ``PAGO``, ``CARGO``);
   - brand abbreviations expanded from ``ALIASES`` (``UBR`` -> ``UBER``,
     ``WMT`` -> ``WALMART``).
   If the catalog now matches the key, that canonical wins
   (``method="catalogo_normalizado"``: ``UBR* PENDING`` -> key ``UBER`` -> Uber).
3. **Similarity** (only for keys the catalog did not recognize). Keys are
   clustered greedily: keys sorted by frequency (most frequent first, ties in
   alphabetical order), each key joins the first cluster whose representative
   (its first, most frequent key) has ``difflib.SequenceMatcher`` ratio
   ``>= SIMILARITY_THRESHOLD`` (0.82); otherwise it starts a new cluster. The
   canonical name of such a cluster is the representative key in title case
   (``method="normalizado"``); accents are not restored.

Rules that do not change:

- Catalog first: a catalog match is never overruled by similarity.
- Keys are never merged across the catalog: ``UBER EATS`` (Uber Eats) and
  ``UBER`` (Uber) stay apart.
- Clustering is deterministic: the same set of transactions gives the same
  groups regardless of input order.
- Explanations (``MerchantGroup.explain``) are in es-MX and never include raw
  descriptions or key text. Variants are returned as normalized keys, not raw
  statement lines; the one exception is a description with nothing left after
  normalization (``method="sin_clave"``), whose variant is the raw text.
- Nothing here logs descriptions and nothing calls an LLM.

Public API:

- ``resolve(description: str) -> Resolution``
- ``canonical(description: str) -> str``
- ``cluster(transactions: Iterable[Transaction]) -> list[MerchantGroup]``
- ``similarity(a: str, b: str) -> float``
"""

from __future__ import annotations

import re
from collections import Counter, defaultdict
from collections.abc import Iterable
from dataclasses import dataclass
from difflib import SequenceMatcher
from typing import Literal

from bond.core.models import Transaction
from bond.ingest.merchants import classify
from bond.ingest.normalize import normalize_description

__all__ = [
    "SIMILARITY_THRESHOLD",
    "MerchantGroup",
    "Resolution",
    "canonical",
    "cluster",
    "resolve",
    "similarity",
]

SIMILARITY_THRESHOLD = 0.82

Method = Literal["catalogo", "catalogo_normalizado", "normalizado", "sin_clave"]

ALIASES: dict[str, str] = {
    "UBR": "UBER",
    "WMT": "WALMART",
}

NOISE_WORDS = frozenset({
    "PENDING", "PENDIENTE", "MX", "MEXICO", "CDMX", "SUC", "SUCURSAL",
    "REF", "COMPRA", "PAGO", "CARGO",
})

_DATE_RES = (
    re.compile(r"\b\d{1,2}[/.-]\d{1,2}[/.-]\d{2,4}\b"),
    re.compile(r"\b\d{4}[/-]\d{1,2}[/-]\d{1,2}\b"),
    re.compile(
        r"\b\d{1,2}[\s/.-]*(?:ENE|FEB|MAR|ABR|MAY|JUN|JUL|AGO|SEP|SET|OCT|NOV|DIC"
        r"|JAN|APR|AUG|DEC)[A-Z]*[\s/.-]*\d{2,4}\b"
    ),
)
_PUNCT_RE = re.compile(r"[^A-Z0-9&+ ]+")
# Company suffixes at the end of the string, after punctuation became spaces.
_LEGAL_TAIL_RE = re.compile(
    r"(?:\s+(?:S\s?A(?:\s?P\s?I)?|SAPI|S\s?R\s?L|S\s?C))?(?:\s+DE)?(?:\s+C\s?V)?\s*$"
)


@dataclass(frozen=True)
class Resolution:
    """Canonical name for one description, with the reason it was chosen."""

    name: str
    method: Method
    category: str | None
    key: str  # normalized key; the text used for similarity


@dataclass(frozen=True)
class MerchantGroup:
    """Transactions that belong to the same merchant."""

    name: str
    variants: tuple[str, ...]  # distinct normalized keys, sorted
    tx_ids: tuple[str, ...]
    count: int
    method: Method  # strongest method among the group's variants
    category: str | None
    explain: str


def similarity(a: str, b: str) -> float:
    """``difflib.SequenceMatcher`` ratio in [0, 1] between two keys."""
    return SequenceMatcher(None, a, b).ratio()


def _title(key: str) -> str:
    return " ".join(word.capitalize() for word in key.split())


def _make_key(upper: str) -> str:
    s = upper
    for pattern in _DATE_RES:
        s = pattern.sub(" ", s)
    s = " ".join(_PUNCT_RE.sub(" ", s).split())
    s = _LEGAL_TAIL_RE.sub("", s).strip()
    tokens: list[str] = []
    for token in s.split():
        if token in NOISE_WORDS or any(ch.isdigit() for ch in token):
            continue
        tokens.append(ALIASES.get(token, token))
    return " ".join(tokens)


def resolve(description: str) -> Resolution:
    """Canonical name and key for one statement description. Never raises."""
    upper = normalize_description(description or "")
    key = _make_key(upper)

    name, category = classify(upper)
    if name is not None:
        return Resolution(name, "catalogo", category, key or name.upper())

    if not key:
        # Nothing left after normalizing: the only case where the raw text is the key.
        return Resolution(upper or "Sin comercio", "sin_clave", None, upper)

    name, category = classify(key)
    if name is not None:
        return Resolution(name, "catalogo_normalizado", category, key)

    return Resolution(_title(key), "normalizado", None, key)


def canonical(description: str) -> str:
    """Canonical merchant name for one description."""
    return resolve(description).name


_REASONS: dict[Method, str] = {
    "catalogo": "Reconocido directamente por el catálogo de comercios.",
    "catalogo_normalizado": (
        "Reconocido por el catálogo tras quitar sucursal, fecha, '*' o sufijo legal."
    ),
    "normalizado": (
        f"Agrupado por similitud (≥ {SIMILARITY_THRESHOLD}) entre variantes "
        "normalizadas; no está en el catálogo."
    ),
    "sin_clave": "Sin datos suficientes para normalizar; se usa la descripción tal cual.",
}
_METHOD_RANK: dict[Method, int] = {
    "catalogo": 0,
    "catalogo_normalizado": 1,
    "normalizado": 2,
    "sin_clave": 3,
}


def _cluster_keys(keys_by_count: Counter[str]) -> list[list[str]]:
    """Greedy leader clustering. Each cluster lists its representative first."""
    ordered = sorted(keys_by_count, key=lambda k: (-keys_by_count[k], k))
    clusters: list[list[str]] = []
    for key in ordered:
        for members in clusters:
            if similarity(members[0], key) >= SIMILARITY_THRESHOLD:
                members.append(key)
                break
        else:
            clusters.append([key])
    return clusters


def cluster(transactions: Iterable[Transaction]) -> list[MerchantGroup]:
    """Group transactions by merchant. Output is sorted by count, then name."""
    # name -> (resolutions, transaction ids, variant keys)
    by_name: dict[str, list[tuple[Resolution, str]]] = defaultdict(list)
    pending: dict[str, list[tuple[Resolution, str]]] = defaultdict(list)

    for tx in transactions:
        res = resolve(tx.description)
        if res.method == "normalizado":
            pending[res.key].append((res, tx.id))
        else:
            by_name[res.name].append((res, tx.id))

    counts = Counter({key: len(items) for key, items in pending.items()})
    for members in _cluster_keys(counts):
        rep = members[0]
        name = _title(rep)
        for key in members:
            by_name[name].extend(pending[key])

    groups: list[MerchantGroup] = []
    for name, items in by_name.items():
        methods = {res.method for res, _ in items}
        method = min(methods, key=_METHOD_RANK.__getitem__)
        variants = tuple(sorted({res.key for res, _ in items}))
        category = next((res.category for res, _ in items if res.category), None)
        reasons = " ".join(_REASONS[m] for m in sorted(methods, key=_METHOD_RANK.__getitem__))
        n_tx, n_var = len(items), len(variants)
        explain = (
            f"{name}: {n_tx} cargo(s) en {n_var} variante(s). {reasons}"
        )
        groups.append(
            MerchantGroup(
                name=name,
                variants=variants,
                tx_ids=tuple(tx_id for _, tx_id in items),
                count=n_tx,
                method=method,
                category=category,
                explain=explain,
            )
        )

    groups.sort(key=lambda g: (-g.count, g.name))
    return groups
