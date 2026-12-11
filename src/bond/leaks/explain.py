"""Explicaciones breves de fugas con fallback local."""
from __future__ import annotations

from datetime import date

from bond.core.llm import LLMError, complete
from bond.core.models import Leak


def explain(leak: Leak, *, run_id: str | None = None) -> str:
    """Explica una fuga en una frase; en dry o ante un fallo usa ``leak.summary``.

    El prompt exacto es:
    "Explica esta fuga en español de México con UNA sola frase de máximo 25 palabras. "
    "Usa tono directo. No inventes cifras: menciona únicamente las cifras proporcionadas. "
    "Tipo: {kind}. Comercio: {merchant}. Monto mensual: {monthly} MXN. "
    "Monto anual: {annual} MXN. Fechas: {dates}."
    """
    dates = _dates(leak)
    prompt = (
        "Explica esta fuga en español de México con UNA sola frase de máximo 25 palabras. "
        "Usa tono directo. No inventes cifras: menciona únicamente las cifras proporcionadas. "
        f"Tipo: {leak.kind.value}. Comercio: {leak.merchant}. "
        f"Monto mensual: {leak.monthly_amount:.2f} MXN. "
        f"Monto anual: {leak.annual_amount:.2f} MXN. Fechas: {dates}."
    )
    try:
        result = complete(prompt, tier="light", already_redacted=True, run_id=run_id)
    except LLMError:
        return leak.summary
    if result.text == prompt[:500]:
        return leak.summary
    return result.text.strip() or leak.summary


def _dates(leak: Leak) -> str:
    """Return only ISO dates from the leak's kind-specific metadata."""
    candidates: list[str] = []
    since = leak.details.get("since")
    if isinstance(since, str):
        candidates.append(since)
    dates = leak.details.get("dates")
    if isinstance(dates, list):
        candidates.extend(value for value in dates if isinstance(value, str))

    valid: list[str] = []
    for candidate in candidates:
        try:
            parsed = date.fromisoformat(candidate)
        except ValueError:
            continue
        iso_date = parsed.isoformat()
        if candidate == iso_date and iso_date not in valid:
            valid.append(iso_date)
    return ", ".join(valid) if valid else "no especificadas"
