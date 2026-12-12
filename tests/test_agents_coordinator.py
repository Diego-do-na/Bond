"""Tests for ``bond.agents.coordinator``."""

from __future__ import annotations

import asyncio
import json
from collections import Counter
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest

from bond.actions.cancel_email import UserProfile
from bond.agents import coordinator as coordinator_mod
from bond.agents.auditor import Auditor
from bond.agents.builder import Builder
from bond.agents.coordinator import (
    CONCURRENCY_LIMIT,
    PLAN_MESSAGE_ES,
    CoordinatorResult,
    run_coordinator,
)
from bond.agents.negotiator import Negotiator
from bond.core import config, storage
from bond.core.events import EventBus
from bond.core.ledger import Ledger
from bond.core.models import ActionKind, LeakKind, Report, Transaction
from bond.ingest.pipeline import load_files
from bond.privacy.pipeline import redact_transactions
from bond.replace.evaluator import evaluate

REPO_ROOT = Path(__file__).resolve().parents[1]
SYNTHETIC_DIR = REPO_ROOT / "data" / "synthetic"
EXPECTED_PATH = SYNTHETIC_DIR / "expected.json"


@pytest.fixture
def env(monkeypatch, tmp_path):
    """Dry mode, no remote host, fresh in-memory database and clean ledger."""
    monkeypatch.chdir(tmp_path)
    for key in ("ANTHROPIC_API_KEY", "BOND_HOST_URL", "BOND_HOST_TOKEN"):
        monkeypatch.delenv(key, raising=False)
    config.reset_settings()
    Ledger.get().reset()
    storage.init_db("sqlite:///:memory:")
    yield monkeypatch
    config.reset_settings()
    Ledger.get().reset()


def _user() -> UserProfile:
    return UserProfile(name="Lucía Robles", email="lucia@ejemplo.mx", last4="4821")


def _load_redacted_synthetic() -> list[Transaction]:
    csv_paths = sorted(SYNTHETIC_DIR.glob("*.csv"))
    ingest = load_files(csv_paths)
    assert ingest.errors == []
    privacy = redact_transactions(ingest.transactions, use_llm=False)
    return privacy.transactions


def _alegra_monthly_transactions() -> list[Transaction]:
    """Three monthly Alegra SaaS charges (replaceable ``cotizaciones`` family)."""
    charges: list[Transaction] = []
    for month in (6, 7, 8, 9, 10, 11):
        tx_date = date(2026, month, 16)
        amount = Decimal("399.00")
        desc = "ALEGRA PLAN PYME"
        source = f"2026-{month:02d}.csv"
        charges.append(
            Transaction(
                id=Transaction.make_id(tx_date, amount, desc, source),
                date=tx_date,
                amount=amount,
                currency="MXN",
                description=desc,
                merchant="Alegra",
                category="software",
                source=source,
                raw_hash=Transaction.hash_raw(f"{tx_date.isoformat()},{desc},{amount}"),
            )
        )
    return charges


def _synthetic_with_replaceable_saas() -> list[Transaction]:
    """Synthetic corpus plus a replaceable SaaS. The v2 corpus already plants Alegra
    (699.00/month); mixing in a second Alegra price breaks its ghost detection, so the
    extra charges are only added to a corpus without it."""
    txs = _load_redacted_synthetic()
    if any(tx.merchant == "Alegra" for tx in txs):
        return txs
    return [*txs, *_alegra_monthly_transactions()]


@pytest.mark.skipif(not EXPECTED_PATH.exists(), reason="corpus sintético no generado")
def test_dry_run_synthetic_corpus_produces_all_action_kinds_and_event_sequence(env):
    txs = _synthetic_with_replaceable_saas()
    bus = EventBus()
    run_id = "run-coord-synthetic-all-kinds"

    result = asyncio.run(
        run_coordinator(run_id, txs, _user(), bus=bus, store=storage)
    )

    assert isinstance(result, CoordinatorResult)
    assert isinstance(result.report, Report)
    assert result.report.run_id == run_id
    assert result.report.transactions_count == len(txs)
    assert len(result.actions) == len(result.report.leaks)

    # At least one action of each required kind: cancel_email, claim_email, replace_with_miniapp.
    by_kind = Counter(action.kind for action in result.actions)
    assert by_kind[ActionKind.cancel_email] >= 1
    assert by_kind[ActionKind.claim_email] >= 1
    assert by_kind[ActionKind.replace_with_miniapp] >= 1
    assert all(action.status == "proposed" for action in result.actions)

    # Replace action points to a proposed (unpublished) MiniAppSpec saved in storage.
    replace_actions = [
        action for action in result.actions if action.kind == ActionKind.replace_with_miniapp
    ]
    assert len(result.specs) == len(replace_actions)
    for replace_action, spec in zip(replace_actions, result.specs, strict=True):
        assert replace_action.payload.get("app_spec_id") == spec.id
        assert storage.load_spec(spec.id) == spec
        assert storage.load_spec_url(spec.id) is None  # Builder never publishes in coordinator

    # Event sequence check (bus == persisted storage events).
    events = bus.history(run_id)
    persisted_events = storage.load_events(run_id)
    assert persisted_events == events

    assert events[0].agent == "coordinator"
    assert events[0].type == "started"
    assert events[0].data["mode"] == "dry"
    assert events[0].data["transactions_count"] == len(txs)

    assert events[1].agent == "coordinator"
    assert events[1].type == "decision"
    assert events[1].message == PLAN_MESSAGE_ES

    assert events[-1].agent == "coordinator"
    assert events[-1].type == "finished"
    finished_data = events[-1].data
    assert Decimal(finished_data["total_annual"]) == result.report.total_annual
    assert finished_data["actions_by_kind"] == {
        kind.value: count for kind, count in by_kind.items()
    }
    assert "ledger" in finished_data
    assert isinstance(finished_data["ledger"]["by_agent"], dict)
    assert finished_data["total_tokens"] == finished_data["ledger"]["total_tokens"]
    assert finished_data["estimated_usd"] == finished_data["ledger"]["estimated_usd"]

    # Never offers or calls publish_miniapp during coordinator runs.
    builder_tools = [
        e.data.get("tool")
        for e in events
        if e.agent == "builder" and e.type == "tool_call"
    ]
    assert "evaluate_replacement" in builder_tools
    assert "propose_miniapp" in builder_tools
    assert "publish_miniapp" not in builder_tools

    # One coordinator decision summary per leak, formatted "{merchant}: {kind} porque {rationale}".
    coord_leak_decisions = [
        e
        for e in events
        if e.agent == "coordinator" and e.type == "decision" and "leak_id" in e.data
    ]
    assert len(coord_leak_decisions) == len(result.report.leaks)

    leak_by_id = {leak.id: leak for leak in result.report.leaks}
    action_by_leak = {action.leak_id: action for action in result.actions}
    for decision_event in coord_leak_decisions:
        lid = decision_event.data["leak_id"]
        leak = leak_by_id[lid]
        action = action_by_leak[lid]
        expected_msg = f"{leak.merchant}: {action.kind.value} porque {action.rationale}"
        assert decision_event.message == expected_msg
        assert decision_event.data["merchant"] == leak.merchant
        assert decision_event.data["kind"] == action.kind.value
        assert decision_event.data["action_kind"] == action.kind.value
        assert decision_event.data["action_id"] == action.id
        assert decision_event.data["rationale"] == action.rationale

    # Ordering: started -> plan decision -> auditor finished -> per-leak decisions -> coordinator finished.
    auditor_finished_idx = next(
        idx for idx, e in enumerate(events) if e.agent == "auditor" and e.type == "finished"
    )
    first_leak_decision_idx = min(events.index(e) for e in coord_leak_decisions)
    last_leak_decision_idx = max(events.index(e) for e in coord_leak_decisions)
    assert 1 < auditor_finished_idx < first_leak_decision_idx <= last_leak_decision_idx < len(events) - 1

    # Storage persistence: Run marked done, leaks and actions saved.
    saved_run = storage.load_run(run_id)
    assert saved_run is not None
    assert saved_run.status == "done"
    assert saved_run.period_start == result.report.period_start
    assert saved_run.period_end == result.report.period_end
    assert storage.load_leaks(run_id) == result.report.leaks
    assert {a.id: a for a in storage.load_actions(run_id)} == {
        a.id: a for a in result.actions
    }


@pytest.mark.skipif(not EXPECTED_PATH.exists(), reason="corpus sintético no generado")
def test_dry_run_unmodified_synthetic_csvs_matches_expected_leaks_and_follows_evaluator(env):
    expected = json.loads(EXPECTED_PATH.read_text(encoding="utf-8"))
    txs = _load_redacted_synthetic()
    bus = EventBus()
    run_id = "run-coord-raw-synthetic"

    result = asyncio.run(
        run_coordinator(run_id, txs, _user(), bus=bus, store=storage)
    )

    assert result.report.transactions_count == expected["total_transactions"]
    v2 = expected.get("expected_v2", {})
    expected_entries = (
        expected["leaks"] + expected.get("rule_candidates", [])
        + v2.get("leaks", []) + v2.get("rule_candidates", [])
    )
    assert len(result.report.leaks) == len(expected_entries)
    assert len(result.actions) == len(result.report.leaks)

    by_kind = Counter(action.kind for action in result.actions)
    assert by_kind[ActionKind.cancel_email] >= 1
    assert by_kind[ActionKind.claim_email] >= 1

    canva_leak = next(
        leak
        for leak in result.report.leaks
        if leak.merchant == "Canva" and leak.kind == LeakKind.ghost_subscription
    )
    canva_action = next(action for action in result.actions if action.leak_id == canva_leak.id)
    verdict = evaluate(canva_leak, run_id=run_id)
    expected_canva_kind = (
        ActionKind.replace_with_miniapp if verdict.replaceable else ActionKind.cancel_email
    )
    assert canva_action.kind == expected_canva_kind

    saved_run = storage.load_run(run_id)
    assert saved_run is not None and saved_run.status == "done"


@pytest.mark.skipif(not EXPECTED_PATH.exists(), reason="corpus sintético no generado")
def test_parallel_leak_processing_is_bounded_by_semaphore_three(env, monkeypatch):
    txs = _load_redacted_synthetic()
    original_run = Negotiator.run
    in_flight = 0
    peak_in_flight = 0

    async def tracked_run(self: Negotiator, payload: dict) -> dict:
        nonlocal in_flight, peak_in_flight
        in_flight += 1
        peak_in_flight = max(peak_in_flight, in_flight)
        try:
            await asyncio.sleep(0.02)
            return await original_run(self, payload)
        finally:
            in_flight -= 1

    monkeypatch.setattr(Negotiator, "run", tracked_run)

    bus = EventBus()
    result = asyncio.run(
        run_coordinator("run-coord-sem", txs, _user(), bus=bus, store=storage)
    )

    assert len(result.actions) >= 5
    assert 2 <= peak_in_flight <= CONCURRENCY_LIMIT


@pytest.mark.skipif(not EXPECTED_PATH.exists(), reason="corpus sintético no generado")
def test_builder_and_negotiator_errors_do_not_abort_run(env, monkeypatch):
    txs = _synthetic_with_replaceable_saas()
    original_neg_run = Negotiator.run

    async def flaky_negotiator(self: Negotiator, payload: dict) -> dict:
        leak = payload["leak"]
        merchant = leak["merchant"] if isinstance(leak, dict) else leak.merchant
        if merchant == "Telcel":
            raise RuntimeError("DATO_SENSIBLE_QUE_NO_DEBE_SALIR")
        return await original_neg_run(self, payload)

    async def failing_builder(self: Builder, payload: dict) -> dict:
        raise RuntimeError("FALLO_INTERNO_CONSTRUCTOR")

    monkeypatch.setattr(Negotiator, "run", flaky_negotiator)
    monkeypatch.setattr(Builder, "run", failing_builder)

    bus = EventBus()
    run_id = "run-coord-isolated-errors"
    result = asyncio.run(
        run_coordinator(run_id, txs, _user(), bus=bus, store=storage)
    )

    # All leaks except Telcel still produced proposed actions; Alegra kept replace_with_miniapp without spec.
    assert len(result.actions) == len(result.report.leaks) - 1
    replace_action = next(
        a for a in result.actions if a.kind == ActionKind.replace_with_miniapp
    )
    assert replace_action.payload.get("app_spec_id") is None
    assert result.specs == []

    events = bus.history(run_id)
    error_events = [e for e in events if e.type == "error"]
    assert {e.agent for e in error_events} == {"negotiator", "builder"}
    for err in error_events:
        assert "DATO_SENSIBLE_QUE_NO_DEBE_SALIR" not in err.message
        assert "FALLO_INTERNO_CONSTRUCTOR" not in err.message
        assert "RuntimeError" in err.message

    assert events[-1].agent == "coordinator"
    assert events[-1].type == "finished"
    saved_run = storage.load_run(run_id)
    assert saved_run is not None and saved_run.status == "done"


def test_auditor_failure_emits_error_and_marks_run_done(env, monkeypatch):
    async def broken_auditor(self: Auditor, payload: dict) -> dict:
        raise RuntimeError("AUDITOR_CRASH")

    monkeypatch.setattr(Auditor, "run", broken_auditor)

    bus = EventBus()
    run_id = "run-coord-auditor-error"
    result = asyncio.run(
        run_coordinator(run_id, _alegra_monthly_transactions(), _user(), bus=bus, store=storage)
    )

    assert result.report.leaks == []
    assert result.actions == []
    assert result.specs == []

    events = bus.history(run_id)
    assert [e.type for e in events] == ["started", "decision", "error", "finished"]
    assert events[2].agent == "auditor"
    assert "AUDITOR_CRASH" not in events[2].message
    saved_run = storage.load_run(run_id)
    assert saved_run is not None and saved_run.status == "done"


@pytest.mark.skipif(not EXPECTED_PATH.exists(), reason="corpus sintético no generado")
def test_evaluator_only_called_for_software_category_and_survives_error(env, monkeypatch):
    txs = _load_redacted_synthetic()
    evaluated_merchants: list[str] = []

    def failing_evaluate(leak, *, run_id=None):
        evaluated_merchants.append(leak.merchant)
        assert leak.details.get("category") == "software"
        raise ValueError("EVALUATOR_BOOM")

    monkeypatch.setattr(coordinator_mod, "evaluate", failing_evaluate)

    bus = EventBus()
    run_id = "run-coord-eval-only-software"
    result = asyncio.run(
        run_coordinator(run_id, txs, _user(), bus=bus, store=storage)
    )

    # Software leaks of the v1 corpus plus the v2 plants (Alegra, Duolingo, AWS).
    assert set(evaluated_merchants) == {"Canva", "Microsoft 365", "Alegra", "Duolingo", "AWS"}
    assert len(result.actions) == len(result.report.leaks)

    error_events = [e for e in bus.history(run_id) if e.type == "error"]
    assert len(error_events) == len(evaluated_merchants)
    assert all(e.agent == "builder" and "EVALUATOR_BOOM" not in e.message for e in error_events)


def test_unredacted_descriptions_are_enforced_clean_and_empty_run_succeeds(env):
    dirty_tx = Transaction(
        id="tx-dirty-0001",
        date=date(2026, 6, 10),
        amount=Decimal("200.00"),
        currency="MXN",
        description="PAGO A juan.perez@ejemplo.com",
        merchant=None,
        category="other",
        source="2026-06.csv",
        raw_hash=Transaction.hash_raw("raw"),
    )
    bus = EventBus()
    run_id = "run-coord-privacy-guard"
    result = asyncio.run(
        run_coordinator(run_id, [dirty_tx], _user(), bus=bus, store=storage)
    )

    assert result.report.transactions_count == 1
    stored_txs = storage.load_transactions(run_id)
    assert len(stored_txs) == 1
    assert "@" not in stored_txs[0].description
    assert stored_txs[0].description == "[DESCRIPCION_TACHADA]"
    for event in bus.history(run_id):
        assert "juan.perez@ejemplo.com" not in event.message
        assert "juan.perez@ejemplo.com" not in json.dumps(event.data)


def test_real_tool_agent_error_in_builder_emits_single_error_event(env):
    """Invoice Simple triggers facturacion_simple (no example spec -> ValueError -> AgentError)."""
    charges = [
        Transaction(
            id=Transaction.make_id(date(2026, month, 12), Decimal("199.00"), "INVOICE SIMPLE PRO", f"2026-{month:02d}.csv"),
            date=date(2026, month, 12),
            amount=Decimal("199.00"),
            currency="MXN",
            description="INVOICE SIMPLE PRO",
            merchant="Invoice Simple",
            category="software",
            source=f"2026-{month:02d}.csv",
            raw_hash=Transaction.hash_raw(f"2026-{month:02d}-12"),
        )
        for month in (6, 7, 8)
    ]
    bus = EventBus()
    run_id = "run-coord-real-agent-error"
    result = asyncio.run(
        run_coordinator(run_id, charges, {"name": "Ana", "business": "consultoría"}, bus=bus, store=storage)
    )

    assert len(result.actions) == 1
    assert result.actions[0].kind == ActionKind.replace_with_miniapp
    assert result.actions[0].payload.get("app_spec_id") is None
    assert result.specs == []

    error_events = [e for e in bus.history(run_id) if e.type == "error"]
    assert len(error_events) == 1
    assert error_events[0].agent == "builder"
    assert bus.history(run_id)[-1].agent == "coordinator"
    assert bus.history(run_id)[-1].type == "finished"
    assert storage.load_run(run_id).status == "done"

