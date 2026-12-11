"""Decide si el SaaS de una fuga se puede reemplazar por una mini-app propia.

`evaluate(leak) -> Feasibility` aplica primero reglas sobre el comercio y su
categoría (`leak.details["category"]`; si falta, la del catálogo de comercios).
Solo un comercio de categoría `software` que no está en ninguna lista se
pregunta a Claude (tier `light`). En modo dry, o si la llamada falla, ese caso
queda como no reemplazable.

Familias reemplazables (`FAMILIES`):

* cotizaciones: Alegra; "cotización", "presupuesto", "quote".
* agenda: Calendly; "agenda", "citas", "reservas", "booking".
* inventario: Bind; "inventario", "almacén", "stock".
* crm: Zoho, HubSpot (plan gratuito o básico); "crm", "prospectos".
* facturacion_simple (1 usuario, sin timbrado fiscal): Invoice Simple,
  Invoicely; "facturación simple", "invoice".
* formularios: Jotform, Typeform; "formulario", "encuesta", "forms".

No reemplazables (`NOT_REPLACEABLE`, gana sobre las familias):

* contabilidad fiscal: QuickBooks, Contpaqi, Zoho Books; "contabilidad",
  "fiscal", "CFDI", "timbrado".
* nómina.
* bancos y comisiones bancarias.
* hosting y sitios web: GoDaddy, Hostinger, Wix, Squarespace.
* correo: Google Workspace, Microsoft 365, Zoho Mail, Mailchimp.
* e-commerce con pagos: Shopify; "tienda en línea", "ecommerce".

Una categoría distinta de `software` u `other` (streaming, gym, telecom, etc.)
nunca es reemplazable.
"""
from __future__ import annotations

import re
import unicodedata

from pydantic import BaseModel, Field, ValidationError

from bond.core import llm
from bond.core.models import Leak
from bond.ingest.merchants import classify


def _patterns(*patterns: str) -> re.Pattern[str]:
    """Match any pattern as whole words of a normalized (lowercase, no accents) name."""
    return re.compile(r"\b(?:" + "|".join(patterns) + r")\b")


FAMILIES: dict[str, re.Pattern[str]] = {
    "cotizaciones": _patterns("alegra", r"cotiza\w*", r"presupuestos?", r"quot(?:e|es|ing|ation)"),
    "agenda": _patterns("calendly", "agenda", "citas", r"reservas?", "reservaciones", "booking"),
    "inventario": _patterns("bind", r"inventarios?", "almacen", "stock", "inventory"),
    "crm": _patterns("zoho", "hubspot", "crm", r"prospectos?"),
    "facturacion_simple": _patterns("invoice simple", "invoicely", "invoice", "facturacion simple"),
    "formularios": _patterns("jotform", "typeform", r"formularios?", r"encuestas?", "forms"),
}

NOT_REPLACEABLE: dict[str, re.Pattern[str]] = {
    "la contabilidad fiscal": _patterns(
        r"quick ?books", "intuit", r"contpaq\w*", "zoho books", r"contab\w*", "contador",
        "fiscal", "cfdi", r"timbr\w*",
    ),
    "la nómina": _patterns(r"nominas?", "payroll"),
    "los servicios bancarios": _patterns(
        r"banc\w*", "bank", "bbva", "banorte", "santander", "hsbc", "banamex", "scotiabank",
    ),
    "el hosting o sitio web": _patterns(
        "hosting", "hostinger", "godaddy", "hostgator", "wix", "squarespace", "sqsp", r"dominios?",
    ),
    "el correo": _patterns(
        "google workspace", "g ?suite", "microsoft 365", "office 365", "zoho mail", "correo",
        "e?mail", "mailchimp",
    ),
    "el comercio en línea con pagos": _patterns(
        "shopify", "tienda ?nube", "woocommerce", "e ?commerce", "tienda en linea",
    ),
}

_FAMILY_LABELS = {
    "cotizaciones": "cotizaciones",
    "agenda": "agenda y citas",
    "inventario": "inventario simple",
    "crm": "CRM básico",
    "facturacion_simple": "facturación simple de un usuario",
    "formularios": "formularios",
}

# Categories that do not rule a merchant out: the catalog labels unknown ones "other".
_OPEN_CATEGORIES = frozenset({"software", "other"})


class Feasibility(BaseModel):
    replaceable: bool
    family: str | None
    reason_es: str
    confidence: float = Field(ge=0, le=1)


def evaluate(leak: Leak, *, run_id: str | None = None) -> Feasibility:
    """Rules first; Claude only for software merchants that no list knows."""
    name = _normalize(leak.merchant)
    category = leak.details.get("category") or classify(leak.merchant)[1]

    for label, pattern in NOT_REPLACEABLE.items():
        if pattern.search(name):
            return _no(f"No conviene reemplazarlo: {label} requiere un proveedor especializado.", 0.95)

    if category not in _OPEN_CATEGORIES:
        return _no("No es un software que se pueda sustituir con una mini-app.", 0.95)

    for family, pattern in FAMILIES.items():
        if pattern.search(name):
            return Feasibility(
                replaceable=True,
                family=family,
                reason_es=f"Una mini-app propia puede cubrir {_FAMILY_LABELS[family]}.",
                confidence=0.9,
            )

    if category != "software":
        return _no("No reconocemos este servicio como un software reemplazable.", 0.6)
    return _ask_llm(leak, run_id)


def _ask_llm(leak: Leak, run_id: str | None) -> Feasibility:
    prompt = (
        "¿Se puede reemplazar este software por una mini-app propia de tablas, formularios y listas?\n"
        f"Comercio: {leak.merchant}\n"
        f"Monto mensual (MXN): {leak.monthly_amount}\n"
        f"Solo es reemplazable si cae en una de estas familias: {', '.join(FAMILIES)}.\n"
        f"Nunca es reemplazable si se trata de: {', '.join(NOT_REPLACEABLE)}.\n"
        "Si no conoces el servicio, responde replaceable=false y family=null. "
        "reason_es: una frase en español de México."
    )
    try:
        result = llm.complete(
            prompt,
            tier="light",
            json_schema=Feasibility.model_json_schema(),
            already_redacted=True,
            run_id=run_id,
            agent="builder",
        )
        if result.json.get("stub"):
            return _no("No pudimos confirmar que este servicio se pueda reemplazar.", 0.0)
        answer = Feasibility.model_validate(result.json)
    except (llm.LLMError, ValidationError):
        return _no("No pudimos evaluar este servicio; lo dejamos como no reemplazable.", 0.0)

    if not answer.replaceable:
        return answer.model_copy(update={"family": None})
    if answer.family not in FAMILIES:
        return _no("El servicio no entra en las familias que podemos reemplazar.", answer.confidence)
    return answer


def _no(reason_es: str, confidence: float) -> Feasibility:
    return Feasibility(replaceable=False, family=None, reason_es=reason_es, confidence=confidence)


def _normalize(name: str) -> str:
    plain = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode()
    return " ".join(re.sub(r"[^a-z0-9]+", " ", plain.lower()).split())
