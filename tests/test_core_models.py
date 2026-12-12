"""Contrato congelado de SPEC sección 4. La tarea `models` debe hacerlo pasar sin editarlo."""
from datetime import date, datetime
from decimal import Decimal

import pytest
from pydantic import ValidationError


def test_transaction_fields_and_id():
    from bond.core.models import Transaction
    tid = Transaction.make_id(date(2026, 6, 5), Decimal("219.00"), "NETFLIX.COM", "jun.csv")
    assert isinstance(tid, str) and len(tid) == 16
    t = Transaction(id=tid, date=date(2026, 6, 5), amount=Decimal("219"), description="NETFLIX.COM",
                    merchant="Netflix", category="streaming", source="jun.csv",
                    raw_hash=Transaction.hash_raw("05/06/2026,NETFLIX.COM,219.00,,"))
    assert t.currency == "MXN"
    assert t.amount == Decimal("219.00") and t.amount.as_tuple().exponent == -2
    assert len(t.raw_hash) == 64
    # mismo input, mismo id (determinista)
    assert tid == Transaction.make_id(date(2026, 6, 5), Decimal("219.00"), "NETFLIX.COM", "jun.csv")


def test_leak_kinds_and_action_kinds():
    from bond.core.models import ActionKind, LeakKind
    # v1 kinds plus the three added by the v2 contract (docs/contratos-v2.md, T077).
    assert {k.value for k in LeakKind} == {
        "ghost_subscription", "price_increase", "duplicate_charge", "avoidable_fee",
        "free_trial_converted", "fx_fee", "overlapping_service",
    }
    assert {k.value for k in ActionKind} == {"cancel_email", "claim_email", "replace_with_miniapp", "ignore"}


def test_leak_roundtrip_json():
    from bond.core.models import Leak, LeakKind
    leak = Leak(id="abc", kind=LeakKind.ghost_subscription, merchant="Disney+", monthly_amount=Decimal("159"),
                annual_amount=Decimal("1908"), confidence=0.8, evidence=["t1", "t2"],
                summary="Pagas 159 al mes por Disney+", details={"months": 6})
    again = Leak.model_validate_json(leak.model_dump_json())
    assert again == leak and again.annual_amount == Decimal("1908.00")
    with pytest.raises(ValidationError):
        Leak(id="x", kind="otra_cosa", merchant="m", monthly_amount=1, annual_amount=12, confidence=0.5,
             evidence=[], summary="s", details={})


def test_action_status_literal():
    from bond.core.models import Action, ActionKind
    a = Action(id="a1", leak_id="abc", kind=ActionKind.cancel_email, status="proposed", rationale="regla 1",
               payload={"to": "x@example.com"}, executed_at=None, result=None)
    assert a.status == "proposed"
    with pytest.raises(ValidationError):
        Action(id="a1", leak_id="abc", kind=ActionKind.cancel_email, status="enviado", rationale="r", payload={})


def test_miniapp_spec_minimal():
    from bond.core.models import Field, FieldType, MiniAppSpec, Table, View, ViewKind
    spec = MiniAppSpec(
        id="demo", name="Demo", description="d", version=1,
        tables=[Table(name="items", label="Items", fields=[
            Field(name="nombre", label="Nombre", type=FieldType.text, required=True),
            Field(name="precio", label="Precio", type=FieldType.money),
            Field(name="total", label="Total", type=FieldType.computed, formula="precio * 2"),
        ])],
        views=[View(name="items_list", kind=ViewKind.list, table="items", columns=None, title="Items"),
               View(name="items_form", kind=ViewKind.form, table="items", columns=None, title="Nuevo")],
    )
    assert spec.seed == {}
    assert spec.tables[0].fields[2].formula == "precio * 2"
    assert MiniAppSpec.model_validate_json(spec.model_dump_json()) == spec


def test_agent_event_literals():
    from bond.core.models import AgentEvent
    e = AgentEvent(run_id="r1", ts=datetime(2026, 12, 11, 10, 0, 0), agent="coordinator", type="decision",
                   message="Netflix: cancel_email", data={"leak_id": "abc"})
    assert e.data["leak_id"] == "abc"
    with pytest.raises(ValidationError):
        AgentEvent(run_id="r1", ts=datetime.now(), agent="jefe", type="decision", message="m")


def test_report_totals_are_decimal():
    from bond.core.models import Report
    r = Report(run_id="r1", period_start=date(2026, 6, 1), period_end=date(2026, 11, 30), leaks=[],
               total_monthly=Decimal("0"), total_annual=Decimal("0"), transactions_count=0)
    assert r.total_annual == Decimal("0.00")
