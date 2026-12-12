"""Tests for ``bond.agents.auditor`` in dry and live modes."""

from __future__ import annotations

import asyncio
import json
from collections import Counter
from decimal import Decimal
from pathlib import Path

import pytest

from bond.agents import auditor as auditor_mod
from bond.agents.auditor import Auditor, build_tools
from bond.agents.base import AgentError
from bond.core import config, llm
from bond.core.events import EventBus
from bond.core.models import Leak, LeakKind
from bond.ingest.pipeline import load_files
from bond.leaks.savings import Totals
from bond.privacy.pipeline import redact_transactions

REPO_ROOT = Path(__file__).resolve().parents[1]
SYNTHETIC_DIR = REPO_ROOT / "data" / "synthetic"
EXPECTED_PATH = SYNTHETIC_DIR / "expected.json"


@pytest.fixture
def dry_mode(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    config.reset_settings()
    yield
    config.reset_settings()


@pytest.fixture
def live_mode(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key-not-real")
    config.reset_settings()
    yield
    config.reset_settings()


def _load_redacted_synthetic():
    csv_paths = sorted(SYNTHETIC_DIR.glob("*.csv"))
    ingest = load_files(csv_paths)
    assert ingest.errors == []
    privacy = redact_transactions(ingest.transactions, use_llm=False)
    return privacy.transactions


def _expected_key(kind: str, merchant: str) -> tuple[str, str]:
    if kind == LeakKind.avoidable_fee.value and merchant.startswith("Comisión bancaria"):
        return (kind, "Comisión bancaria")
    return (kind, merchant)


def _run(agent: Auditor, payload: dict) -> dict:
    return asyncio.run(agent.run(payload))


@pytest.mark.skipif(not EXPECTED_PATH.exists(), reason="corpus sintético no generado")
def test_dry_run_synthetic_matches_expected_and_emits_decision_per_leak(dry_mode):
    expected = json.loads(EXPECTED_PATH.read_text(encoding="utf-8"))
    txs = _load_redacted_synthetic()

    bus = EventBus()
    run_id = "run-auditor-synthetic"
    agent = Auditor(bus, run_id)
    out = _run(agent, {"run_id": run_id, "transactions": txs})

    leaks: list[Leak] = out["leaks"]
    totals: Totals = out["totals"]

    assert all(isinstance(leak, Leak) for leak in leaks)
    assert isinstance(totals, Totals)

    # Matches expected.json (leaks + rule_candidates, v1 and v2 plants, 0 extras).
    v2 = expected.get("expected_v2", {})
    expected_entries = (
        expected["leaks"] + expected.get("rule_candidates", [])
        + v2.get("leaks", []) + v2.get("rule_candidates", [])
    )
    expected_counts = Counter((item["kind"], item["merchant"]) for item in expected_entries)
    detected_counts = Counter(_expected_key(leak.kind.value, leak.merchant) for leak in leaks)
    assert detected_counts == expected_counts

    # Ranked by annual_amount desc, then confidence desc.
    keys = [(-leak.annual_amount, -leak.confidence) for leak in leaks]
    assert keys == sorted(keys)

    # Non-double-counted totals: Spotify price_increase is superseded by Spotify ghost.
    spotify_ghost = next(
        leak for leak in leaks
        if leak.kind == LeakKind.ghost_subscription and leak.merchant == "Spotify"
    )
    spotify_pi = next(
        leak for leak in leaks
        if leak.kind == LeakKind.price_increase and leak.merchant == "Spotify"
    )
    assert spotify_pi.details.get("superseded_by") == spotify_ghost.id

    counted = [leak for leak in leaks if "superseded_by" not in leak.details]
    assert totals.monthly == sum((leak.monthly_amount for leak in counted), Decimal("0.00"))
    assert totals.annual == sum((leak.annual_amount for leak in counted), Decimal("0.00"))

    # Event sequence: started, detect_leaks, estimate_savings, one decision per leak, finished.
    events = bus.history(run_id)
    assert all(e.agent == "auditor" and e.run_id == run_id for e in events)

    expected_types = [
        "started",
        "tool_call",
        "tool_result",
        "tool_call",
        "tool_result",
        *["decision"] * len(leaks),
        "finished",
    ]
    assert [e.type for e in events] == expected_types
    assert events[0].data == {"mode": "dry"}
    assert events[1].data["tool"] == "detect_leaks"
    assert events[3].data["tool"] == "estimate_savings"

    decision_events = [e for e in events if e.type == "decision"]
    assert len(decision_events) == len(leaks)
    for event, leak in zip(decision_events, leaks, strict=True):
        expected_msg = f"Detecté {leak.kind.value} en {leak.merchant}: ${leak.annual_amount:,.2f}/año"
        assert event.message == expected_msg
        assert event.data["leak_id"] == leak.id
        assert event.data["kind"] == leak.kind.value
        assert event.data["merchant"] == leak.merchant
        assert event.data["summary"] == leak.summary
        assert leak.summary.strip() != ""


@pytest.mark.skipif(not EXPECTED_PATH.exists(), reason="corpus sintético no generado")
def test_live_mode_runs_tools_and_explains_each_leak(live_mode, monkeypatch):
    txs = _load_redacted_synthetic()
    seen: dict = {}

    def fake_loop(prompt, tools, max_steps, *, on_step, tool_specs, system, tier, already_redacted, run_id, agent):
        seen.update(
            prompt=prompt,
            specs=tool_specs,
            redacted=already_redacted,
            run_id=run_id,
            agent=agent,
        )
        out_detect = tools["detect_leaks"]()
        on_step({"step": 1, "type": "tool_call", "name": "detect_leaks", "input": {}})
        on_step({"step": 1, "type": "tool_result", "name": "detect_leaks", "output": out_detect, "is_error": False})

        out_totals = tools["estimate_savings"]()
        on_step({"step": 2, "type": "tool_call", "name": "estimate_savings", "input": {}})
        on_step({"step": 2, "type": "tool_result", "name": "estimate_savings", "output": out_totals, "is_error": False})

        return llm.LLMResult(
            text="Auditoría terminada.",
            tool_calls=[
                {"id": "t1", "name": "detect_leaks", "input": {}},
                {"id": "t2", "name": "estimate_savings", "input": {}},
            ],
        )

    explained_calls: list[tuple[str, str | None]] = []

    def fake_explain(leak: Leak, *, run_id: str | None = None) -> str:
        explained_calls.append((leak.id, run_id))
        return f"Explicación breve para {leak.merchant}."

    monkeypatch.setattr(llm, "run_tool_loop", fake_loop)
    monkeypatch.setattr(auditor_mod, "explain", fake_explain)

    bus = EventBus()
    run_id = "run-auditor-live"
    agent = Auditor(bus, run_id)
    out = _run(agent, {"run_id": run_id, "transactions": [tx.model_dump(mode="json") for tx in txs]})

    assert seen["redacted"] is True
    assert seen["agent"] == "auditor"
    assert seen["run_id"] == run_id
    assert [spec["name"] for spec in seen["specs"]] == ["detect_leaks", "estimate_savings"]
    # Prompt does not include raw transaction descriptions.
    assert all(tx.description not in seen["prompt"] for tx in txs[:10])

    leaks: list[Leak] = out["leaks"]
    assert len(leaks) == len(explained_calls)
    assert all(called_run_id == run_id for _, called_run_id in explained_calls)
    assert all(leak.summary == f"Explicación breve para {leak.merchant}." for leak in leaks)

    events = bus.history(run_id)
    assert events[0].data == {"mode": "live"}
    decision_events = [e for e in events if e.type == "decision"]
    assert len(decision_events) == len(leaks)
    assert events[-1].type == "finished"


def test_empty_transactions_returns_empty_and_zero_totals(dry_mode):
    bus = EventBus()
    agent = Auditor(bus, "run-empty")
    out = _run(agent, {"run_id": "run-empty", "transactions": []})

    assert out["leaks"] == []
    assert out["totals"] == Totals(monthly=Decimal("0.00"), annual=Decimal("0.00"), by_kind={})
    assert [e.type for e in bus.history("run-empty")] == [
        "started",
        "tool_call",
        "tool_result",
        "tool_call",
        "tool_result",
        "finished",
    ]


def test_missing_transactions_emits_error_and_raises_agent_error(dry_mode):
    bus = EventBus()
    agent = Auditor(bus, "run-missing")
    with pytest.raises(AgentError) as info:
        _run(agent, {"run_id": "run-missing"})

    assert isinstance(info.value.__cause__, ValueError)
    assert [e.type for e in bus.history("run-missing")] == ["started", "error"]


def test_tools_registration_and_order_guard():
    bus = EventBus()
    agent = Auditor(bus, "run-tools")
    registry = build_tools(agent)

    assert registry.names() == ["detect_leaks", "estimate_savings"]
    with pytest.raises(RuntimeError):
        registry.get("estimate_savings")()
