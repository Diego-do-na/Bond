"""Redaction of person names and personal addresses with the local Ollama model.

Optional step of the privacy chain (``header_strip`` -> ``regex_redact`` ->
``llm_redact`` -> ``verify`` -> ``audit``). Its input must already have gone
through ``regex_redact``. The model runs locally (``bond.core.ollama``).

Selection (``needs_llm``): True when a description has two or more consecutive
capitalized or uppercase words of 3+ letters that are neither a known merchant
(``ingest.merchants`` catalog) nor a banking term (``STOPLIST``). Words of one
or two letters and the name particles ``DEL``, ``LAS``, ``LOS`` neither count
nor break the sequence (``JUAN DE LA CRUZ``). Digits, lowercase words,
``[TOKEN]`` placeholders, merchants and banking terms break it.

Batches of at most 12 descriptions are sent with this exact prompt, followed by
a newline and the batch as a JSON array::

    Reemplaza nombres de personas por [NOMBRE] y direcciones personales por
    [DIRECCION]. NO toques comercios, montos, fechas ni códigos. Devuelve JSON
    array de strings del mismo largo

(it is a single line in ``PROMPT``).

Validation rules; a failure keeps the original input:

* No answer (``generate`` returned ``None``), no JSON array in it, or a number
  of elements different from the batch: the whole batch is kept.
* An element is kept when it is not a non-empty string, when its sequence of
  digits and ``$`` differs from the input, when it loses a placeholder that
  was already there (``[CLABE]``...), or when it contains a word that the
  input did not have (invented text).

So an address that includes a street number is not redacted: replacing it would
drop digits.

Why this is not the only barrier: a small local model can miss names, and
Ollama may be off. ``header_strip`` already drops the statement header (holder
name and address), ``regex_redact`` removes fixed-format identifiers without
any model, and ``verify`` re-checks the output for long digit runs and e-mail
addresses. None of those detects a person's name inside a description, so a
name can survive when this step fails.

Nothing here logs descriptions, only batch sizes and the kind of failure.
"""

from __future__ import annotations

import json
import logging
import re
import unicodedata
from collections import Counter

from bond.core import ollama
from bond.ingest.merchants import MERCHANTS, classify

__all__ = ["BATCH_SIZE", "PROMPT", "STOPLIST", "RedactedBatch", "needs_llm", "redact_batch"]

logger = logging.getLogger(__name__)

BATCH_SIZE = 12

PROMPT = (
    "Reemplaza nombres de personas por [NOMBRE] y direcciones personales por [DIRECCION]. "
    "NO toques comercios, montos, fechas ni códigos. "
    "Devuelve JSON array de strings del mismo largo"
)

STOPLIST = frozenset(
    {"SPEI", "TRANSF", "TRANSFERENCIA", "PAGO", "CARGO", "ABONO", "REF", "REFERENCIA",
     "COMPRA", "DEPOSITO", "RETIRO", "CAJERO", "TDC", "TDD"}
)

_PARTICLES = frozenset({"DEL", "LAS", "LOS"})
_NEW_TOKENS = ("[NOMBRE]", "[DIRECCION]")
_PLACEHOLDER = re.compile(r"\[[A-Z_]+\]")
_WORD = re.compile(r"[^\W_]+")
_BREAK = " 0 "  # a token with a digit ends a run of name words


class RedactedBatch(list[str]):
    """The redacted descriptions, in input order, plus what was done.

    ``counts`` maps ``[NOMBRE]``/``[DIRECCION]`` to how many were applied (only
    non-zero keys). ``llm_used`` is True when at least one answer was a valid
    JSON array of the expected length.
    """

    def __init__(self, descriptions: list[str]) -> None:
        super().__init__(descriptions)
        self.counts: dict[str, int] = {}
        self.llm_used = False


def _fold(text: str) -> str:
    """Uppercase without accents."""
    decomposed = unicodedata.normalize("NFD", text)
    return "".join(c for c in decomposed if not unicodedata.combining(c)).upper()


def needs_llm(description: str) -> bool:
    """True when the description may contain a person's name or address."""
    text = _PLACEHOLDER.sub(_BREAK, unicodedata.normalize("NFC", description))
    if classify(text)[0] is not None:
        # Blank out only the merchant: a name may share the line with it.
        for pattern, _canonical, _category in MERCHANTS:
            text = pattern.sub(_BREAK, text)

    run = 0
    for word in _WORD.findall(text):
        folded = _fold(word)
        if word.isalpha() and (len(word) <= 2 or folded in _PARTICLES):
            continue
        if word.isalpha() and word[0].isupper() and folded not in STOPLIST:
            run += 1
            if run == 2:
                return True
        else:
            run = 0
    return False


def _parse_array(answer: str) -> list | None:
    """The JSON array in the answer, tolerating code fences or text around it."""
    start, end = answer.find("["), answer.rfind("]")
    if start < 0 or end < start:
        return None
    try:
        parsed = json.loads(answer[start : end + 1])
    except (ValueError, RecursionError):
        return None
    return parsed if isinstance(parsed, list) else None


def _is_valid(original: str, redacted: object) -> bool:
    if not isinstance(redacted, str):
        return False
    if original.strip() and not redacted.strip():
        return False
    if re.findall(r"[\d$]", original) != re.findall(r"[\d$]", redacted):
        return False
    if Counter(_PLACEHOLDER.findall(original)) - Counter(_PLACEHOLDER.findall(redacted)):
        return False
    known = set(_WORD.findall(_fold(original)))
    rest = redacted
    for token in _NEW_TOKENS:
        rest = rest.replace(token, " ")
    return all(word in known for word in _WORD.findall(_fold(rest)))


def redact_batch(descriptions: list[str]) -> RedactedBatch:
    """Replace names and personal addresses using the local model.

    Returns a list of the same length and order (see ``RedactedBatch`` for the
    counts). Every description given is sent: filter with ``needs_llm`` first.
    Never raises on a bad or missing answer; the original text is kept.
    """
    result = RedactedBatch(descriptions)
    counts: Counter[str] = Counter()
    for start in range(0, len(descriptions), BATCH_SIZE):
        batch = descriptions[start : start + BATCH_SIZE]
        answer = ollama.generate(f"{PROMPT}\n{json.dumps(batch, ensure_ascii=False)}")
        if answer is None:
            logger.warning("llm_redact: no answer; kept %d descriptions", len(batch))
            continue
        outputs = _parse_array(answer)
        if outputs is None or len(outputs) != len(batch):
            logger.warning("llm_redact: invalid answer; kept %d descriptions", len(batch))
            continue
        result.llm_used = True
        rejected = 0
        for offset, (original, redacted) in enumerate(zip(batch, outputs)):
            if not _is_valid(original, redacted):
                rejected += 1
                continue
            result[start + offset] = redacted
            for token in _NEW_TOKENS:
                added = redacted.count(token) - original.count(token)
                if added > 0:
                    counts[token] += added
        if rejected:
            logger.warning("llm_redact: kept %d descriptions that failed validation", rejected)
    result.counts = dict(counts)
    return result
