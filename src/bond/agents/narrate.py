"""Pure functions that turn leaks and decisions into human explanations.

Every function returns a plain dict shaped like ``bond.api.v2.schemas.Explain``
(``short``, ``detail``, ``method``, ``trace``), so it can be put in
``AgentEvent.data["explain"]`` and in API responses without conversion.

Levels:

* ``short``: one natural sentence in Mexican Spanish. Money always formatted
  as ``$1,099``; never raw confidences (``0.85``) or "porque La categoría…".
* ``detail``: two or three sentences with the evidence.
* ``method`` + ``trace``: the rules and thresholds that were applied.

Nothing here calls the network or an LLM, and nothing reads transaction
descriptions: only ``Leak`` fields (merchant, amounts, ``details``).
"""
from __future__ import annotations

from decimal import Decimal, InvalidOperation
from typing import Any

from bond.core.models import ActionKind, Leak, LeakKind

PRICE_INCREASE_THRESHOLD = Decimal("300")
GHOST_CONFIDENCE_THRESHOLD = 0.6

__all__ = [
    "GHOST_CONFIDENCE_THRESHOLD",
    "PRICE_INCREASE_THRESHOLD",
    "confidence_label",
    "explain_action",
    "explain_decision",
    "explain_leak",
    "explain_replacement",
    "money",
]


# --- formatting --------------------------------------------------------------


def _dec(value: Any) -> Decimal:
    try:
        return Decimal(str(value))
    except (InvalidOperation, ValueError):
        return Decimal("0")


def money(value: Any) -> str:
    """``1099`` -> ``$1,099``; ``1099.5`` -> ``$1,099.50``."""
    amount = _dec(value)
    if amount == amount.to_integral_value():
        return f"${amount:,.0f}"
    return f"${amount:,.2f}"


def confidence_label(confidence: float) -> str:
    """Words instead of a raw number."""
    if confidence >= 0.85:
        return "muy segura"
    if confidence >= 0.7:
        return "bastante segura"
    if confidence >= GHOST_CONFIDENCE_THRESHOLD:
        return "razonablemente segura"
    return "poco segura"


def _pct(confidence: float) -> str:
    return f"{round(confidence * 100)} %"


def _times(n: Any) -> str:
    try:
        count = int(n)
    except (TypeError, ValueError):
        return "varias veces"
    return "1 vez" if count == 1 else f"{count} veces"


def _explain(short: str, detail: str, method: str, trace: list[dict]) -> dict:
    steps = [
        {"step": i, "tool": s["tool"], "input": s.get("input", {}),
         "output_summary": s["output_summary"], "ms": 0}
        for i, s in enumerate(trace, start=1)
    ]
    return {"short": short, "detail": detail, "method": method, "trace": steps}


def _leak_input(leak: Leak) -> dict:
    return {
        "leak_id": leak.id,
        "kind": leak.kind.value,
        "monthly": str(_dec(leak.monthly_amount).quantize(Decimal("0.01"))),
        "annual": str(_dec(leak.annual_amount).quantize(Decimal("0.01"))),
        "confidence_pct": round(leak.confidence * 100),
    }


# --- leaks -------------------------------------------------------------------


def _leak_texts(leak: Leak) -> tuple[str, str, str]:
    """(short, detail, method) for the detection of ``leak``."""
    d = leak.details or {}
    m = leak.merchant
    monthly, annual = money(leak.monthly_amount), money(leak.annual_amount)
    sure = confidence_label(leak.confidence)

    if leak.kind == LeakKind.ghost_subscription:
        months = d.get("months")
        since = f" desde hace {months} meses" if months else ""
        return (
            f"Pagas {monthly} al mes a {m} sin señales de que lo uses.",
            f"Es un cargo que se repite cada mes{since} y no hay otros movimientos que indiquen uso. "
            f"Suma {annual} al año. Estamos {sure} de que es una suscripción olvidada.",
            "Busqué cargos recurrentes del mismo comercio, con monto parecido y periodicidad mensual, "
            "y descarté los que tienen compras frecuentes alrededor.",
        )
    if leak.kind == LeakKind.price_increase:
        old, new = d.get("old_price"), d.get("new_price")
        change = f"subió de {money(old)} a {money(new)}" if old and new else "subió de precio"
        return (
            f"{m} {change} y ahora te cuesta {annual} más al año.",
            f"El cargo mensual {change}"
            + (f" desde el {d['since']}" if d.get("since") else "")
            + f". La diferencia suma {annual} al año. Estamos {sure} de que no fue un cargo distinto.",
            "Comparé los cargos recurrentes de un mismo comercio: si el monto sube y se queda en el "
            "nuevo nivel varios periodos, lo marco como aumento de precio.",
        )
    if leak.kind == LeakKind.duplicate_charge:
        dates = d.get("dates") or []
        when = f" ({' y '.join(map(str, dates))})" if dates else ""
        return (
            f"{m} te cobró {monthly} dos veces seguidas.",
            f"Hay dos cargos idénticos{when} por el mismo monto y comercio, sin un motivo que los separe. "
            f"Estamos {sure} de que el segundo es un error.",
            "Busqué cargos con el mismo comercio y monto en una ventana de días muy corta, "
            "descartando comercios donde es normal pagar varias veces.",
        )
    if leak.kind == LeakKind.avoidable_fee:
        n = d.get("occurrences")
        how = "una sola vez" if n == 1 else f"{_times(n)}" if n else "en tu estado de cuenta"
        return (
            f"El banco te cobró {annual} en comisiones evitables ({m.split(': ')[-1]}).",
            f"Esta comisión apareció {how} y suma {annual} al año. "
            f"Estamos {sure} de que es una comisión que se puede evitar o reclamar.",
            "Identifiqué cargos del banco por conceptos como manejo de cuenta, sobregiro o cuota anual "
            "y revisé cuántas veces se repiten.",
        )
    if leak.kind == LeakKind.free_trial_converted:
        days = d.get("days_to_convert")
        gap = f" {days} días después" if days else ""
        return (
            f"Tu prueba gratis de {m} se convirtió en un cobro de {monthly} al mes.",
            f"Primero hubo un cargo mínimo de prueba ({money(d.get('trial_amount'))}) y"
            f"{gap} llegó el cargo completo. Suma {annual} al año si sigues pagándolo. "
            f"Estamos {sure} de que no era tu intención.",
            "Busqué un cargo pequeño seguido por el cargo completo del mismo comercio "
            "entre 6 y 31 días después.",
        )
    if leak.kind == LeakKind.fx_fee:
        n = d.get("occurrences")
        return (
            f"Pagas {monthly} al mes en comisiones por convertir dólares.",
            f"Detectamos {_times(n)} un cargo extra pegado a un cobro en dólares"
            + (f" (cada comisión: {money(d['fee_each'])})" if d.get("fee_each") else "")
            + f". Suma {annual} al año. Estamos {sure} de que son comisiones por conversión.",
            "Emparejé cada cargo en dólares con la comisión por conversión del mismo día "
            "y promedié el costo mensual.",
        )
    if leak.kind == LeakKind.overlapping_service:
        names = [str(x) for x in (d.get("overlaps_with") or [])]
        listed = ", ".join(names) if names else "otros servicios"
        return (
            f"Pagas {m} junto con {listed}, que hacen algo parecido.",
            f"Tienes varios servicios activos de la misma categoría. Quedarte con uno podría ahorrarte "
            f"{annual} al año. Estamos {sure} de que se traslapan.",
            "Agrupé tus suscripciones activas por categoría y marqué las categorías con más de una.",
        )
    return (
        f"Detectamos un cargo a revisar en {m}: {annual} al año.",
        f"Suma {annual} al año. Estamos {sure} de que vale la pena revisarlo.",
        "Regla de detección propia de este tipo de fuga.",
    )


def explain_leak(leak: Leak) -> dict:
    """Explain why ``leak`` was detected (before deciding what to do)."""
    short, detail, method = _leak_texts(leak)
    return _explain(
        short,
        detail,
        method,
        [
            {
                "tool": f"auditor.detect.{leak.kind.value}",
                "input": _leak_input(leak),
                "output_summary": f"fuga detectada, seguridad {_pct(leak.confidence)}",
            }
        ],
    )


# --- decisions ---------------------------------------------------------------


def explain_decision(
    leak: Leak,
    kind: ActionKind,
    feasibility: Any | None = None,
) -> dict:
    """Explain what to do with ``leak`` (cancel, claim, replace, ignore/report)."""
    d = leak.details or {}
    m = leak.merchant
    monthly, annual = money(leak.monthly_amount), money(leak.annual_amount)
    sure = confidence_label(leak.confidence)
    category = d.get("category")
    rule: str
    short: str
    detail: str
    method: str
    rule_id: str

    if kind == ActionKind.replace_with_miniapp:
        family = getattr(feasibility, "family", None)
        what = f" de tipo {family.replace('_', ' ')}" if family else ""
        short = (
            f"Reemplaza {m} con una mini-app: hoy pagas {annual} al año por algo "
            "que puedes tener a tu medida."
        )
        detail = (
            f"{m} es software y Bond puede construir una alternativa{what} con lo que realmente usas. "
            f"Eso evitaría el gasto de {annual} al año. Estamos {sure} de que es una fuga."
        )
        method = (
            "Si la fuga es una suscripción de software y el evaluador dice que es reemplazable, "
            "propongo una mini-app en lugar de cancelar."
        )
        rule_id = "ghost.software_replaceable"

    elif kind == ActionKind.cancel_email:
        if leak.kind == LeakKind.price_increase:
            old, new = d.get("old_price"), d.get("new_price")
            change = f"subió de {money(old)} a {money(new)}" if old and new else "subió de precio"
            short = f"Cancela {m}: {change} y el aumento te cuesta {annual} al año."
            detail = (
                f"El aumento anual supera el umbral de {money(PRICE_INCREASE_THRESHOLD)}, "
                f"así que vale la pena actuar. Un correo de cancelación o renegociación queda listo para revisar."
            )
            rule_id = "price_increase.above_threshold"
            method = (
                f"Aumento anual de {money(PRICE_INCREASE_THRESHOLD)} o más: propongo cancelar. "
                "Menos que eso se ignora."
            )
        elif leak.kind == LeakKind.free_trial_converted:
            short = f"Cancela {m}: tu prueba gratis pasó a cobrarte {monthly} al mes."
            detail = (
                f"La prueba terminó y empezó el cobro completo, que suma {annual} al año. "
                "Si no lo quieres, cancelar cuanto antes evita el siguiente cargo."
            )
            rule_id = "trial.cancel"
            method = "Una prueba gratis que se convirtió en cobro recurrente se propone cancelar."
        else:
            short = f"Cancela {m}: pagas {monthly} al mes y no hay señales de uso que lo justifiquen."
            replaceability = ""
            if feasibility is not None and category == "software" and not getattr(feasibility, "replaceable", True):
                replaceability = " No hay una mini-app viable que lo sustituya."
            detail = (
                f"Es un cargo recurrente que suma {annual} al año.{replaceability} "
                f"Estamos {sure} de que es una fuga, así que dejo listo un correo de cancelación."
            )
            rule_id = "ghost.cancel"
            method = (
                f"Una suscripción recurrente con seguridad de {_pct(GHOST_CONFIDENCE_THRESHOLD)} o más "
                "se propone cancelar; si es software reemplazable, se propone una mini-app."
            )

    elif kind == ActionKind.claim_email:
        if leak.kind == LeakKind.duplicate_charge:
            short = f"Reclama a {m}: te cobraron {monthly} dos veces."
            detail = (
                f"El segundo cargo es idéntico al primero, así que corresponde un reembolso de {monthly}. "
                f"Estamos {sure} de que es un error, y dejo listo el correo de reclamo."
            )
            rule_id = "duplicate.claim"
            method = "Un cargo duplicado siempre se propone reclamar."
        else:
            short = f"Reclama la comisión de {m.split(': ')[-1]}: fue un cobro puntual de {annual}."
            detail = (
                "Al aparecer una sola vez, es probable que el banco la devuelva si la pides. "
                "Dejo listo el correo de reclamo."
            )
            rule_id = "fee.claim_one_off"
            method = "Una comisión que aparece una sola vez se propone reclamar; si se repite, solo se reporta."

    else:  # ignore / solo reportar
        if leak.kind == LeakKind.price_increase:
            short = f"No hagas nada con {m}: el aumento es de solo {annual} al año."
            detail = (
                f"Está por debajo del umbral de {money(PRICE_INCREASE_THRESHOLD)} al año, "
                "así que el esfuerzo de cancelar no compensa. Queda en el reporte por si cambia."
            )
            rule_id = "price_increase.below_threshold"
            method = f"Un aumento anual menor a {money(PRICE_INCREASE_THRESHOLD)} se ignora."
        elif leak.kind == LeakKind.ghost_subscription:
            short = f"Deja {m} por ahora: aún no estamos seguros de que sea una fuga."
            detail = (
                f"El patrón es recurrente ({annual} al año), pero la seguridad es baja "
                f"(menos de {_pct(GHOST_CONFIDENCE_THRESHOLD)}). Lo dejo en el reporte sin proponer acciones."
            )
            rule_id = "ghost.low_confidence"
            method = f"Si la seguridad es menor a {_pct(GHOST_CONFIDENCE_THRESHOLD)}, se ignora la fuga."
        elif leak.kind == LeakKind.avoidable_fee:
            n = d.get("occurrences")
            short = f"Solo te aviso de la comisión de {m.split(': ')[-1]}: se repite y suma {annual} al año."
            detail = (
                f"Apareció {_times(n)}, así que no es un error puntual que el banco devuelva. "
                "Revisa si tu cuenta tiene una opción sin comisión."
                if n
                else "No pudimos confirmar que sea un cargo puntual, así que no se reclama. "
                "Revisa si tu cuenta tiene una opción sin comisión."
            )
            rule_id = "fee.recurring_report_only"
            method = "Una comisión recurrente (o sin conteo confirmado) solo se reporta; no se reclama."
        elif leak.kind == LeakKind.fx_fee:
            short = f"Solo te aviso: las comisiones por convertir dólares te cuestan {monthly} al mes."
            detail = (
                f"Suman {annual} al año. No hay nada que reclamar: es el costo de pagar en dólares. "
                "Pagar en pesos o usar una tarjeta sin comisión por divisa lo evitaría."
            )
            rule_id = "fx_fee.report_only"
            method = "Las comisiones por divisas son un cobro normal del banco: solo se reportan."
        elif leak.kind == LeakKind.overlapping_service:
            names = [str(x) for x in (d.get("overlaps_with") or [])]
            listed = ", ".join(names) if names else "otros servicios"
            short = f"Solo te aviso: {m} se traslapa con {listed}."
            detail = (
                f"Decidir cuál conservar es tuyo; Bond no cancela por ti uno de dos servicios válidos. "
                f"Quedarte con uno ahorraría hasta {annual} al año."
            )
            rule_id = "overlap.report_only"
            method = "Servicios traslapados solo se reportan; la elección de cuál conservar es del usuario."
        else:
            short = f"Solo te aviso de {m}: {annual} al año, sin acción por ahora."
            detail = "Queda en el reporte para que lo revises."
            rule_id = "default.report_only"
            method = "Sin regla de acción para este tipo de fuga: solo se reporta."

    return _explain(
        short,
        detail,
        method,
        [
            {
                "tool": "auditor.detect",
                "input": _leak_input(leak),
                "output_summary": f"{leak.kind.value}, seguridad {_pct(leak.confidence)}",
            },
            {
                "tool": "policy.decide",
                "input": {
                    "rule": rule_id,
                    "price_increase_threshold": str(PRICE_INCREASE_THRESHOLD),
                    "ghost_confidence_threshold_pct": round(GHOST_CONFIDENCE_THRESHOLD * 100),
                    "category": category if isinstance(category, str) else None,
                    "replaceable": getattr(feasibility, "replaceable", None),
                },
                "output_summary": kind.value,
            },
        ],
    )


def explain_action(leak: Leak, action: Any, feasibility: Any | None = None) -> dict:
    """Same as :func:`explain_decision`, from an ``Action``."""
    return explain_decision(leak, action.kind, feasibility)


# --- replacement (builder) ---------------------------------------------------


def explain_replacement(
    merchant: str,
    *,
    replaceable: bool,
    family: str | None = None,
    reason: str | None = None,
    name: str | None = None,
    tables: int | None = None,
) -> dict:
    """Explain the builder's verdict for ``merchant``."""
    if replaceable and name:
        short = f"Propuse {name} para reemplazar {merchant}."
        detail = (
            f"La mini-app tiene {tables} tablas con lo que realmente usas de {merchant}. "
            "Queda como borrador: no se publica hasta que la confirmes."
            if tables
            else f"Queda como borrador de {merchant}: no se publica hasta que la confirmes."
        )
    elif replaceable:
        short = f"{merchant} se puede reemplazar, pero todavía no armé la mini-app."
        detail = "El evaluador dice que es viable; falta diseñar y validar la mini-app."
    else:
        short = f"No propongo una mini-app para {merchant}: {reason or 'no es un servicio que se pueda reemplazar'}"
        detail = "Si no hay una familia de mini-app que cubra lo que hace el servicio, es mejor no inventar una."
    return _explain(
        short,
        detail,
        "Evalué el servicio contra las familias de mini-apps disponibles y, si encaja, diseñé la mini-app y la validé.",
        [
            {
                "tool": "builder.evaluate_replacement",
                "input": {"family": family},
                "output_summary": "reemplazable" if replaceable else "no reemplazable",
            },
            *(
                [{"tool": "builder.propose_miniapp", "input": {"family": family},
                  "output_summary": f"{tables} tablas"}]
                if replaceable and name
                else []
            ),
        ],
    )
