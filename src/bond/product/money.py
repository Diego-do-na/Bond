"""Dinero v2: builds the `/v2/money/*` payloads from the workspace and the insights.

Conventions
    * Amounts are ``Decimal`` with 2 decimals; positive = charge. *Expenses* are the
      sum of the charges (``amount > 0``) and *income* is minus the sum of the
      credits (``amount < 0``) of the period; ``balance = income - expenses``.
    * Categories come from ``bond.insights.categorize`` (user corrections first).
      ``by_category`` only breaks down expenses, so its amounts add up to
      ``expenses`` and the shares add up to 1.
    * Merchants come from ``bond.insights.merchants_norm`` (variants grouped).
    * Statements carry no running balance, so the starting balance of every
      projection is ``0.00`` and the ``explain`` says so: figures are margins
      relative to today, not account balances.
    * Every payload has ``explain`` (short / detail / method / trace) and
      ``tx_refs`` (transaction ids behind the numbers, for "¿De dónde sale?").
      Ids are never free text; descriptions are never put in ``explain`` or logs.
    * Time "today" is the date of the latest transaction of the workspace, so the
      figures are reproducible over a fixed statement.

Each public function returns a plain ``dict`` ready for the matching schema (plus
``tx_refs``). ``workspace.NoData`` is raised when a route needs data and the
workspace is empty.
"""
from __future__ import annotations

import math
import time
from collections import defaultdict
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

from sqlalchemy import select

from bond.api.v2.schemas import CATEGORIES, Period
from bond.core import storage
from bond.core.config import get_settings
from bond.core.models import Leak, Transaction
from bond.insights import anomalies as anom
from bond.insights import categorize as cat
from bond.insights import changepoints as cps
from bond.insights import forecast as fc
from bond.insights import income as inc
from bond.insights import merchants_norm as mnorm
from bond.insights import upcoming as upc
from bond.leaks.recurrence import find_recurring
from bond.product import workspace as ws

_CENTS = Decimal("0.01")
_ZERO = Decimal("0.00")
TOP_MERCHANTS = 5
TREND_MONTHS = 6
FORECAST_HORIZON = 3
Z_CAP = 99.0


# --- helpers -------------------------------------------------------------------


def _money(value) -> Decimal:
    return Decimal(str(value)).quantize(_CENTS, rounding=ROUND_HALF_UP)


def _fmt(value: Decimal) -> str:
    return f"${value:,.2f}"


def _valid_category(name: str | None) -> str:
    return name if name in CATEGORIES else "Otros"


def _categorized(txs: list[Transaction]) -> list[tuple[Transaction, str]]:
    results = cat.categorize_many(txs)
    return [(tx, _valid_category(r["category"])) for tx, r in zip(txs, results)]


def _month_key(day: date) -> str:
    return f"{day:%Y-%m}"


def _months_between(first: str, last: str) -> list[str]:
    y, m = int(first[:4]), int(first[5:7])
    ly, lm = int(last[:4]), int(last[5:7])
    out = []
    while (y, m) <= (ly, lm):
        out.append(f"{y:04d}-{m:02d}")
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    return out


def _next_month(key: str) -> str:
    y, m = int(key[:4]), int(key[5:7])
    return f"{y + 1:04d}-01" if m == 12 else f"{y:04d}-{m + 1:02d}"


def _human_month(key: str) -> str:
    names = ("enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto",
             "septiembre", "octubre", "noviembre", "diciembre")
    return f"{names[int(key[5:7]) - 1]} de {key[:4]}"


def _period_label(period: Period) -> str:
    if period.kind == "month":
        return _human_month(period.ref)
    if period.kind == "quarter":
        return f"el trimestre {period.ref[-1]} de {period.ref[:4]}"
    return f"el año {period.ref}"


class _Trace:
    """Collects `TraceStep` dicts; `input` only holds ids, counts and periods."""

    def __init__(self) -> None:
        self._t0 = time.perf_counter()
        self.steps: list[dict] = []

    def add(self, tool: str, input: dict, output_summary: str) -> None:
        self.steps.append({
            "step": len(self.steps) + 1,
            "tool": tool,
            "input": input,
            "output_summary": output_summary,
            "ms": int((time.perf_counter() - self._t0) * 1000),
        })


def _explain(short: str, detail: str, method: str, trace: _Trace) -> dict:
    return {"short": short, "detail": detail, "method": method, "trace": trace.steps}


def _ids(txs) -> list[str]:
    return [t.id for t in txs]


def _expenses(txs) -> Decimal:
    return sum((t.amount for t in txs if t.amount > 0), Decimal("0"))


def _income(txs) -> Decimal:
    return -sum((t.amount for t in txs if t.amount < 0), Decimal("0"))


def _period_text(period: Period) -> str:
    return f"{period.kind}:{period.ref}"


# --- summary -------------------------------------------------------------------


def summary(period: Period) -> dict:
    """Income, expenses, balance, categories (share + change vs previous period), top merchants."""
    trace = _Trace()
    txs = ws.transactions(period)
    previous = ws.previous_period(period)
    prev_txs = ws.transactions(previous)
    trace.add("workspace.transactions", {"period": _period_text(period)}, f"{len(txs)} movimientos")

    income, expenses = _money(_income(txs)), _money(_expenses(txs))
    balance = _money(income - expenses)
    savings_rate = round(float(balance / income), 4) if income > 0 else 0.0
    trace.add("money.totals", {"period": _period_text(period)},
              f"ingresos {_fmt(income)}, gastos {_fmt(expenses)}, balance {_fmt(balance)}")

    totals: dict[str, list] = defaultdict(lambda: [Decimal("0"), 0])
    for tx, category in _categorized([t for t in txs if t.amount > 0]):
        totals[category][0] += tx.amount
        totals[category][1] += 1
    prev_totals: dict[str, Decimal] = defaultdict(lambda: Decimal("0"))
    for tx, category in _categorized([t for t in prev_txs if t.amount > 0]):
        prev_totals[category] += tx.amount
    by_category = []
    for name, (amount, count) in sorted(totals.items(), key=lambda kv: (-kv[1][0], kv[0])):
        before = prev_totals.get(name, Decimal("0"))
        by_category.append({
            "category": name,
            "amount": _money(amount),
            "share": round(float(amount / expenses), 4) if expenses > 0 else 0.0,
            "tx_count": count,
            "delta_pct": round(float((amount - before) / before * 100), 1) if before > 0 else None,
        })
    trace.add("categorize.categorize_many", {"period": _period_text(period)},
              f"{len(by_category)} categorías con gasto")

    charges = [t for t in txs if t.amount > 0]
    by_id = {t.id: t for t in charges}
    groups = []
    for group in mnorm.cluster(charges):
        amount = sum((by_id[i].amount for i in group.tx_ids if i in by_id), Decimal("0"))
        groups.append((amount, group))
    groups.sort(key=lambda item: (-item[0], item[1].name))
    top = [
        {"merchant": g.name, "amount": _money(a), "tx_count": g.count, "variants": list(g.variants)}
        for a, g in groups[:TOP_MERCHANTS]
    ]
    trace.add("merchants_norm.cluster", {"period": _period_text(period)},
              f"{len(groups)} comercios, muestro {len(top)}")
    trace.add("money.tx_refs", {"tx_refs": _ids(txs)}, f"{len(txs)} movimientos usados")

    label = _period_label(period)
    if txs:
        short = f"En {label} entraron {_fmt(income)} y salieron {_fmt(expenses)}."
    else:
        short = f"No hay movimientos en {label}."
    detail = (
        f"Sumé los {len(charges)} cargos como gastos y los {len(txs) - len(charges)} abonos como ingresos "
        f"del {ws.period_bounds(period)[0].isoformat()} al {ws.period_bounds(period)[1].isoformat()}. "
        f"El balance es ingresos menos gastos: {_fmt(balance)}. "
        f"El cambio por categoría compara contra {previous.ref}."
    )
    method = ("Suma de movimientos del periodo; categorías del clasificador (con tus correcciones) "
              "y comercios agrupados por nombre normalizado.")
    return {
        "period": period,
        "income": income,
        "expenses": expenses,
        "balance": balance,
        "savings_rate": savings_rate,
        "by_category": by_category,
        "top_merchants": top,
        "explain": _explain(short, detail, method, trace),
        "tx_refs": _ids(txs),
    }


# --- trend ---------------------------------------------------------------------


def _clip(value: Decimal) -> Decimal:
    return value if value > 0 else _ZERO


def _holt_next(series: list[Decimal], horizon: int = 1):
    """Holt forecast or ``None`` when the series is too short."""
    if len(series) < 3:
        return None
    return fc.monthly(series, horizon=horizon)


def trend(period: Period) -> dict:
    """Last 6 months up to the end of ``period`` and the Holt forecast of the next month."""
    trace = _Trace()
    everything = ws.transactions()
    if not everything:
        raise ws.NoData("no transactions")
    last_month = min(_month_key(ws.period_bounds(period)[1]), _month_key(everything[-1].date))
    first_data = _month_key(everything[0].date)
    months = (_months_between(first_data, last_month) if first_data <= last_month else [last_month])[-TREND_MONTHS:]

    per_month: dict[str, list[Transaction]] = defaultdict(list)
    for tx in everything:
        key = _month_key(tx.date)
        if key in months:
            per_month[key].append(tx)
    points = []
    refs: list[str] = []
    for key in months:
        items = per_month.get(key, [])
        income, expenses = _money(_income(items)), _money(_expenses(items))
        points.append({"period": key, "income": income, "expenses": expenses, "balance": _money(income - expenses)})
        refs.extend(_ids(items))
    trace.add("workspace.transactions", {"from": months[0], "to": months[-1]}, f"{len(refs)} movimientos")

    series = [p["expenses"] for p in points]
    holt = _holt_next(series)
    forecast_point = None
    if holt is not None:
        nxt = holt.points[0]
        forecast_point = {
            "period": _next_month(months[-1]),
            "actual": None,
            "forecast": _clip(nxt.forecast),
            "low": _clip(nxt.low),
            "high": _clip(nxt.high),
        }
        trace.add("forecast.monthly", {"periods": len(series), "horizon": 1},
                  f"{_human_month(forecast_point['period'])}: {_fmt(forecast_point['forecast'])} "
                  f"({_fmt(forecast_point['low'])} a {_fmt(forecast_point['high'])})")
        forecast_text = (
            f"Para {_human_month(forecast_point['period'])} espero gastar cerca de "
            f"{_fmt(forecast_point['forecast'])}, con 80 % de probabilidad entre "
            f"{_fmt(forecast_point['low'])} y {_fmt(forecast_point['high'])}."
        )
        method = "Suma mensual de movimientos y pronóstico de gasto con Holt (tendencia) e intervalo de 80 %."
        detail = holt.explain
    else:
        forecast_text = "Todavía no hay meses suficientes (mínimo 3) para pronosticar."
        method = "Suma mensual de movimientos; sin pronóstico por pocos meses."
        detail = forecast_text
    trace.add("money.tx_refs", {"tx_refs": refs}, f"{len(refs)} movimientos usados")
    short = f"Gasto de {_human_month(months[0])} a {_human_month(months[-1])}. {forecast_text}"
    return {
        "period": period,
        "points": points,
        "forecast": forecast_point,
        "explain": _explain(short, detail, method, trace),
        "tx_refs": refs,
    }


# --- upcoming ------------------------------------------------------------------


def _today(txs: list[Transaction]) -> date:
    return txs[-1].date


def _start_note() -> str:
    return ("Los estados de cuenta no traen saldo, así que parto de $0.00: las cifras son el margen "
            "respecto a hoy, no el saldo real de tu cuenta.")


def upcoming(days: int = 30) -> dict:
    """Recurring charges and expected income in the next ``days`` days plus the projected balance."""
    trace = _Trace()
    txs = ws.transactions()
    if not txs:
        raise ws.NoData("no transactions")
    today = _today(txs)
    end = today + timedelta(days=days)
    leaks: list[Leak] = [leak for leak, _ in ws.leaks()]
    categories = {t.id: c for t, c in _categorized(txs)}

    series_ids: dict[str, list[str]] = {rec.merchant: _ids(rec.transactions) for rec in find_recurring(txs)}
    items: list[tuple] = []  # (date, merchant, amount, category, leak_id, confidence, refs)
    for charge in upc.charges(txs, days=days, today=today, leaks=leaks):
        refs = series_ids.get(charge.merchant, [])
        category = categories.get(refs[-1]) if refs else None
        items.append((charge.date, charge.merchant, _money(charge.amount), _valid_category(category or charge.category),
                      charge.leak_id, 0.85 if charge.cadence == "monthly" else 0.6, refs))
    n_charges = len(items)
    trace.add("upcoming.charges", {"days": days, "today": today.isoformat()}, f"{n_charges} cargos esperados")

    for src in inc.detect(txs):
        if src.next_date is None:
            continue
        when = src.next_date
        while when <= end:
            if when > today:
                items.append((when, src.label, -_money(src.typical_amount), "Ingresos", None,
                              0.8 if src.cadence in ("quincenal", "mensual") else 0.5, list(src.tx_ids)))
            when = inc.next_date(when, src.anchors)
    trace.add("income.detect", {"days": days}, f"{len(items) - n_charges} abonos esperados")
    items.sort(key=lambda it: (it[0], it[1]))

    balance = fc.balance(Decimal("0"), days=days, transactions=txs, today=today, leaks=leaks)
    trace.add("forecast.balance", {"days": days, "start_balance": "0.00"},
              f"día de menor margen {balance.lowest.date.isoformat()}: {_fmt(balance.lowest.balance)}")

    refs: list[str] = []
    for item in items:
        for ref in item[6]:
            if ref not in refs:
                refs.append(ref)
    trace.add("money.tx_refs", {"tx_refs": refs}, f"{len(refs)} movimientos usados")
    charges_total = sum((it[2] for it in items if it[2] > 0), Decimal("0"))
    short = f"En los próximos {days} días esperas {n_charges} cargos por {_fmt(_money(charges_total))}."
    detail = (f"Tomé los cobros recurrentes de tus estados, calculé su siguiente fecha desde {today.isoformat()} "
              f"y agregué tus ingresos recurrentes (con monto negativo). {_start_note()}")
    method = "Recurrencia mensual/anual de comercios y de abonos; fechas estimadas, no promesas."
    return {
        "items": [
            {"date": d, "merchant": m, "amount": a, "category": c, "leak_id": lk, "confidence": conf}
            for d, m, a, c, lk, conf, _ in items
        ],
        "projected_balance": [{"date": r.date, "balance": r.balance} for r in balance.days],
        "explain": _explain(short, detail, method, trace),
        "tx_refs": refs,
    }


# --- forecast ------------------------------------------------------------------


def _monthly_series(pairs: list[tuple[Transaction, str]], metric: str, category: str | None):
    """``{month: Decimal}`` filled with zeros between the first and last month, plus tx ids."""
    sums: dict[str, Decimal] = defaultdict(lambda: Decimal("0"))
    refs: list[str] = []
    for tx, name in pairs:
        if category is not None and name != category:
            continue
        if metric == "expenses" and tx.amount > 0:
            sums[_month_key(tx.date)] += tx.amount
        elif metric == "income" and tx.amount < 0:
            sums[_month_key(tx.date)] += -tx.amount
        else:
            continue
        refs.append(tx.id)
    if not sums:
        return {}, refs
    months = _months_between(min(sums), max(sums))
    return {m: _money(sums.get(m, Decimal("0"))) for m in months}, refs


def forecast(metric: str = "expenses", category: str | None = None) -> dict:
    """``expenses``/``income``: monthly actuals + 3-month Holt forecast (80 %).
    ``balance``: 30 daily projected points (``period`` is an ISO date) from a $0.00 start."""
    trace = _Trace()
    txs = ws.transactions()
    if not txs:
        raise ws.NoData("no transactions")
    today = _today(txs)

    if metric == "balance":
        leaks = [leak for leak, _ in ws.leaks()]
        result = fc.balance(Decimal("0"), days=30, transactions=txs, today=today, leaks=leaks)
        trace.add("forecast.balance", {"days": 30, "start_balance": "0.00", "today": today.isoformat()},
                  f"día de menor margen {result.lowest.date.isoformat()}")
        refs = _ids(txs)
        trace.add("money.tx_refs", {"tx_refs": refs}, f"{len(refs)} movimientos usados")
        short = (f"El día con menor margen será el {result.lowest.date.isoformat()}, "
                 f"con {_fmt(result.lowest.balance)} respecto a hoy.")
        detail = f"{result.explain} {_start_note()}"
        if category is not None:
            detail += " El saldo proyectado no se filtra por categoría."
        return {
            "metric": "balance",
            "category": category,
            "points": [
                {"period": r.date.isoformat(), "actual": None, "forecast": r.balance, "low": None, "high": None}
                for r in result.days
            ],
            "lowest": {"date": result.lowest.date, "balance": result.lowest.balance},
            "explain": _explain(short, detail, "Abonos y cargos recurrentes proyectados día por día; no incluye gasto variable.", trace),
            "tx_refs": refs,
        }

    pairs = _categorized(txs)
    series, refs = _monthly_series(pairs, metric, category)
    trace.add("workspace.transactions", {"metric": metric, "category": category}, f"{len(refs)} movimientos")
    points = [{"period": m, "actual": v, "forecast": None, "low": None, "high": None} for m, v in series.items()]
    holt = _holt_next(list(series.values()), FORECAST_HORIZON)
    name = "gasto" if metric == "expenses" else "ingreso"
    scope = f" en {category}" if category else ""
    if holt is not None:
        month = max(series)
        for step in holt.points:
            month = _next_month(month)
            points.append({"period": month, "actual": None, "forecast": _clip(step.forecast),
                           "low": _clip(step.low), "high": _clip(step.high)})
        trace.add("forecast.monthly", {"periods": len(series), "horizon": FORECAST_HORIZON},
                  f"{FORECAST_HORIZON} meses pronosticados")
        short = f"Pronóstico de {name}{scope} a {FORECAST_HORIZON} meses con intervalo de 80 %."
        detail = holt.explain
    else:
        short = f"Aún no hay meses suficientes (mínimo 3) para pronosticar el {name}{scope}."
        detail = short
    trace.add("money.tx_refs", {"tx_refs": refs}, f"{len(refs)} movimientos usados")
    return {
        "metric": metric,
        "category": category,
        "points": points,
        "lowest": None,
        "explain": _explain(short, detail, "Suma mensual de movimientos y Holt (tendencia) con intervalo de 80 %.", trace),
        "tx_refs": refs,
    }


# --- anomalies -----------------------------------------------------------------


def anomalies(period: Period) -> dict:
    """Charges in ``period`` that are far from their merchant's (or category's) usual amount."""
    trace = _Trace()
    txs = ws.transactions()
    start, end = ws.period_bounds(period)
    prepared = [
        tx.model_copy(update={"merchant": mnorm.canonical(tx.description), "category": name})
        for tx, name in _categorized(txs)
    ]
    trace.add("categorize+merchants_norm", {"period": _period_text(period)}, f"{len(prepared)} movimientos preparados")
    found: dict[str, anom.AnomalyResult] = {}
    for by in ("merchant", "category"):
        for result in anom.anomalies(prepared, by=by):  # merchant wins on ties
            if start <= result.date <= end:
                found.setdefault(result.tx_id, result)
    trace.add("anomalies.anomalies", {"period": _period_text(period)}, f"{len(found)} anomalías")

    items = []
    for result in sorted(found.values(), key=lambda r: (r.date, r.tx_id)):
        z = result.z if math.isfinite(result.z) else Z_CAP
        short = (f"Cargo de {_fmt(_money(result.amount))} cuando lo habitual es {_fmt(_money(result.expected))}.")
        step = _Trace()
        step.add("anomalies.robust_z", {"tx_refs": [result.tx_id]}, f"z={z:.1f}")
        items.append({
            "id": f"an-{result.tx_id}",
            "date": result.date,
            "merchant": result.merchant or "Sin comercio",
            "category": _valid_category(result.category),
            "amount": _money(result.amount),
            "expected": _money(result.expected),
            "z": round(max(min(z, Z_CAP), -Z_CAP), 2),
            "tx_id": result.tx_id,
            "explain": _explain(short, result.explain, "z robusto con mediana y MAD; se marca arriba de 3.5.", step),
        })
    refs = [i["tx_id"] for i in items]
    trace.add("money.tx_refs", {"tx_refs": refs}, f"{len(refs)} movimientos marcados")
    short = (f"Encontré {len(items)} cargos fuera de lo normal en {_period_label(period)}."
             if items else f"No encontré cargos fuera de lo normal en {_period_label(period)}.")
    detail = ("Comparé cada cargo contra la mediana de su comercio y de su categoría usando todo tu historial; "
              "pide al menos 4 observaciones.")
    return {"items": items, "explain": _explain(short, detail, "z robusto (mediana/MAD) por comercio y categoría.", trace),
            "tx_refs": refs}


# --- habits --------------------------------------------------------------------


def habits() -> dict:
    """Regime changes in monthly spending per category (binary segmentation)."""
    trace = _Trace()
    txs = ws.transactions()
    if not txs:
        trace.add("workspace.transactions", {}, "0 movimientos")
        return {"items": [], "explain": _explain(
            "Todavía no hay movimientos para detectar hábitos.", "Se necesitan varios meses de gasto.",
            "Segmentación binaria sobre el gasto mensual por categoría.", trace), "tx_refs": []}
    months = _months_between(_month_key(txs[0].date), _month_key(txs[-1].date))
    sums: dict[str, dict[str, float]] = {}
    refs_by_cat: dict[str, list[str]] = defaultdict(list)
    for tx, name in _categorized([t for t in txs if t.amount > 0]):
        row = sums.setdefault(name, {m: 0.0 for m in months})
        row[_month_key(tx.date)] += float(tx.amount)
        refs_by_cat[name].append(tx.id)
    trace.add("workspace.transactions", {"months": len(months)}, f"{len(sums)} categorías con gasto")
    items, refs = [], []
    for change in cps.changepoints(sums):
        name = _valid_category(change.category)
        step = _Trace()
        step.add("changepoints.changepoints", {"category": name, "tx_refs": refs_by_cat.get(change.category, [])},
                 f"cambio en {change.changed_at}")
        verb = "subió" if change.direction == "up" else "bajó"
        items.append({
            "category": name,
            "changed_at": change.changed_at,
            "before_monthly": _money(change.before),
            "after_monthly": _money(change.after),
            "direction": change.direction,
            "explain": _explain(
                f"Tu gasto mensual en {name} {verb} de {_fmt(_money(change.before))} a {_fmt(_money(change.after))}.",
                change.explain, "Segmentación binaria con costo de varianza y penalización BIC.", step),
        })
        refs.extend(r for r in refs_by_cat.get(change.category, []) if r not in refs)
    trace.add("changepoints.changepoints", {"months": len(months)}, f"{len(items)} cambios de régimen")
    short = f"Detecté {len(items)} cambios de hábito." if items else "No detecté cambios de hábito."
    return {"items": items, "explain": _explain(
        short, "Busqué meses donde el nivel de gasto de una categoría cambió de forma sostenida (mínimo 3 meses por tramo).",
        "Segmentación binaria sobre el gasto mensual por categoría.", trace), "tx_refs": refs}


# --- sources -------------------------------------------------------------------


def _origin(run_id: str) -> str:
    """Runs do not store their origin; ids prefixed ``demo``/``watch`` are honoured, the rest are uploads."""
    if run_id.startswith("demo"):
        return "demo"
    if run_id.startswith("watch"):
        return "watch_dir"
    return "upload"


def sources() -> dict:
    """Runs (statement files) with period, movement count, load date and watch-folder state."""
    trace = _Trace()
    with storage._transaction() as session:
        runs = list(session.scalars(select(storage.Run)))
        session.expunge_all()
    runs.sort(key=lambda r: (r.created_at, r.id), reverse=True)
    items = []
    for run in runs:
        txs = storage.load_transactions(run.id)
        names = sorted({t.source for t in txs})
        start = run.period_start or (min(t.date for t in txs) if txs else run.created_at.date())
        end = run.period_end or (max(t.date for t in txs) if txs else run.created_at.date())
        status = run.status if run.status in ("queued", "running", "done", "failed") else "failed"
        items.append({
            "run_id": run.id,
            "filename": ", ".join(names) if names else run.id,
            "bank": None,  # runs do not record the bank
            "period_start": start,
            "period_end": end,
            "transactions": len(txs),
            "loaded_at": run.created_at,
            "origin": _origin(run.id),
            "status": status,
        })
    trace.add("storage.runs", {}, f"{len(items)} corridas")
    watch = get_settings().bond_watch_dir
    watching = Path(watch).is_dir()
    trace.add("watch_dir.status", {"watch_dir": watch}, "vigilando" if watching else "carpeta no encontrada")
    short = (f"Tienes {len(items)} estados de cuenta cargados." if items else "Todavía no hay estados de cuenta cargados.")
    detail = (f"Cada fila es una corrida de análisis. La carpeta vigilada es {watch} y "
              f"{'existe' if watching else 'todavía no existe'}. El banco no se guarda en la corrida, por eso aparece vacío.")
    return {
        "items": items,
        "watch_dir": watch,
        "watching": watching,
        "explain": _explain(short, detail, "Lectura de las corridas guardadas y de la carpeta vigilada.", trace),
        "tx_refs": [],
    }


__all__ = ["anomalies", "forecast", "habits", "sources", "summary", "trend", "upcoming"]
