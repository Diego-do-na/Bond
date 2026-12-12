"""Verified savings (T097): two successive runs, with and without the charge. No network."""
from __future__ import annotations

import time
from datetime import date
from decimal import Decimal

import pytest

from bond.core import config, storage
from bond.core.ledger import Ledger
from bond.core.models import Leak, LeakKind, Transaction
from bond.product import leak_state, proposals, verify_savings
from bond.product.tables import LeakStateRow, SavingsVerificationRow


@pytest.fixture(autouse=True)
def isolated(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    for key in ("ANTHROPIC_API_KEY", "BOND_HOST_URL", "BOND_HOST_TOKEN"):
        monkeypatch.delenv(key, raising=False)
    config.reset_settings()
    Ledger.get().reset()
    storage.init_db(f"sqlite:///{tmp_path / 'verify.db'}")
    yield
    config.reset_settings()
    Ledger.get().reset()


def _tx(day: date, amount: str, merchant: str = "Sports World") -> Transaction:
    desc = f"{merchant} {day.isoformat()}"
    return Transaction(
        id=Transaction.make_id(day, Decimal(amount), desc, "test"), date=day, amount=Decimal(amount),
        description=desc, merchant=merchant, category="Salud", source="test", raw_hash="h" + day.isoformat(),
    )


def _leak() -> Leak:
    return Leak(
        id="leak-sw", kind=LeakKind.ghost_subscription, merchant="Sports World",
        monthly_amount=Decimal("1099.00"), annual_amount=Decimal("13188.00"), confidence=0.9,
        evidence=[], summary="Gimnasio", details={"since": "2026-09-15"},
    )


def _run1(*, sent: bool = True) -> None:
    storage.save_run("r1", status="done")
    storage.save_transactions("r1", [_tx(date(2026, 9, 15), "1099.00"), _tx(date(2026, 10, 15), "1099.00"),
                                     _tx(date(2026, 11, 15), "1099.00"), _tx(date(2026, 11, 20), "50.00", "Otro")])
    storage.save_leaks("r1", [_leak()])
    if sent:
        leak_state.mark_sent("leak-sw")
    time.sleep(0.01)


def _run2(*, charged: bool) -> None:
    storage.save_run("r2", status="done")
    txs = [_tx(date(2026, 12, 3), "80.00", "Otro"), _tx(date(2026, 12, 28), "90.00", "Otro")]
    if charged:
        txs.append(_tx(date(2026, 12, 16), "1099.00"))
    storage.save_transactions("r2", txs)


def test_charge_gone_is_verified():
    _run1()
    _run2(charged=False)
    assert verify_savings.verify("r2") == {"verified": ["leak-sw"], "failed": []}
    assert leak_state.get_state("leak-sw")[0] == "resolved_verified"
    with storage._transaction() as session:
        row = session.get(SavingsVerificationRow, "leak-sw")
        assert row.verified_period == "2026-12"
        assert row.annual_amount == Decimal("13188.00")
        assert row.run_id == "r2" and len(row.evidence) == 1
        note = session.get(LeakStateRow, "leak-sw").note
    assert note == "Sports World no te cobró en diciembre: ahorro confirmado de $13,188 al año"
    assert verify_savings.verify("r2") == {"verified": [], "failed": []}  # idempotent


def test_charge_still_there_creates_proposal():
    _run1()
    _run2(charged=True)
    assert verify_savings.verify("r2") == {"verified": [], "failed": ["leak-sw"]}
    assert leak_state.get_state("leak-sw")[0] == "sent"
    items = proposals.list_open()
    assert len(items) == 1 and "no se aplicó" in items[0].title
    assert items[0].payload["leak_id"] == "leak-sw"
    assert verify_savings.verify("r2")["failed"] == []  # no duplicate
    assert len(proposals.list_open()) == 1


def test_period_not_covering_expected_date_waits():
    _run1()
    storage.save_run("r2", status="done")
    storage.save_transactions("r2", [_tx(date(2026, 12, 10), "80.00", "Otro")])
    assert verify_savings.verify("r2") == {"verified": [], "failed": []}
    assert leak_state.get_state("leak-sw")[0] == "sent"


def test_detected_leak_is_ignored():
    _run1(sent=False)
    _run2(charged=False)
    assert verify_savings.verify("r2") == {"verified": [], "failed": []}
    assert leak_state.get_state("leak-sw")[0] == "detected"
