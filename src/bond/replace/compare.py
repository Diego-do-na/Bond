"""Comparativa honesta SaaS vs mini-app local por familia (docs/contratos-v2.md §3.9).

Cada familia tiene un SaaS de referencia, un costo anual estimado en MXN y listas
honestas de lo que la mini-app cubre (`covers`) y lo que no cubre (`missing`, por
ejemplo el cotizador no timbra CFDI). Cuando el usuario tiene una fuga en el
workspace que corresponde a esa familia (p. ej. Alegra), se usa el nombre del
servicio y su costo anual real en lugar del estimado.
"""
from __future__ import annotations

from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from typing import Iterable

from bond.core.models import Leak
from bond.product import workspace

_CENTS = Decimal("0.01")
_ZERO = Decimal("0.00")


@dataclass(frozen=True)
class FamilyReference:
    family: str
    saas: str
    default_annual: Decimal
    match_terms: tuple[str, ...]
    covers: tuple[str, ...]
    missing: tuple[str, ...]


REFERENCES: dict[str, FamilyReference] = {
    "cotizador": FamilyReference(
        family="cotizador",
        saas="Alegra",
        default_annual=Decimal("5388.00"),
        match_terms=("alegra", "cotiza", "bind", "invoice"),
        covers=(
            "Catálogo de clientes y productos",
            "Cotizaciones con partidas, subtotal, IVA (16 %) y total calculados",
            "Estados de seguimiento (borrador, enviada, aceptada)",
            "Edición de campos en lenguaje natural y exportación local",
        ),
        missing=(
            "Facturación electrónica y timbrado fiscal (CFDI ante el SAT)",
            "Conciliación bancaria automática",
            "Contabilidad fiscal y declaraciones",
            "Soporte telefónico o multiusuario en la nube",
        ),
    ),
    "inventario": FamilyReference(
        family="inventario",
        saas="Sortly",
        default_annual=Decimal("3588.00"),
        match_terms=("sortly", "zoho inventory", "bind", "inventario"),
        covers=(
            "Catálogo de productos con SKU, costo, precio y stock mínimo",
            "Registro de entradas, salidas y ajustes con existencia calculada",
            "Valor total del inventario calculado al momento",
        ),
        missing=(
            "Escaneo de códigos de barras desde app móvil nativa",
            "Sincronización con tiendas en línea (Shopify, Mercado Libre)",
            "Múltiples almacenes con permisos por usuario",
        ),
    ),
    "agenda": FamilyReference(
        family="agenda",
        saas="Calendly",
        default_annual=Decimal("2880.00"),
        match_terms=("calendly", "agendapro", "agenda", "citas", "booking"),
        covers=(
            "Directorio de clientes y catálogo de servicios con duración y precio",
            "Registro y estado de citas (pendiente, confirmada, completada, cancelada)",
            "Control de recordatorios enviados y notas por cita",
        ),
        missing=(
            "Página pública de reservas en línea para que el cliente elija horario",
            "Sincronización bidireccional con Google Calendar o Outlook",
            "Envío automático de recordatorios por WhatsApp o SMS",
        ),
    ),
    "gastos_compartidos": FamilyReference(
        family="gastos_compartidos",
        saas="Splitwise",
        default_annual=Decimal("1080.00"),
        match_terms=("splitwise", "tricount", "gastos compartidos"),
        covers=(
            "Registro de gastos compartidos con fecha, monto y quién pagó",
            "Cálculo automático de monto por persona y total pagado por participante",
            "Control de gastos liquidados y pendientes",
        ),
        missing=(
            "App móvil sincronizada en tiempo real entre varios teléfonos",
            "Conversión automática multimoneda en viajes internacionales",
            "Escaneo OCR de tickets con reparto por renglón",
        ),
    ),
    "suscripciones": FamilyReference(
        family="suscripciones",
        saas="Rocket Money",
        default_annual=Decimal("1440.00"),
        match_terms=("rocket money", "bobby", "truebill", "suscripciones"),
        covers=(
            "Lista centralizada de servicios, costo mensual, anual y día de cobro",
            "Asignación de responsable por miembro de la familia y gasto por persona",
            "Bandera de plan compartido y suscripción activa",
        ),
        missing=(
            "Cancelación automática gestionada por terceros",
            "Conexión directa con bancos o alertas push en celular",
        ),
    ),
    "presupuesto": FamilyReference(
        family="presupuesto",
        saas="YNAB",
        default_annual=Decimal("1980.00"),
        match_terms=("ynab", "fintonic", "mint", "presupuesto"),
        covers=(
            "Topes mensuales editables por categoría de gasto",
            "Gasto real sembrado directamente desde tus estados de cuenta en Bond",
            "Cálculo automático de saldo disponible por categoría",
        ),
        missing=(
            "Sincronización bancaria automática en vivo",
            "App móvil nativa para registrar gastos en efectivo al instante",
            "Metas compartidas en tiempo real con otras cuentas",
        ),
    ),
}

_FAMILY_ALIASES: dict[str, str] = {
    "cotizaciones": "cotizador",
    "cotizador": "cotizador",
    "inventario": "inventario",
    "agenda": "agenda",
    "agenda_citas": "agenda",
    "gastos_compartidos": "gastos_compartidos",
    "suscripciones": "suscripciones",
    "suscripciones_familia": "suscripciones",
    "presupuesto": "presupuesto",
}


def normalize_family(family: str) -> str:
    """Normaliza alias históricos (p. ej. `cotizaciones` -> `cotizador`)."""
    key = family.strip().lower()
    if key in _FAMILY_ALIASES:
        return _FAMILY_ALIASES[key]
    raise ValueError(f"Familia desconocida: {family!r}")


def _find_user_leak(ref: FamilyReference, leaks: Iterable[Leak]) -> Leak | None:
    best: Leak | None = None
    for leak in leaks:
        merchant = leak.merchant.lower()
        if any(term in merchant for term in ref.match_terms):
            if best is None or leak.annual_amount > best.annual_amount:
                best = leak
    return best


def compare(family: str, *, leaks: Iterable[Leak] | None = None) -> dict:
    """Devuelve la comparativa honesta ``Compare`` para ``family``.

    Si ``leaks`` es ``None``, consulta las fugas actuales del workspace para
    reflejar el costo anual real del usuario cuando existe un SaaS de esa familia.
    """
    canonical = normalize_family(family)
    ref = REFERENCES[canonical]
    if leaks is None:
        user_leaks = [leak for leak, status in workspace.leaks() if status != "ignored"]
    else:
        user_leaks = list(leaks)
    matched = _find_user_leak(ref, user_leaks)
    saas = matched.merchant if matched is not None else ref.saas
    saas_annual = (
        matched.annual_amount.quantize(_CENTS, rounding=ROUND_HALF_UP)
        if matched is not None
        else ref.default_annual
    )
    return {
        "saas": saas,
        "saas_annual": saas_annual,
        "app_annual": _ZERO,
        "covers": list(ref.covers),
        "missing": list(ref.missing),
    }


__all__ = ["FamilyReference", "REFERENCES", "compare", "normalize_family"]
