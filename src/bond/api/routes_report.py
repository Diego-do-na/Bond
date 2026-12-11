"""Report of a finished run.

``GET /runs/{run_id}/report`` -> ``Report``::

    {
      "run_id": "r1",
      "period_start": "2026-06-01",
      "period_end": "2026-11-30",
      "leaks": [{"id": "leak-canva", "kind": "ghost_subscription", "merchant": "Canva", ...}],
      "total_monthly": "727.00",
      "total_annual": "8724.00",
      "transactions_count": 412
    }

* ``404 not_found``: the run does not exist.
* ``409 run_not_finished``: the run is still going (or failed); the UI keeps
  listening to ``/runs/{id}/events`` and asks again on ``done``.

Totals are the sums of the leaks' ``monthly_amount`` / ``annual_amount`` with
2 decimals. The period is the run's; if the run did not record it, it is taken
from the dates of its transactions.
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from fastapi import APIRouter
from fastapi.responses import JSONResponse

from bond.api.errors import error_body
from bond.core import storage
from bond.core.models import Report

router = APIRouter()

FINISHED_STATUSES = frozenset({"done", "finished", "completed"})
_CENT = Decimal("0.01")


@router.get("/runs/{run_id}/report", response_model=Report)
def get_report(run_id: str) -> Report | JSONResponse:
    run = storage.load_run(run_id)
    if run is None:
        return JSONResponse(status_code=404, content=error_body("not_found", "La corrida no existe."))
    if run.status not in FINISHED_STATUSES:
        return JSONResponse(
            status_code=409,
            content=error_body("run_not_finished", "El análisis todavía no termina; espera a que acabe."),
        )
    return build_report(run_id, run.period_start, run.period_end)


def build_report(run_id: str, period_start: date | None, period_end: date | None) -> Report:
    """The ``Report`` of ``run_id`` from storage (leaks, totals, transactions)."""
    leaks = storage.load_leaks(run_id)
    transactions = storage.load_transactions(run_id)
    if period_start is None or period_end is None:
        dates = sorted(t.date for t in transactions)
        today = date.today()
        period_start = period_start or (dates[0] if dates else today)
        period_end = period_end or (dates[-1] if dates else today)
    return Report(
        run_id=run_id,
        period_start=period_start,
        period_end=period_end,
        leaks=leaks,
        total_monthly=sum((leak.monthly_amount for leak in leaks), Decimal(0)).quantize(_CENT),
        total_annual=sum((leak.annual_amount for leak in leaks), Decimal(0)).quantize(_CENT),
        transactions_count=len(transactions),
    )
