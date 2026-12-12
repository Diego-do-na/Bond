"""Tests for dry-only formal claims (UNE / PROFECO) and coordinator integration."""

from __future__ import annotations

import asyncio
import json
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest
from pydantic import ValidationError

from bond.actions import executor, formal_claim
from bond.actions.cancel_email import UserProfile
from bond.actions.templates import LAST4_PLACEHOLDER, NAME_PLACEHOLDER
from bond.agents.coordinator import run_coordinator
from bond.core import config, storage
from bond.core.events import EventBus
from bond.core.ledger import Ledger
from bond.core.models import Action, ActionKind, Leak, LeakKind
from bond.ingest.pipeline import load_files
from bond.privacy.pipeline import redact_transactions

REPO_ROOT = Path(__file__).resolve().parents[1]
SYNTHETIC_DIR = REPO_ROOT / "data" / "synthetic"
EXPECTED_PATH = SYNTHETIC_DIR / "expected.json"


@pytest.fixture
def env(monkeypatch, tmp_path):
    """Dry mode, isolated cwd for outbox/formal/, fresh in-memory DB."""
    monkeypatch.chdir(tmp_path)
    for key in ("ANTHROPIC_API_KEY", "BOND_HOST_URL", "BOND_HOST_TOKEN", "BOND_SECRET"):
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setenv("EMAIL_PROVIDER", "dry")
    config.reset_settings()
    Ledger.get().reset()
    storage.init_db("sqlite:///:memory:")
    yield tmp_path
    config.reset_settings()
    Ledger.get().reset()


def _telcel_leak() -> Leak:
    return Leak(
        id="lk-telcel-dup",
        kind=LeakKind.duplicate_charge,
        merchant="Telcel",
        monthly_amount=Decimal("499.00"),
        annual_amount=Decimal("499.00"),
        confidence=0.9,
        evidence=["tx-telcel-1", "tx-telcel-2"],
        summary="Telcel cobró $499.00 dos veces.",
        details={"dates": ["2026-10-03", "2026-10-03"], "rule": 1},
    )


def _fee_leak() -> Leak:
    return Leak(
        id="lk-fee-anualidad",
        kind=LeakKind.avoidable_fee,
        merchant="Comisión bancaria: Anualidad",
        monthly_amount=Decimal("79.17"),
        annual_amount=Decimal("950.00"),
        confidence=0.8,
        evidence=["tx-fee-1"],
        summary="Comisión por anualidad.",
        details={
            "fee_type": "anualidad",
            "avoidable": True,
            "occurrences": 1,
            "dates": ["2026-08-15"],
            "amounts": ["950.00"],
        },
    )


def _user() -> UserProfile:
    return UserProfile(name="Lucía Robles", email="lucia@ejemplo.mx", last4="4821")


def test_render_une_and_profeco_for_duplicate_and_fee():
    charges = [(date(2026, 10, 3), Decimal("499.00")), (date(2026, 10, 3), Decimal("499.00"))]
    une, missing_une = formal_claim.render_une_claim(
        "Telcel",
        charges,
        "4821",
        reference="tx-telcel-1, tx-telcel-2",
        user_name="Lucía Robles",
        bank_name="Banco Ejemplo",
        leak_kind=LeakKind.duplicate_charge,
        issue_date=date(2026, 12, 11),
    )
    profeco, missing_profeco = formal_claim.render_profeco_claim(
        "Telcel",
        charges,
        "4821",
        reference="tx-telcel-1, tx-telcel-2",
        user_name="Lucía Robles",
        leak_kind=LeakKind.duplicate_charge,
        issue_date=date(2026, 12, 11),
    )

    assert missing_une == []
    assert missing_profeco == []
    for text in (une, profeco):
        assert "Telcel" in text
        assert "03/10/2026: $499.00 MXN" in text
        assert "4821" in text
        assert "Lucía Robles" in text
        assert "No constituye asesoría legal" in text
    assert "UNE" in une and "Banco Ejemplo" in une and "CONDUSEF" in une
    assert "PROFECO" in profeco and "Concilianet" in profeco

    fee_une, fee_missing = formal_claim.render_une_claim(
        "Comisión bancaria: Anualidad",
        [(date(2026, 8, 15), Decimal("950.00"))],
        "4821",
        user_name="Lucía Robles",
        leak_kind=LeakKind.avoidable_fee,
    )
    assert fee_missing == []
    assert "comisión" in fee_une.lower()
    assert "$950.00 MXN" in fee_une
    assert formal_claim.BANK_PLACEHOLDER in fee_une


def test_missing_profile_fields_and_full_card_never_truncated(env):
    leak = _telcel_leak()
    payload = formal_claim.build_formal_claim(
        leak,
        {"name": "", "last4": "4152313412345678"},
        write_file=True,
    )

    assert payload["missing_fields"] == ["user_name", "last4"]
    assert NAME_PLACEHOLDER in payload["une_text"]
    assert LAST4_PLACEHOLDER in payload["une_text"]
    assert NAME_PLACEHOLDER in payload["profeco_text"]
    assert LAST4_PLACEHOLDER in payload["profeco_text"]
    assert "4152313412345678" not in payload["markdown"]
    assert "5678" not in payload["markdown"]
    assert "to" not in payload
    assert payload["dry_only"] is True
    assert payload["sendable"] is False

    md_path = Path(payload["markdown_path"])
    assert md_path.exists()
    assert md_path.parent == Path("outbox") / "formal"
    assert md_path.suffix == ".md"


@pytest.mark.skipif(not EXPECTED_PATH.exists(), reason="corpus sintético no generado")
def test_coordinator_generates_formal_claim_for_telcel_duplicate_and_fees(env):
    csv_paths = sorted(SYNTHETIC_DIR.glob("*.csv"))
    ingest = load_files(csv_paths)
    assert ingest.errors == []
    txs = redact_transactions(ingest.transactions, use_llm=False).transactions

    bus = EventBus()
    run_id = "run-formal-claim-synthetic"
    result = asyncio.run(run_coordinator(run_id, txs, _user(), bus=bus, store=storage))

    telcel_leak = next(
        leak
        for leak in result.report.leaks
        if leak.kind == LeakKind.duplicate_charge and leak.merchant == "Telcel"
    )
    telcel_formal = next(
        (fc for fc in result.formal_claims if fc["leak_id"] == telcel_leak.id),
        None,
    )
    assert telcel_formal is not None
    assert telcel_formal["kind"] == "formal_claim"
    assert telcel_formal["dry_only"] is True
    assert telcel_formal["sendable"] is False
    assert "to" not in telcel_formal["payload"]

    # 3-level explain present
    explain = telcel_formal["explain"]
    assert set(explain.keys()) == {"short", "detail", "method", "trace"}
    assert "Telcel" in explain["short"]
    assert explain["trace"][0]["tool"] == "formal_claim.build"

    # Markdown written under outbox/formal/
    md_path = Path(telcel_formal["payload"]["markdown_path"])
    assert md_path.exists()
    assert md_path.parent == Path("outbox") / "formal"
    content = md_path.read_text(encoding="utf-8")
    assert "Telcel" in content
    assert "$499.00 MXN" in content
    assert "UNE" in content
    assert "PROFECO" in content
    assert "Lucía Robles" in content
    assert "4821" in content
    assert "No constituye asesoría legal" in content

    # Also generated for avoidable_fee leaks, never for ghost_subscription
    eligible_ids = {
        leak.id
        for leak in result.report.leaks
        if leak.kind in (LeakKind.duplicate_charge, LeakKind.avoidable_fee)
    }
    assert {fc["leak_id"] for fc in result.formal_claims} == eligible_ids
    assert len(eligible_ids) >= 2

    # Primary Telcel action carries formal_claim payload without a recipient
    telcel_action = next(a for a in result.actions if a.leak_id == telcel_leak.id)
    assert telcel_action.payload["formal_claim"]["kind"] == "formal_claim"
    assert "to" not in telcel_action.payload["formal_claim"]

    # Coordinator decision event carries formal_claim metadata & explain, without PII
    telcel_event = next(
        e
        for e in bus.history(run_id)
        if e.agent == "coordinator"
        and e.type == "decision"
        and e.data.get("leak_id") == telcel_leak.id
    )
    assert telcel_event.data["formal_claim"]["kind"] == "formal_claim"
    assert telcel_event.data["formal_claim"]["explain"] == explain
    event_dump = json.dumps(telcel_event.data)
    assert "Lucía Robles" not in event_dump
    assert "4821" not in event_dump


@pytest.mark.asyncio
async def test_no_send_path_and_executor_rejects_sending_formal_claim(env):
    leak = _telcel_leak()
    payload = formal_claim.build_formal_claim(leak, _user(), write_file=True)
    assert payload["missing_fields"] == []
    assert "to" not in payload
    assert payload["sendable"] is False

    # Direct send guard raises ValueError
    with pytest.raises(ValueError, match="nunca se envían"):
        formal_claim.reject_send(payload)

    # Frozen ActionKind does not expose a sendable formal_claim action
    with pytest.raises(ValidationError):
        Action(
            id="act-formal-direct",
            leak_id=leak.id,
            kind="formal_claim",  # type: ignore[arg-type]
            status="proposed",
            rationale="Borrador formal",
            payload=payload,
            executed_at=None,
            result=None,
        )

    # Secondary formal_claim id is not confirmable in executor
    bus = EventBus()
    with pytest.raises(KeyError):
        await executor.confirm_and_execute(
            "act-telcel-formal",
            executor.make_token("act-telcel-formal"),
            bus=bus,
            store=storage,
        )

    # Even if someone forces the formal_claim payload into a claim_email Action
    # and attempts to confirm/send it, executor refuses to send (status="failed")
    # and writes zero .eml files to outbox/.
    forced = Action(
        id="act-formal-forced",
        leak_id=leak.id,
        kind=ActionKind.claim_email,
        status="proposed",
        rationale="Intento de envío de reclamo formal",
        payload=payload,
        executed_at=None,
        result=None,
    )
    storage.save_action("run-formal-reject", forced)
    outcome = await executor.confirm_and_execute(
        forced.id,
        executor.make_token(forced.id),
        bus=bus,
        store=storage,
    )
    assert outcome.status == "failed"
    assert outcome.result is not None and outcome.result["ok"] is False
    eml_files = list((env / "outbox").glob("*.eml"))
    assert eml_files == []
