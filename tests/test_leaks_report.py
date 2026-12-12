"""Tests for ``bond.leaks.report`` over the synthetic corpus and edge cases."""

from __future__ import annotations

import hashlib
import json
import re
from collections import Counter
from decimal import Decimal
from pathlib import Path

import pytest

from bond.core.models import LeakKind
from bond.ingest.pipeline import load_files
from bond.leaks.report import build_report, detect_all
from bond.privacy.pipeline import redact_transactions

SYNTHETIC_DIR = Path("data/synthetic")
EXPECTED_PATH = SYNTHETIC_DIR / "expected.json"
HEX12 = re.compile(r"^[0-9a-f]{12}$")


def _load_redacted_synthetic():
    csv_paths = sorted(SYNTHETIC_DIR.glob("*.csv"))
    ingest = load_files(csv_paths)
    assert ingest.errors == []
    privacy = redact_transactions(ingest.transactions, use_llm=False)
    return privacy.transactions


def _expected_key(kind: str, merchant: str) -> tuple[str, str]:
    """Normalize fee merchant labels ('Comisión bancaria: ...') to expected.json."""
    if kind == LeakKind.avoidable_fee.value and merchant.startswith("Comisión bancaria"):
        return (kind, "Comisión bancaria")
    return (kind, merchant)


@pytest.mark.skipif(not EXPECTED_PATH.exists(), reason="corpus sintético no generado")
def test_synthetic_corpus_matches_expected_exactly():
    expected = json.loads(EXPECTED_PATH.read_text(encoding="utf-8"))
    txs = _load_redacted_synthetic()

    report = build_report("run-synthetic", txs)

    assert report.run_id == "run-synthetic"
    assert report.transactions_count == expected["total_transactions"]
    assert report.period_start == min(tx.date for tx in txs)
    assert report.period_end == max(tx.date for tx in txs)

    # build_report runs only the v1 rules: from the v2 plants it sees the v1 kinds
    # (new ghost subscriptions) and the FX commission as a generic fee (v1_rules_only).
    v1_kinds = {"ghost_subscription", "price_increase", "duplicate_charge", "avoidable_fee"}
    v2 = expected.get("expected_v2", {})
    v2_seen_by_v1 = [
        item for item in v2.get("leaks", []) + v2.get("rule_candidates", [])
        if item["kind"] in v1_kinds
    ] + v2.get("v1_rules_only", [])
    expected_entries = expected["leaks"] + expected.get("rule_candidates", []) + v2_seen_by_v1
    expected_counts = Counter((item["kind"], item["merchant"]) for item in expected_entries)
    detected_counts = Counter(_expected_key(leak.kind.value, leak.merchant) for leak in report.leaks)

    assert detected_counts == expected_counts

    fee_types = {
        leak.details["fee_type"]
        for leak in report.leaks
        if leak.kind == LeakKind.avoidable_fee
    }
    expected_fee_types = {"anualidad", "manejo_de_cuenta"} | {
        item["fee_type"] for item in v2.get("v1_rules_only", []) if "fee_type" in item
    }
    assert fee_types == expected_fee_types


@pytest.mark.skipif(not EXPECTED_PATH.exists(), reason="corpus sintético no generado")
def test_synthetic_ranking_totals_and_double_counting():
    txs = _load_redacted_synthetic()
    report = build_report("run-totals", txs)

    # Ranked by annual_amount desc, then confidence desc.
    keys = [(-leak.annual_amount, -leak.confidence) for leak in report.leaks]
    assert keys == sorted(keys)

    # Spotify has both ghost_subscription and price_increase: price_increase is superseded.
    spotify_ghost = next(
        leak for leak in report.leaks
        if leak.kind == LeakKind.ghost_subscription and leak.merchant == "Spotify"
    )
    spotify_pi = next(
        leak for leak in report.leaks
        if leak.kind == LeakKind.price_increase and leak.merchant == "Spotify"
    )
    assert spotify_pi.details.get("superseded_by") == spotify_ghost.id

    counted = [leak for leak in report.leaks if "superseded_by" not in leak.details]
    assert report.total_monthly == sum((leak.monthly_amount for leak in counted), Decimal("0.00"))
    assert report.total_annual == sum((leak.annual_amount for leak in counted), Decimal("0.00"))


@pytest.mark.skipif(not EXPECTED_PATH.exists(), reason="corpus sintético no generado")
def test_leak_ids_are_12_char_sha1_and_stable_across_runs():
    txs = _load_redacted_synthetic()

    report_a = build_report("run-a", txs)
    report_b = build_report("run-b", list(reversed(txs)))

    ids_a = [leak.id for leak in report_a.leaks]
    ids_b = [leak.id for leak in report_b.leaks]

    assert ids_a == ids_b
    assert len(ids_a) == len(set(ids_a))
    assert all(HEX12.match(leak_id) for leak_id in ids_a)

    # Spot-check formula sha1("kind|merchant|since")[:12] on Spotify price increase.
    spotify_pi = next(
        leak for leak in report_a.leaks
        if leak.kind == LeakKind.price_increase and leak.merchant == "Spotify"
    )
    expected_id = hashlib.sha1(
        f"price_increase|Spotify|{spotify_pi.details['since']}".encode("utf-8")
    ).hexdigest()[:12]
    assert spotify_pi.id == expected_id


@pytest.mark.skipif(not EXPECTED_PATH.exists(), reason="corpus sintético no generado")
def test_detect_all_matches_build_report_leaks():
    txs = _load_redacted_synthetic()
    leaks = detect_all(txs)
    report = build_report("run-agent", txs)

    assert {leak.id for leak in leaks} == {leak.id for leak in report.leaks}
    assert all(HEX12.match(leak.id) for leak in leaks)


def test_empty_transactions_returns_zero_report():
    assert detect_all([]) == []

    report = build_report("run-empty", [])
    assert report.run_id == "run-empty"
    assert report.leaks == []
    assert report.total_monthly == Decimal("0.00")
    assert report.total_annual == Decimal("0.00")
    assert report.transactions_count == 0
    assert report.period_start == report.period_end
