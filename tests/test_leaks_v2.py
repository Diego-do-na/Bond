"""v2 leak detectors over data/synthetic (expected_v2) and edge cases. No network."""

from __future__ import annotations

import json
from decimal import Decimal
from pathlib import Path

import pytest

from bond.agents.auditor import _supersede_by_ghost, detect_with_v2
from bond.core.models import LeakKind
from bond.ingest.pipeline import load_files
from bond.leaks.fx_fees import detect_fx_fees
from bond.leaks.overlap import detect_overlaps
from bond.leaks.recurrence import find_recurring
from bond.leaks.savings import compute_totals
from bond.leaks.trials import detect_free_trials
from bond.privacy.pipeline import redact_transactions
from tests.helpers import monthly, tx

SYNTHETIC = Path(__file__).resolve().parents[1] / "data" / "synthetic"
V2_KINDS = {LeakKind.free_trial_converted, LeakKind.fx_fee, LeakKind.overlapping_service}


@pytest.fixture(scope="module")
def txs():
    ingest = load_files(sorted(SYNTHETIC.glob("*.csv")))
    assert ingest.errors == []
    return redact_transactions(ingest.transactions, use_llm=False).transactions


@pytest.fixture(scope="module")
def expected():
    return json.loads((SYNTHETIC / "expected.json").read_text(encoding="utf-8"))["expected_v2"]


def _by_kind(leaks, kind):
    return [leak for leak in leaks if leak.kind == kind]


def test_synthetic_detects_exactly_the_three_v2_cases(txs, expected):
    leaks = [leak for leak in detect_with_v2(txs) if leak.kind in V2_KINDS]
    want = {(e["kind"], e["merchant"], e["monthly"], e["annual"]) for e in expected["leaks"] if e["kind"] in {k.value for k in V2_KINDS}}
    got = {(l.kind.value, l.merchant, str(l.monthly_amount), str(l.annual_amount)) for l in leaks}
    assert got == want
    assert len(leaks) == 3


def test_synthetic_trial_details(txs):
    [leak] = detect_free_trials(txs)
    assert leak.confidence == 0.85
    assert leak.details["trial_date"] == "2026-06-09"
    assert leak.details["converted_date"] == "2026-06-23"
    assert leak.details["trial_amount"] == "1.00"
    assert len(leak.evidence) >= 2


def test_synthetic_fx_details(txs):
    [leak] = detect_fx_fees(txs)
    assert leak.confidence == 0.8
    assert leak.details["fee_each"] == "8.90"
    assert leak.details["occurrences"] == 3
    assert leak.details["dates"] == ["2026-09-12", "2026-10-12", "2026-11-12"]
    assert len(leak.evidence) == 6


def test_synthetic_fx_line_is_not_also_a_v1_fee(txs):
    leaks = detect_with_v2(txs)
    assert not [l for l in _by_kind(leaks, LeakKind.avoidable_fee) if l.details.get("fee_type") == "comision"]


def test_synthetic_overlap_details(txs):
    [leak] = detect_overlaps(find_recurring(txs))
    assert leak.confidence == 0.75
    assert leak.details["category"] == "music"
    assert sorted(leak.details["overlaps_with"]) == ["Apple Music", "Spotify"]


def test_overlap_not_counted_when_ghost(txs):
    leaks = detect_with_v2(txs)
    totals = _supersede_by_ghost(leaks, compute_totals(leaks))
    ghost_ids = {l.id for l in leaks if l.kind == LeakKind.ghost_subscription}
    for leak in leaks:
        if leak.kind in (LeakKind.overlapping_service, LeakKind.free_trial_converted):
            assert leak.details["superseded_by"] in ghost_ids
    counted = [l for l in leaks if "superseded_by" not in l.details]
    assert totals.annual == sum((l.annual_amount for l in counted), Decimal("0.00"))
    assert LeakKind.overlapping_service.value not in totals.by_kind


def test_trial_needs_conversion_window():
    base = [tx("2026-06-01", "1.00", "DUOLINGO", "Duolingo", "software")]
    too_soon = [*base, tx("2026-06-05", "229.00", "DUOLINGO", "Duolingo", "software")]
    too_late = [*base, tx("2026-07-10", "229.00", "DUOLINGO", "Duolingo", "software")]
    ok = [*base, tx("2026-06-07", "229.00", "DUOLINGO", "Duolingo", "software")]
    assert detect_free_trials(too_soon) == []
    assert detect_free_trials(too_late) == []
    assert len(detect_free_trials(ok)) == 1


def test_trial_ignores_non_optional_and_big_first_charge():
    groceries = [tx("2026-06-01", "5.00", "OXXO", "Oxxo", "groceries"), tx("2026-06-10", "300.00", "OXXO", "Oxxo", "groceries")]
    assert detect_free_trials(groceries) == []
    big = [tx("2026-06-01", "50.00", "X", "Canva", "software"), tx("2026-06-10", "229.00", "X", "Canva", "software")]
    assert detect_free_trials(big) == []


def test_fx_fee_without_usd_charge_uses_fallback_and_usd_without_fee_is_ignored():
    only_fee = [tx("2026-06-12", "9.00", "COMISION POR CONVERSION DIVISAS", None, None)]
    [leak] = detect_fx_fees(only_fee)
    assert leak.merchant == "Comisión por conversión de divisas"
    assert leak.monthly_amount == Decimal("9.00")
    assert detect_fx_fees([tx("2026-06-12", "200.00", "AWS EMEA USD 12.40", "AWS", "software")]) == []


def test_overlap_needs_two_active_and_video_catalogs_do_not_overlap():
    one = monthly("Spotify", "streaming", ["129.00"] * 4)
    assert detect_overlaps(find_recurring(one)) == []
    video = [
        *monthly("Netflix", "streaming", ["219.00"] * 4),
        *monthly("Disney+", "streaming", ["159.00"] * 4),
        *monthly("HBO Max", "streaming", ["149.00"] * 4),
    ]
    assert detect_overlaps(find_recurring(video)) == []


def test_overlap_picks_cheapest():
    both = [
        *monthly("Spotify", "streaming", ["129.00"] * 4),
        *monthly("Deezer", "streaming", ["99.00"] * 4),
    ]
    [leak] = detect_overlaps(find_recurring(both))
    assert leak.merchant == "Deezer"
    assert leak.annual_amount == Decimal("1188.00")
