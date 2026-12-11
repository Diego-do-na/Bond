"""Helpers compartidos por los tests de contrato de Bond. No lo edites desde una tarea."""
from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal


def tx(day: str, amount, description: str, merchant: str | None = None,
       category: str | None = None, source: str = "s.csv"):
    """Construye una Transaction válida con id derivado."""
    from bond.core.models import Transaction
    d = date.fromisoformat(day)
    amt = Decimal(str(amount))
    return Transaction(
        id=Transaction.make_id(d, amt, description, source),
        date=d, amount=amt, currency="MXN", description=description,
        merchant=merchant, category=category, source=source,
        raw_hash=Transaction.hash_raw(f"{day}|{amount}|{description}"),
    )


def monthly(merchant: str, category: str, amounts: list, start: str = "2026-06-05",
            description: str | None = None):
    """n cargos mensuales consecutivos del mismo comercio."""
    d0 = date.fromisoformat(start)
    out = []
    for i, a in enumerate(amounts):
        # avanza i meses manteniendo el día
        m = (d0.month - 1 + i) % 12 + 1
        y = d0.year + (d0.month - 1 + i) // 12
        d = date(y, m, min(d0.day, 28))
        out.append(tx(d.isoformat(), a, description or merchant.upper(), merchant, category, source=f"{y}-{m:02d}.csv"))
    return out
