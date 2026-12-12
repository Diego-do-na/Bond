"""Pinned widgets: Consultor answers turned into live cards (docs/contratos-v2.md §3.6).

``create(body)`` stores a ``WidgetQuery``; ``data(id)`` re-runs it with
``consultant_query`` over the *current* workspace. A widget is *relative* when its
period was the current one at pin time ("este mes"): ``data`` then recomputes it
for the period in force now (a newer month uploaded -> the card moves to it).
Explicit periods ("Q3") stay fixed. The flag lives next to the query in
``widget.query`` (``{"intent", "slots", "relative"}``).
"""
from __future__ import annotations

import uuid
from datetime import datetime, timezone

from sqlalchemy import select

from bond.agents import consultant as cs
from bond.agents import consultant_query as cq
from bond.api.v2.schemas import Explain, TraceStep, Widget, WidgetCreate, WidgetData, WidgetQuery
from bond.core import storage
from bond.product.tables import WidgetRow

_ORDER = (WidgetRow.position, WidgetRow.created_at, WidgetRow.id)


class WidgetNotFound(KeyError):
    """No widget with that id."""


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _aware(value: datetime) -> datetime:
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


def _query(stored: dict) -> WidgetQuery:
    return WidgetQuery.model_validate({"intent": stored["intent"], "slots": stored["slots"]})


def _to_widget(row: WidgetRow) -> Widget:
    return Widget(id=row.id, title=row.title, query=_query(row.query), created_at=_aware(row.created_at))


def list_widgets() -> list[Widget]:
    with storage._transaction() as session:
        return [_to_widget(r) for r in session.scalars(select(WidgetRow).order_by(*_ORDER)).all()]


def create(body: WidgetCreate) -> Widget:
    query = body.query
    engine = cq.QueryEngine()
    # pinned on the current period -> keep following the current period
    relative = engine.has_data and query.slots.period == engine.default_period(query.slots.period.kind)
    with storage._transaction() as session:
        last = session.scalars(select(WidgetRow.position).order_by(WidgetRow.position.desc()).limit(1)).first()
        row = WidgetRow(
            id=f"wg-{uuid.uuid4().hex[:8]}",
            title=body.title.strip(),
            query={**query.model_dump(mode="json"), "relative": bool(relative)},
            position=0 if last is None else last + 1,
            created_at=_now(),
        )
        session.add(row)
        session.flush()
        return _to_widget(row)


def delete(widget_id: str) -> None:
    with storage._transaction() as session:
        row = session.get(WidgetRow, widget_id)
        if row is None:
            raise WidgetNotFound(widget_id)
        session.delete(row)


def reorder(ids: list[str]) -> list[Widget]:
    """Put ``ids`` first, in that order; the rest keep their relative order after them."""
    with storage._transaction() as session:
        rows = list(session.scalars(select(WidgetRow).order_by(*_ORDER)).all())
        by_id = {r.id: r for r in rows}
        for i in ids:
            if i not in by_id:
                raise WidgetNotFound(i)
        first = list(dict.fromkeys(ids))
        ordered = [by_id[i] for i in first] + [r for r in rows if r.id not in first]
        for pos, row in enumerate(ordered):
            row.position = pos
        return [_to_widget(r) for r in ordered]


def data(widget_id: str) -> WidgetData:
    """Recompute the widget over the current workspace (relative period -> current period)."""
    with storage._transaction() as session:
        row = session.get(WidgetRow, widget_id)
        if row is None:
            raise WidgetNotFound(widget_id)
        stored = dict(row.query)
    query = _query(stored)
    relative = bool(stored.get("relative"))
    engine = cq.QueryEngine()
    now = _now()
    if not engine.has_data:
        text = "Todavía no hay movimientos para calcular esta tarjeta."
        return WidgetData(widget_id=widget_id, computed_at=now, blocks=[cs.TextBlock(text=text)],
                          explain=Explain(short=text, detail=text, method="Sin movimientos en el workspace."))
    slots = query.slots
    period = engine.default_period(slots.period.kind) if relative else slots.period
    plan = cs.Plan(intent=query.intent, metric="tx_count" if slots.metric == "tx_count" else "spend",
                   category=slots.category, merchant=slots.merchant, period=period)
    out = cs.render(plan, engine)
    blocks = [b for b in out.blocks if not isinstance(b, cs.SuggestionBlock)]
    trace = [
        TraceStep(step=i + 1, **{**c, "tool": f"consultor.{c['tool']}",
                                 "input": {k: v for k, v in c["input"].items() if v is not None}})
        for i, c in enumerate(engine.calls)
    ]
    method = "Repetí la consulta fijada con las herramientas locales sobre tus movimientos actuales" + (
        " y la moví al periodo vigente." if relative else ".")
    return WidgetData(widget_id=widget_id, computed_at=now, blocks=blocks,
                      explain=Explain(short=out.short, detail=out.detail, method=method, trace=trace))
