"""Human explanations of leaks and decisions (bond.agents.narrate)."""
from __future__ import annotations

import asyncio
import re
from decimal import Decimal
from pathlib import Path

import pytest

from bond.actions.cancel_email import UserProfile
from bond.agents import narrate
from bond.agents.coordinator import PLAN_MESSAGE_ES, run_coordinator
from bond.agents.policy import decide
from bond.core import config, storage
from bond.core.events import EventBus
from bond.core.ledger import Ledger
from bond.core.models import ActionKind, Leak, LeakKind
from bond.ingest.pipeline import load_files
from bond.privacy.pipeline import redact_transactions
from bond.replace.evaluator import Feasibility

SYNTHETIC_DIR = Path(__file__).resolve().parents[1] / "data" / "synthetic"
BIG_NUMBER = re.compile(r"(?<![\$\d,.])\d[\d,]*\.\d+|(?<![\$\d,.])\d{3,}")


def _leak(kind, annual, conf=0.8, merchant="Sports World", **details) -> Leak:
    annual = Decimal(str(annual))
    return Leak(
        id="l1", kind=kind, merchant=merchant,
        monthly_amount=(annual / 12).quantize(Decimal("0.01")), annual_amount=annual,
        confidence=conf, evidence=[], summary="s", details=details,
    )


def _feas(ok: bool) -> Feasibility:
    return Feasibility(replaceable=ok, family="cotizaciones" if ok else None, reason_es="r", confidence=0.9)


def _assert_clean(explain: dict, merchant: str = "") -> None:
    assert set(explain) == {"short", "detail", "method", "trace"}
    short = explain["short"]
    assert short and "porque La" not in short and "confianza es 0." not in short
    # Digits in a merchant name ("Microsoft 365") are not unformatted amounts.
    assert not BIG_NUMBER.search(short.replace(merchant, "") if merchant else short), short
    assert not re.search(r"\d\)", short)
    assert explain["detail"] and explain["method"]
    assert explain["trace"] and [s["step"] for s in explain["trace"]] == list(range(1, len(explain["trace"]) + 1))
    for text in (explain["detail"], explain["method"]):
        assert "confianza es 0." not in text


def test_snapshot_cancel_ghost():
    leak = _leak(LeakKind.ghost_subscription, 13188, conf=0.9, category="gym", months=6)
    ex = decide(leak, None).explain
    assert ex["short"] == "Cancela Sports World: pagas $1,099 al mes y no hay señales de uso que lo justifiquen."
    _assert_clean(ex)


def test_snapshot_ignore_price_increase():
    leak = _leak(LeakKind.price_increase, 168, old_price="99.00", new_price="113.00")
    d = decide(leak, None)
    assert d.kind == ActionKind.ignore
    assert d.rationale_es == "No hagas nada con Sports World: el aumento es de solo $168 al año."


CASES = [
    (_leak(LeakKind.ghost_subscription, 13188, conf=0.9, category="gym"), None, ActionKind.cancel_email),
    (_leak(LeakKind.ghost_subscription, 1788, conf=0.9, category="software", merchant="Alegra"), _feas(True), ActionKind.replace_with_miniapp),
    (_leak(LeakKind.ghost_subscription, 1908, conf=0.5, category="streaming"), None, ActionKind.ignore),
    (_leak(LeakKind.price_increase, 600, old_price="99.00", new_price="149.00", since="2026-03-01", category="streaming"), None, ActionKind.cancel_email),
    (_leak(LeakKind.price_increase, 168, category="streaming"), None, ActionKind.ignore),
    (_leak(LeakKind.duplicate_charge, 499, dates=["2026-05-01", "2026-05-02"], category="streaming"), None, ActionKind.claim_email),
    (_leak(LeakKind.avoidable_fee, 950, merchant="Comisión bancaria: manejo de cuenta", occurrences=1), None, ActionKind.claim_email),
    (_leak(LeakKind.avoidable_fee, 1440, merchant="Comisión bancaria: manejo de cuenta", occurrences=6), None, ActionKind.ignore),
    (_leak(LeakKind.avoidable_fee, 1440, merchant="Comisión bancaria: manejo de cuenta"), None, ActionKind.ignore),
    (_leak(LeakKind.free_trial_converted, 2388, trial_amount="1.00", days_to_convert=14, since="2026-04-01", merchant="Spotify"), None, ActionKind.cancel_email),
    (_leak(LeakKind.fx_fee, 960, merchant="Comisión por divisas", fee_each="20.00", occurrences=4), None, ActionKind.ignore),
    (_leak(LeakKind.overlapping_service, 3000, merchant="Netflix", overlaps_with=["HBO Max", "Disney+"]), None, ActionKind.ignore),
]


@pytest.mark.parametrize("leak,feas,expected", CASES)
def test_every_leak_and_decision_is_covered(leak, feas, expected):
    d = decide(leak, feas)
    assert d.kind == expected
    assert d.explain is not None and d.rationale_es == d.explain["short"]
    _assert_clean(d.explain)
    _assert_clean(narrate.explain_leak(leak))
    assert narrate.explain_decision(leak, expected, feas)["short"] == d.explain["short"]


def test_all_leak_kinds_are_covered_by_cases():
    assert {c[0].kind for c in CASES} == set(LeakKind)


def test_money_format():
    assert narrate.money("1099.00") == "$1,099"
    assert narrate.money(Decimal("1099.5")) == "$1,099.50"


def test_replacement_explain():
    _assert_clean(narrate.explain_replacement("Alegra", replaceable=True, family="cotizaciones", name="Cotizador", tables=4))
    _assert_clean(narrate.explain_replacement("Canva", replaceable=False, reason="es un servicio de diseño"))


@pytest.fixture
def env(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    for key in ("ANTHROPIC_API_KEY", "BOND_HOST_URL", "BOND_HOST_TOKEN"):
        monkeypatch.delenv(key, raising=False)
    config.reset_settings()
    Ledger.get().reset()
    storage.init_db("sqlite:///:memory:")
    yield
    config.reset_settings()
    Ledger.get().reset()


def test_demo_run_events_carry_explain(env):
    ingest = load_files(sorted(SYNTHETIC_DIR.glob("*.csv")))
    txs = redact_transactions(ingest.transactions, use_llm=False).transactions
    bus = EventBus()
    user = UserProfile(name="Lucía Robles", email="lucia@ejemplo.mx", last4="4821")
    asyncio.run(run_coordinator("run-narrate", txs, user, bus=bus, store=storage))
    events = bus.history("run-narrate")

    plan = events[1]
    assert plan.message == PLAN_MESSAGE_ES and not re.search(r"\d\)", plan.message)

    decisions = [e for e in events if e.agent == "coordinator" and e.type == "decision" and "leak_id" in e.data]
    assert decisions
    for event in decisions:
        explain = event.data["explain"]
        _assert_clean(explain, event.data.get("merchant", ""))
        assert event.message == explain["short"]
    for event in events:
        if event.agent == "negotiator" and event.type == "decision":
            _assert_clean(event.data["explain"], event.data.get("output", {}).get("merchant", ""))
