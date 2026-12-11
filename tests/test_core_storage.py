import threading
from datetime import date, datetime, timezone
from decimal import Decimal

import pytest

from bond.core import config, storage
from bond.core.models import (
    Action,
    ActionKind,
    AgentEvent,
    Field,
    FieldType,
    Leak,
    LeakKind,
    MiniAppSpec,
    Table,
    Transaction,
    View,
    ViewKind,
)


@pytest.fixture(autouse=True)
def memory_db():
    storage.init_db("sqlite:///:memory:")


def make_transaction(tx_id="t1", amount="129.00"):
    return Transaction(
        id=tx_id,
        date=date(2026, 5, 3),
        amount=Decimal(amount),
        description="SPOTIFY [TARJETA]",
        merchant="Spotify",
        category=None,
        source="mayo.csv",
        raw_hash=Transaction.hash_raw(tx_id),
    )


def make_leak(leak_id="l1"):
    return Leak(
        id=leak_id,
        kind=LeakKind.price_increase,
        merchant="Spotify",
        monthly_amount=Decimal("14.00"),
        annual_amount=Decimal("168.00"),
        confidence=0.9,
        evidence=["t1"],
        summary="Subió de precio.",
        details={"since": "2026-04-03"},
    )


def make_action(action_id="a1", status="proposed"):
    return Action(
        id=action_id,
        leak_id="l1",
        kind=ActionKind.cancel_email,
        status=status,
        rationale="Subió sin aviso",
        payload={"to": "soporte@example.com"},
        executed_at=None,
        result=None,
    )


def make_spec(version=1):
    return MiniAppSpec(
        id="app1",
        name="Cotizador",
        description="Cotizaciones",
        version=version,
        tables=[Table(name="clientes", label="Clientes",
                      fields=[Field(name="nombre", label="Nombre", type=FieldType.text)])],
        views=[View(name="alta", kind=ViewKind.form, table="clientes",
                    columns=None, title="Alta")],
        seed={"clientes": [{"nombre": "Cliente de prueba"}]},
    )


def make_event(message, run_id="r1"):
    return AgentEvent(
        run_id=run_id,
        ts=datetime(2026, 12, 10, 12, 0, tzinfo=timezone.utc),
        agent="auditor",
        type="decision",
        message=message,
        data={"n": 1},
    )


def test_run_is_created_then_updated():
    created = storage.save_run("r1")
    assert created.status == "queued"
    assert created.privacy_counts == {}

    storage.save_run("r1", privacy_counts={"email": 2}, period_start=date(2026, 1, 1))
    storage.save_run("r1", status="done", period_end=date(2026, 6, 30))

    run = storage.load_run("r1")
    assert run.status == "done"
    assert run.privacy_counts == {"email": 2}
    assert (run.period_start, run.period_end) == (date(2026, 1, 1), date(2026, 6, 30))
    assert run.created_at is not None
    assert storage.load_run("missing") is None


def test_transactions_round_trip_keeps_order_and_replaces():
    transactions = [make_transaction("z"), make_transaction("a", "-50.00")]
    storage.save_transactions("r1", transactions)
    assert storage.load_transactions("r1") == transactions

    storage.save_transactions("r1", [transactions[1], transactions[1]])
    assert storage.load_transactions("r1") == [transactions[1]]


def test_same_ids_can_live_in_two_runs():
    for run_id in ("r1", "r2"):
        storage.save_transactions(run_id, [make_transaction()])
        storage.save_leaks(run_id, [make_leak()])
    assert storage.load_transactions("r1") == storage.load_transactions("r2")
    assert storage.load_leaks("r1") == storage.load_leaks("r2") == [make_leak()]


def test_leaks_round_trip():
    leaks = [make_leak("l2"), make_leak("l1")]
    storage.save_leaks("r1", leaks)
    assert storage.load_leaks("r1") == leaks
    assert storage.load_leaks("other") == []


def test_update_action_changes_status():
    storage.save_action("r1", make_action("a2"))
    storage.save_action("r1", make_action("a1"))
    assert storage.load_actions("r1") == [make_action("a2"), make_action("a1")]

    sent = make_action("a2", status="sent").model_copy(
        update={"executed_at": datetime(2026, 12, 10, tzinfo=timezone.utc),
                "result": {"provider": "dry"}}
    )
    storage.update_action(sent)

    assert storage.load_action("a2") == sent
    assert storage.load_actions("r1") == [sent, make_action("a1")]


def test_action_errors():
    with pytest.raises(KeyError):
        storage.update_action(make_action())
    assert storage.load_action("a1") is None

    storage.save_action("r1", make_action())
    with pytest.raises(ValueError):
        storage.save_action("r2", make_action())
    assert storage.load_actions("r2") == []


def test_spec_round_trip_and_versions():
    storage.save_spec(make_spec(1), run_id="r1", url="http://localhost:8000/a/app1")
    storage.save_spec(make_spec(2))

    assert storage.load_spec("app1") == make_spec(2)
    assert storage.load_spec("app1", version=1) == make_spec(1)
    assert storage.load_spec_url("app1") == "http://localhost:8000/a/app1"

    storage.save_spec(make_spec(2), url="https://example.com/apps/app1")
    assert storage.load_spec_url("app1") == "https://example.com/apps/app1"
    assert storage.load_spec("missing") is None
    assert storage.load_spec_url("missing") is None


def test_events_round_trip_in_append_order():
    events = [make_event("uno"), make_event("dos")]
    for event in events:
        storage.append_event(event)
    storage.append_event(make_event("otro", run_id="r2"))
    assert storage.load_events("r1") == events


def test_memory_db_is_shared_across_threads():
    storage.save_run("r1")
    seen = []
    thread = threading.Thread(target=lambda: seen.append(storage.load_run("r1")))
    thread.start()
    thread.join()
    assert seen[0] is not None


def test_init_db_uses_bond_db_url(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("BOND_DB_URL", "sqlite:///from_env.db")
    monkeypatch.setattr(storage, "_engine", None)
    config.reset_settings()
    try:
        storage.save_run("r1")  # first use initializes from the environment
        assert (tmp_path / "from_env.db").exists()
        storage.init_db()  # keeps the engine and the data
        assert storage.load_run("r1") is not None
    finally:
        config.reset_settings()
