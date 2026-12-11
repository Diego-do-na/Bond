"""Catalog of common merchants in Mexico: pattern -> canonical name and category.

Order matters: the first pattern that matches wins, so specific entries go
before generic ones (e.g. "Uber One" before "Uber").
"""

import re

OPTIONAL_CATEGORIES = frozenset({"streaming", "gym", "software", "delivery"})

_BANK_FEE = "Comisión bancaria"
# Optional separator seen between words in statements: "MICROSOFT*365", "SMART-FIT".
_SEP = r"[\s*._-]*"


def _entry(pattern: str, canonical: str, category: str) -> tuple[re.Pattern[str], str, str]:
    return re.compile(pattern.replace("~", _SEP), re.IGNORECASE), canonical, category


MERCHANTS: list[tuple[re.Pattern[str], str, str]] = [
    # Unambiguous bank fees: they win even if a merchant is named in the line.
    _entry(r"\b(COMISI[OÓ]N|ANUALIDAD)\b.*\b(TARJETA|TDC)\b", _BANK_FEE, "bank_fee"),
    _entry(r"MANEJO~DE~CUENTA|INTERES(ES)?~MORATORIOS?", _BANK_FEE, "bank_fee"),
    # Streaming
    _entry(r"NETFLIX", "Netflix", "streaming"),
    _entry(r"SPOTIFY", "Spotify", "streaming"),
    _entry(r"\bDISNEY~(\+|PLUS\b)", "Disney+", "streaming"),
    _entry(r"\bHBO(~MAX)?\b|\bMAX\.COM\b", "HBO Max", "streaming"),
    _entry(r"AMAZON~PRIME|\bPRIME~VIDEO\b", "Amazon Prime", "streaming"),
    _entry(r"YOUTUBE", "YouTube Premium", "streaming"),
    _entry(r"APPLE~MUSIC", "Apple Music", "streaming"),  # before the generic Apple
    # Software
    _entry(r"ICLOUD", "iCloud", "software"),
    _entry(r"\bAPPLE\b", "Apple", "software"),
    _entry(r"MICROSOFT~365|OFFICE~365|\bM365\b", "Microsoft 365", "software"),
    _entry(r"MICROSOFT|\bMSFT\b", "Microsoft", "software"),
    _entry(r"GOOGLE", "Google", "software"),
    _entry(r"\bADOBE", "Adobe", "software"),
    _entry(r"\bCANVA\b", "Canva", "software"),
    _entry(r"DROPBOX", "Dropbox", "software"),
    _entry(r"\bZOOM\b", "Zoom", "software"),
    _entry(r"\bSLACK\b", "Slack", "software"),
    _entry(r"\bNOTION\b", "Notion", "software"),
    _entry(r"GITHUB", "GitHub", "software"),
    _entry(r"SHOPIFY", "Shopify", "software"),
    _entry(r"\bWIX\b", "Wix", "software"),
    _entry(r"SQUARESPACE|\bSQSP\b", "Squarespace", "software"),
    _entry(r"MAILCHIMP", "Mailchimp", "software"),
    _entry(r"HUBSPOT", "HubSpot", "software"),
    _entry(r"QUICKBOOKS|\bINTUIT\b", "QuickBooks", "software"),
    _entry(r"\bALEGRA\b", "Alegra", "software"),
    _entry(r"\bBIND\b", "Bind", "software"),
    _entry(r"CONTPAQ", "Contpaqi", "software"),
    _entry(r"DUOLINGO", "Duolingo", "software"),
    _entry(r"\bAWS\b|AMAZON~WEB~SERVICES", "AWS", "software"),  # before Amazon
    # Telecom
    _entry(r"TELCEL", "Telcel", "telecom"),
    _entry(r"\bAT~&~T\b|\bATT\b", "AT&T", "telecom"),
    _entry(r"TELMEX", "Telmex", "telecom"),
    _entry(r"TOTAL~PLAY", "Totalplay", "telecom"),
    _entry(r"\bIZZI\b", "Izzi", "telecom"),
    _entry(r"MEGACABLE", "Megacable", "telecom"),
    # Utilities
    _entry(r"\bCFE\b|COMISI[OÓ]N~FEDERAL~DE~ELECTRICIDAD", "CFE", "utilities"),
    # Gyms
    _entry(r"SMART~FIT", "Smart Fit", "gym"),
    _entry(r"SPORTS?~WORLD", "Sports World", "gym"),
    # Delivery and transport
    _entry(r"UBER~ONE", "Uber One", "delivery"),
    _entry(r"UBER~EATS", "Uber Eats", "delivery"),
    _entry(r"\bUBER\b", "Uber", "transport"),
    _entry(r"RAPPI~(PRO|PRIME)", "Rappi Pro", "delivery"),
    _entry(r"\bRAPPI", "Rappi", "delivery"),
    _entry(r"DIDI~FOOD", "DiDi Food", "delivery"),
    _entry(r"\bDIDI", "DiDi", "transport"),
    # Marketplaces
    _entry(r"MERCADO~LIBRE", "Mercado Libre", "marketplace"),
    _entry(r"AMAZON|\bAMZN\b", "Amazon", "marketplace"),
    # Fuel (before groceries: "OXXO GAS" is not a convenience store charge)
    _entry(r"OXXO~GAS", "OXXO Gas", "fuel"),
    _entry(r"PEMEX", "Pemex", "fuel"),
    _entry(r"GASOLINER[IÍ]?A|\bGASOLINA\b", "Gasolinera", "fuel"),
    # Groceries
    _entry(r"WAL~MART", "Walmart", "groceries"),
    _entry(r"BODEGA~AURRER[AÁ]", "Bodega Aurrera", "groceries"),
    _entry(r"SORIANA", "Soriana", "groceries"),
    _entry(r"CHEDRAUI", "Chedraui", "groceries"),
    _entry(r"\bLA~COMER\b", "La Comer", "groceries"),
    _entry(r"COSTCO", "Costco", "groceries"),
    _entry(r"\bOXXO\b", "OXXO", "groceries"),
    # Food and health
    _entry(r"STARBUCKS", "Starbucks", "food"),
    _entry(r"DOMINO'?S", "Domino's", "food"),
    _entry(r"FARMACIAS?~(GUADALAJARA|DEL~AHORRO)", "Farmacia", "health"),
    # Payroll and other income
    _entry(r"\bN[OÓ]MINA\b", "Nómina", "payroll"),
    _entry(r"SPEI~RECIBIDO", "SPEI recibido", "income"),
    # Generic bank fees go last: "SMART FIT ANUALIDAD" belongs to the gym.
    _entry(r"\bCOMISI([OÓ]N|ONES)\b|\bANUALIDAD\b", _BANK_FEE, "bank_fee"),
]


def classify(description_norm: str) -> tuple[str | None, str]:
    """Return (canonical, category); (None, "other") when nothing matches."""
    for pattern, canonical, category in MERCHANTS:
        if pattern.search(description_norm):
            return canonical, category
    return None, "other"


def is_optional(category: str) -> bool:
    """True for services the user can drop without losing a basic need."""
    return category in OPTIONAL_CATEGORIES
