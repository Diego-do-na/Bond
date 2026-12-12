"""Deterministic query engine of the Consultor: typed tools over the workspace and insights.

``QueryEngine`` loads the workspace once (transactions of every ``done`` run,
deduplicated) and answers with plain JSON-safe dicts. The same tools serve the
dry parser (``bond.agents.consultant``) and Claude in live mode, so every tool
output is **aggregated or redacted**:

* amounts, counts, months, periods, categories and transaction ids;
* merchant names only through ``safe_label`` (catalog names pass; anything else
  goes through ``regex_redact`` and is replaced when it may hold a person's
  name);
* ``transactions`` returns descriptions that went through
  ``bond.privacy.pipeline`` plus the same name guard. Never raw statement lines.

Conventions (same as ``bond.product.money``): ``Decimal`` with 2 decimals,
positive = charge. *spend* = sum of charges (``amount > 0``), *income* = minus
the sum of credits, *balance* = income - spend, *tx_count* = number of charges.
Categories come from ``bond.insights.categorize`` (user corrections first).

Tools (``TOOL_NAMES``):

``spend(metric, category?, merchant?, period?)``,
``compare(period_a, period_b, by, category?, merchant?)``,
``top_merchants(period?, n, category?)``, ``income(period?)``,
``leaks_summary(status?)``, ``upcoming(days)``, ``forecast(metric, category?)``,
``anomalies(period?)``, ``transactions(filters, limit<=20)``.

``period`` is a ``Period``, a ``{"kind", "ref"}`` dict or ``"kind:ref"``; when
missing, the month that holds the latest transaction.
"""
from __future__ import annotations

import time
import unicodedata
from collections import defaultdict
from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from bond.api.v2.schemas import CATEGORIES, Period
from bond.core.config import get_settings
from bond.core.models import Transaction
from bond.ingest.merchants import MERCHANTS
from bond.insights import categorize as cat
from bond.insights import merchants_norm as mnorm
from bond.privacy import llm_redact, outbound, regex_redact, verify
from bond.privacy.pipeline import redact_transactions
from bond.product import money
from bond.product import workspace as ws

__all__ = [
    "CATALOG_NAMES",
    "MAX_TRANSACTIONS",
    "OPEN_STATUSES",
    "QueryEngine",
    "REDACTED_LABEL",
    "TOOL_NAMES",
    "TOOL_SPECS",
    "as_period",
    "period_key",
    "redacted_descriptions",
    "safe_label",
    "safe_summary",
]

_CENTS = Decimal("0.01")
_ZERO = Decimal("0.00")
MAX_TRANSACTIONS = 20
REDACTED_LABEL = "[TACHADO]"
OPEN_STATUSES = ("detected", "proposed", "sent")
CATALOG_NAMES = frozenset(name for _pattern, name, _category in MERCHANTS)
TOOL_NAMES = (
    "spend", "compare", "top_merchants", "income", "leaks_summary",
    "upcoming", "forecast", "anomalies", "transactions",
)
METRICS = ("spend", "income", "balance", "tx_count")


# --- helpers -------------------------------------------------------------------


def _money(value) -> Decimal:
    return Decimal(str(value)).quantize(_CENTS, rounding=ROUND_HALF_UP)


def _s(value: Decimal) -> str:
    """Money as the 2-decimal string the API uses."""
    return f"{_money(value):.2f}"


def _fold(text: str) -> str:
    decomposed = unicodedata.normalize("NFD", text)
    return "".join(c for c in decomposed if not unicodedata.combining(c)).lower()


def safe_label(text: str | None) -> str:
    """A merchant or source name that is safe to show and to send to Claude.

    Catalog names pass as they are. Anything else goes through ``regex_redact``
    and ``verify``; if it may still hold a person's name (``llm_redact.needs_llm``)
    it becomes ``[TACHADO]``.
    """
    if not text:
        return "Sin comercio"
    if text in CATALOG_NAMES:
        return text
    redacted, _counts = regex_redact.redact(text)
    redacted = verify.enforce(redacted)
    if llm_redact.needs_llm(redacted) or llm_redact.needs_llm(redacted.upper()):
        return REDACTED_LABEL
    return redacted


def safe_summary(leak: Any) -> str:
    """``leak.summary`` with its merchant passed through ``safe_label`` and the regex barrier."""
    text = leak.summary.replace(leak.merchant, safe_label(leak.merchant)) if leak.merchant else leak.summary
    return verify.enforce(regex_redact.redact(text)[0])


def as_period(value: Any) -> Period | None:
    """``Period`` from a ``Period``, a dict or ``"kind:ref"``; ``None`` stays ``None``."""
    if value is None or value == "":
        return None
    if isinstance(value, Period):
        return value
    if isinstance(value, dict):
        return Period(kind=value.get("kind"), ref=str(value.get("ref")))
    if isinstance(value, str) and ":" in value:
        kind, ref = value.split(":", 1)
        return Period(kind=kind.strip(), ref=ref.strip())  # type: ignore[arg-type]
    raise ValueError("period must be {kind, ref} or 'kind:ref'")


def period_key(period: Period) -> str:
    return f"{period.kind}:{period.ref}"


def _period_dict(period: Period) -> dict:
    return {"kind": period.kind, "ref": period.ref}


def _month_key(day: date) -> str:
    return f"{day:%Y-%m}"


def _months_of(period: Period) -> list[str]:
    start, end = ws.period_bounds(period)
    out, y, m = [], start.year, start.month
    while (y, m) <= (end.year, end.month):
        out.append(f"{y:04d}-{m:02d}")
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    return out


def _valid_category(name: str | None) -> str | None:
    if name is None:
        return None
    if name in CATEGORIES:
        return name
    folded = _fold(name)
    for candidate in CATEGORIES:
        if _fold(candidate) == folded:
            return candidate
    raise ValueError("unknown category")


# --- engine ----------------------------------------------------------------------


class QueryEngine:
    """Snapshot of the workspace plus the typed tools (see the module docstring)."""

    def __init__(self, txs: list[Transaction] | None = None) -> None:
        self.txs = ws.transactions() if txs is None else txs
        results = cat.categorize_many(self.txs) if self.txs else []
        self.category: dict[str, str] = {
            tx.id: (r["category"] if r["category"] in CATEGORIES else "Otros") for tx, r in zip(self.txs, results)
        }
        self.merchant: dict[str, str] = {tx.id: mnorm.canonical(tx.description) for tx in self.txs}
        self.by_id = {tx.id: tx for tx in self.txs}
        self.today: date | None = self.txs[-1].date if self.txs else None
        self._leaks: list[tuple[Any, str]] | None = None
        self.calls: list[dict] = []  # trace of the tool calls: {tool, input, output_summary, ms}
        self.on_call = None  # optional callback(entry) after each tool call (SSE steps)

    # --- basics ----------------------------------------------------------

    @property
    def has_data(self) -> bool:
        return bool(self.txs)

    def default_period(self, kind: str = "month") -> Period:
        if self.today is None:
            raise ws.NoData("no transactions")
        return ws.parse_period(kind, latest=self.today)

    def _period(self, value: Any) -> Period:
        return as_period(value) or self.default_period()

    def merchant_matches(self, tx_id: str, merchant: str) -> bool:
        return _fold(self.merchant.get(tx_id, "")) == _fold(merchant)

    def select(
        self,
        period: Period | None = None,
        category: str | None = None,
        merchant: str | None = None,
        sign: str | None = None,
    ) -> list[Transaction]:
        """Transactions filtered by period, category, merchant and sign (``charge`` / ``credit``)."""
        items = self.txs
        if period is not None:
            start, end = ws.period_bounds(period)
            items = [t for t in items if start <= t.date <= end]
        if sign == "charge":
            items = [t for t in items if t.amount > 0]
        elif sign == "credit":
            items = [t for t in items if t.amount < 0]
        if category is not None:
            items = [t for t in items if self.category.get(t.id) == category]
        if merchant is not None:
            items = [t for t in items if self.merchant_matches(t.id, merchant)]
        return items

    def leaks(self) -> list[tuple[Any, str]]:
        if self._leaks is None:
            self._leaks = ws.leaks()
        return self._leaks

    def _record(self, tool: str, input: dict, summary: str, t0: float) -> None:
        entry = {
            "tool": tool,
            "input": input,
            "output_summary": summary,
            "ms": int((time.perf_counter() - t0) * 1000),
        }
        self.calls.append(entry)
        if self.on_call is not None:
            self.on_call(entry)

    # --- tools -----------------------------------------------------------

    def spend(self, metric: str = "spend", category: str | None = None, merchant: str | None = None,
              period: Any = None) -> dict:
        """Total of ``metric`` in ``period``, optionally for one category or merchant.

        Also returns the same figure for the previous period and a month by month
        breakdown of the 6 months up to the end of ``period``.
        """
        t0 = time.perf_counter()
        if metric not in METRICS:
            raise ValueError("unknown metric")
        category = _valid_category(category)
        per = self._period(period)
        total, refs = self._metric(metric, per, category, merchant)
        prev = ws.previous_period(per)
        prev_total, _ = self._metric(metric, prev, category, merchant)
        months = self._last_months(per)
        by_month = []
        for key in months:
            month = Period(kind="month", ref=key)
            value, _ = self._metric(metric, month, category, merchant)
            by_month.append({"month": key, "amount": _s(value) if metric != "tx_count" else int(value)})
        value_out: Any = int(total) if metric == "tx_count" else _s(total)
        prev_out: Any = int(prev_total) if metric == "tx_count" else _s(prev_total)
        out = {
            "metric": metric,
            "period": _period_dict(per),
            "category": category,
            "merchant": merchant,
            "total": value_out,
            "count": len(refs),
            "previous": {"period": _period_dict(prev), "total": prev_out},
            "by_month": by_month,
            "tx_refs": refs,
        }
        self._record("spend", {"metric": metric, "category": category, "merchant": merchant,
                               "period": period_key(per)}, f"{len(refs)} movimientos", t0)
        return out

    def _metric(self, metric: str, period: Period, category: str | None, merchant: str | None):
        if metric == "income":
            items = self.select(period, None if category == "Ingresos" else category, merchant, "credit")
            return -sum((t.amount for t in items), Decimal("0")), [t.id for t in items]
        if metric == "balance":
            items = self.select(period, None, merchant)
            spend = sum((t.amount for t in items if t.amount > 0), Decimal("0"))
            income = -sum((t.amount for t in items if t.amount < 0), Decimal("0"))
            return income - spend, [t.id for t in items]
        items = self.select(period, category, merchant, "charge")
        if metric == "tx_count":
            return Decimal(len(items)), [t.id for t in items]
        return sum((t.amount for t in items), Decimal("0")), [t.id for t in items]

    def _last_months(self, period: Period, n: int = 6) -> list[str]:
        months = _months_of(period)
        if len(months) > 1:
            return months
        end = months[-1]
        first = _month_key(self.txs[0].date) if self.txs else end
        out = [end]
        y, m = int(end[:4]), int(end[5:7])
        while len(out) < n:
            y, m = (y - 1, 12) if m == 1 else (y, m - 1)
            key = f"{y:04d}-{m:02d}"
            if key < first:
                break
            out.insert(0, key)
        return out

    def compare(self, period_a: Any, period_b: Any, by: str = "total", category: str | None = None,
                merchant: str | None = None) -> dict:
        """Spend of ``period_a`` against ``period_b``; ``by`` = ``total``, ``category`` or ``merchant``."""
        t0 = time.perf_counter()
        if by not in ("total", "category", "merchant"):
            raise ValueError("by must be total, category or merchant")
        category = _valid_category(category)
        pa, pb = self._period(period_a), as_period(period_b)
        if pb is None:
            pb = ws.previous_period(pa)
        a_items = self.select(pa, category, merchant, "charge")
        b_items = self.select(pb, category, merchant, "charge")
        a_total = sum((t.amount for t in a_items), Decimal("0"))
        b_total = sum((t.amount for t in b_items), Decimal("0"))
        delta = a_total - b_total
        rows = []
        if by != "total":
            key = (lambda t: self.category[t.id]) if by == "category" else (lambda t: safe_label(self.merchant[t.id]))
            sums: dict[str, list[Decimal]] = defaultdict(lambda: [Decimal("0"), Decimal("0")])
            for t in a_items:
                sums[key(t)][0] += t.amount
            for t in b_items:
                sums[key(t)][1] += t.amount
            for name, (a, b) in sorted(sums.items(), key=lambda kv: (-(kv[1][0] + kv[1][1]), kv[0])):
                rows.append({"key": name, "a": _s(a), "b": _s(b), "delta": _s(a - b)})
        out = {
            "period_a": _period_dict(pa),
            "period_b": _period_dict(pb),
            "category": category,
            "merchant": merchant,
            "by": by,
            "a": _s(a_total),
            "b": _s(b_total),
            "delta": _s(delta),
            "delta_pct": round(float(delta / b_total * 100), 1) if b_total > 0 else None,
            "rows": rows,
            "tx_refs": [t.id for t in a_items] + [t.id for t in b_items],
        }
        self._record("compare", {"period_a": period_key(pa), "period_b": period_key(pb), "by": by,
                                 "category": category, "merchant": merchant},
                     f"{len(a_items)} contra {len(b_items)} movimientos", t0)
        return out

    def top_merchants(self, period: Any = None, n: int = 5, category: str | None = None) -> dict:
        """Merchants with the most spend in ``period`` (variants grouped), optionally in one category."""
        t0 = time.perf_counter()
        n = max(1, min(int(n), 20))
        category = _valid_category(category)
        per = self._period(period)
        charges = self.select(per, category, None, "charge")
        by_id = {t.id: t for t in charges}
        rows = []
        for group in mnorm.cluster(charges):
            ids = [i for i in group.tx_ids if i in by_id]
            amount = sum((by_id[i].amount for i in ids), Decimal("0"))
            rows.append({"merchant": safe_label(group.name), "amount": amount, "count": len(ids), "tx_refs": ids})
        rows.sort(key=lambda r: (-r["amount"], r["merchant"]))
        total = sum((t.amount for t in charges), Decimal("0"))
        top = [{**r, "amount": _s(r["amount"])} for r in rows[:n]]
        out = {
            "period": _period_dict(per),
            "category": category,
            "total": _s(total),
            "merchants_count": len(rows),
            "items": top,
            "tx_refs": [i for r in top for i in r["tx_refs"]],
        }
        self._record("top_merchants", {"period": period_key(per), "n": n, "category": category},
                     f"{len(rows)} comercios, muestro {len(top)}", t0)
        return out

    def income(self, period: Any = None) -> dict:
        """Income of ``period`` grouped by source (catalog name or ``[TACHADO]``)."""
        t0 = time.perf_counter()
        per = self._period(period)
        credits = self.select(per, sign="credit")
        sums: dict[str, list] = defaultdict(lambda: [Decimal("0"), 0, []])
        for t in credits:
            row = sums[safe_label(self.merchant[t.id])]
            row[0] += -t.amount
            row[1] += 1
            row[2].append(t.id)
        sources = [
            {"source": name, "amount": _s(a), "count": c, "tx_refs": ids}
            for name, (a, c, ids) in sorted(sums.items(), key=lambda kv: (-kv[1][0], kv[0]))
        ]
        total = -sum((t.amount for t in credits), Decimal("0"))
        out = {
            "period": _period_dict(per),
            "total": _s(total),
            "count": len(credits),
            "sources": sources,
            "tx_refs": [t.id for t in credits],
        }
        self._record("income", {"period": period_key(per)}, f"{len(credits)} abonos", t0)
        return out

    def leaks_summary(self, status: str | None = None) -> dict:
        """Leaks of the workspace with their status; ``status`` = a LeakStatus or ``open``."""
        t0 = time.perf_counter()
        items = []
        for leak, st in self.leaks():
            if status == "open" and st not in OPEN_STATUSES:
                continue
            if status not in (None, "", "open") and st != status:
                continue
            items.append({
                "leak_id": leak.id,
                "kind": leak.kind.value,
                "merchant": safe_label(leak.merchant),
                "monthly_amount": _s(leak.monthly_amount),
                "annual_amount": _s(leak.annual_amount),
                "status": st,
                "summary": safe_summary(leak),
                "tx_refs": list(leak.evidence),
            })
        items.sort(key=lambda i: (-Decimal(i["annual_amount"]), i["leak_id"]))
        open_items = [i for i in items if i["status"] in OPEN_STATUSES]
        out = {
            "status": status,
            "count": len(items),
            "open_count": len(open_items),
            "annual_total": _s(sum((Decimal(i["annual_amount"]) for i in items), Decimal("0"))),
            "open_annual_total": _s(sum((Decimal(i["annual_amount"]) for i in open_items), Decimal("0"))),
            "items": items,
            "tx_refs": [r for i in items for r in i["tx_refs"]],
        }
        self._record("leaks_summary", {"status": status}, f"{len(items)} fugas", t0)
        return out

    def upcoming(self, days: int = 30) -> dict:
        """Recurring charges (and expected income, negative) in the next ``days`` days."""
        t0 = time.perf_counter()
        days = max(1, min(int(days), 120))
        data = money.upcoming(days)
        items = [
            {
                "date": item["date"].isoformat(),
                "merchant": safe_label(item["merchant"]),
                "amount": _s(item["amount"]),
                "category": item["category"],
                "leak_id": item["leak_id"],
            }
            for item in data["items"]
        ]
        charges = [i for i in items if Decimal(i["amount"]) > 0]
        lowest = min(data["projected_balance"], key=lambda p: p["balance"]) if data["projected_balance"] else None
        out = {
            "days": days,
            "from": self.today.isoformat() if self.today else None,
            "charges_count": len(charges),
            "charges_total": _s(sum((Decimal(i["amount"]) for i in charges), Decimal("0"))),
            "items": items,
            "lowest_margin": {"date": lowest["date"].isoformat(), "balance": _s(lowest["balance"])} if lowest else None,
            "tx_refs": list(data["tx_refs"]),
        }
        self._record("upcoming", {"days": days}, f"{len(charges)} cargos esperados", t0)
        return out

    def forecast(self, metric: str = "expenses", category: str | None = None) -> dict:
        """Monthly actuals and a 3-month Holt forecast (80 % interval) of ``expenses`` or ``income``."""
        t0 = time.perf_counter()
        if metric not in ("expenses", "income"):
            raise ValueError("metric must be expenses or income")
        category = _valid_category(category)
        data = money.forecast(metric, category)
        points = [
            {k: (_s(v) if isinstance(v, Decimal) else v) for k, v in p.items()}
            for p in data["points"]
        ]
        nxt = next((p for p in points if p["forecast"] is not None), None)
        out = {
            "metric": metric,
            "category": category,
            "points": points,
            "next": nxt,
            "method": data["explain"]["method"],
            "tx_refs": list(data["tx_refs"]),
        }
        self._record("forecast", {"metric": metric, "category": category},
                     "sin meses suficientes" if nxt is None else f"próximo mes {nxt['forecast']}", t0)
        return out

    def anomalies(self, period: Any = None) -> dict:
        """Charges of ``period`` far from the usual amount of their merchant or category (robust z)."""
        t0 = time.perf_counter()
        per = self._period(period)
        data = money.anomalies(per)
        items = [
            {
                "date": a["date"].isoformat(),
                "merchant": safe_label(a["merchant"]),
                "category": a["category"],
                "amount": _s(a["amount"]),
                "expected": _s(a["expected"]),
                "z": a["z"],
                "tx_id": a["tx_id"],
            }
            for a in data["items"]
        ]
        out = {"period": _period_dict(per), "items": items, "tx_refs": [i["tx_id"] for i in items]}
        self._record("anomalies", {"period": period_key(per)}, f"{len(items)} anomalías", t0)
        return out

    def transactions(self, filters: dict | None = None, limit: int = 10) -> dict:
        """Up to ``limit`` (max 20) movements, newest first, with **redacted** descriptions only.

        ``filters``: ``period``, ``category``, ``merchant``, ``sign`` (``charge``/``credit``)
        and ``ids`` (transaction ids).
        """
        t0 = time.perf_counter()
        filters = dict(filters or {})
        limit = max(1, min(int(limit), MAX_TRANSACTIONS))
        per = as_period(filters.get("period"))
        category = _valid_category(filters.get("category"))
        merchant = filters.get("merchant") or None
        sign = filters.get("sign") if filters.get("sign") in ("charge", "credit") else None
        items = self.select(per, category, merchant, sign)
        ids = filters.get("ids")
        if ids:
            wanted = set(ids)
            items = [t for t in items if t.id in wanted]
        total_count = len(items)
        chosen = sorted(items, key=lambda t: (t.date, t.id), reverse=True)[:limit]
        rows = []
        for tx, desc in zip(chosen, redacted_descriptions(chosen)):
            rows.append({
                "id": tx.id,
                "date": tx.date.isoformat(),
                "amount": _s(tx.amount),
                "category": self.category.get(tx.id, "Otros"),
                "merchant": safe_label(self.merchant.get(tx.id)),
                "description": desc,
            })
        out = {
            "filters": {
                "period": period_key(per) if per else None, "category": category, "merchant": merchant,
                "sign": sign, "ids": len(ids) if ids else 0,
            },
            "total_count": total_count,
            "items": rows,
            "tx_refs": [r["id"] for r in rows],
        }
        self._record("transactions", out["filters"], f"{len(rows)} de {total_count} movimientos", t0)
        return out

    # --- tool registry for run_tool_loop -------------------------------------

    def tool_functions(self) -> dict:
        """``{name: callable(**input)}`` for ``llm.run_tool_loop``."""
        return {name: getattr(self, name) for name in TOOL_NAMES}


def redacted_descriptions(txs: list[Transaction]) -> list[str]:
    """Descriptions that went through ``bond.privacy.pipeline`` plus the name guard.

    The local model (Ollama) is only asked when the app runs live and airplane
    mode is off; whatever may still be a person's name becomes ``[DESCRIPCION_TACHADA]``.
    """
    if not txs:
        return []
    use_llm = get_settings().llm_mode != "dry" and not outbound.is_airplane()
    result = redact_transactions(txs, use_llm=use_llm)
    by_id = {t.id: t.description for t in result.transactions}
    out = []
    for tx in txs:
        desc = by_id.get(tx.id, "[DESCRIPCION_TACHADA]")  # header_strip may drop a line
        if llm_redact.needs_llm(desc):
            desc = "[DESCRIPCION_TACHADA]"
        out.append(desc)
    return out


# --- JSON schemas of the tools (live mode) -------------------------------------------

_PERIOD_SCHEMA = {
    "type": "object",
    "description": "Periodo: kind=month (ref YYYY-MM), quarter (ref YYYY-Qn) o year (ref YYYY).",
    "properties": {
        "kind": {"type": "string", "enum": ["month", "quarter", "year"]},
        "ref": {"type": "string"},
    },
    "required": ["kind", "ref"],
}
_CATEGORY_SCHEMA = {"type": "string", "enum": list(CATEGORIES)}

TOOL_SPECS: list[dict] = [
    {
        "name": "spend",
        "description": "Total de gasto, ingreso, balance o número de cargos en un periodo; opcional por categoría o comercio. Incluye el periodo anterior y el desglose mensual.",
        "input_schema": {
            "type": "object",
            "properties": {
                "metric": {"type": "string", "enum": list(METRICS)},
                "category": _CATEGORY_SCHEMA,
                "merchant": {"type": "string", "description": "Nombre del comercio (catálogo), p. ej. Uber."},
                "period": _PERIOD_SCHEMA,
            },
            "required": ["metric"],
        },
    },
    {
        "name": "compare",
        "description": "Compara el gasto de period_a contra period_b, en total o desglosado por categoría o comercio.",
        "input_schema": {
            "type": "object",
            "properties": {
                "period_a": _PERIOD_SCHEMA,
                "period_b": _PERIOD_SCHEMA,
                "by": {"type": "string", "enum": ["total", "category", "merchant"]},
                "category": _CATEGORY_SCHEMA,
                "merchant": {"type": "string"},
            },
            "required": ["period_a", "period_b"],
        },
    },
    {
        "name": "top_merchants",
        "description": "Comercios con más gasto en el periodo (variantes agrupadas).",
        "input_schema": {
            "type": "object",
            "properties": {
                "period": _PERIOD_SCHEMA,
                "n": {"type": "integer", "minimum": 1, "maximum": 20},
                "category": _CATEGORY_SCHEMA,
            },
        },
    },
    {
        "name": "income",
        "description": "Ingresos del periodo agrupados por fuente.",
        "input_schema": {"type": "object", "properties": {"period": _PERIOD_SCHEMA}},
    },
    {
        "name": "leaks_summary",
        "description": "Fugas de dinero detectadas y su estado. status: open, detected, proposed, sent, resolved, resolved_verified o ignored.",
        "input_schema": {"type": "object", "properties": {"status": {"type": "string"}}},
    },
    {
        "name": "upcoming",
        "description": "Cargos recurrentes esperados (e ingresos, con monto negativo) en los próximos días.",
        "input_schema": {
            "type": "object",
            "properties": {"days": {"type": "integer", "minimum": 1, "maximum": 120}},
        },
    },
    {
        "name": "forecast",
        "description": "Pronóstico mensual (Holt, intervalo de 80 %) de gasto o ingreso, opcional por categoría.",
        "input_schema": {
            "type": "object",
            "properties": {
                "metric": {"type": "string", "enum": ["expenses", "income"]},
                "category": _CATEGORY_SCHEMA,
            },
        },
    },
    {
        "name": "anomalies",
        "description": "Cargos del periodo fuera de lo normal para su comercio o categoría.",
        "input_schema": {"type": "object", "properties": {"period": _PERIOD_SCHEMA}},
    },
    {
        "name": "transactions",
        "description": "Hasta 20 movimientos con descripción ya tachada. filters: period, category, merchant, sign (charge|credit), ids.",
        "input_schema": {
            "type": "object",
            "properties": {
                "filters": {
                    "type": "object",
                    "properties": {
                        "period": _PERIOD_SCHEMA,
                        "category": _CATEGORY_SCHEMA,
                        "merchant": {"type": "string"},
                        "sign": {"type": "string", "enum": ["charge", "credit"]},
                        "ids": {"type": "array", "items": {"type": "string"}},
                    },
                },
                "limit": {"type": "integer", "minimum": 1, "maximum": MAX_TRANSACTIONS},
            },
        },
    },
]
