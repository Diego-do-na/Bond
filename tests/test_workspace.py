"""Workspace (union of done runs, periods) and GET /v2/overview. No network."""
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from bond.api.v2.schemas import Overview, Period
from bond.core import storage
from bond.core.models import Leak, LeakKind
from bond.ingest.pipeline import load_files
from bond.leaks.report import detect_all
from bond.product import workspace as ws
from bond.product.tables import LeakStateRow
from tests.helpers import monthly, tx

SYNTHETIC = Path(__file__).resolve().parents[1] / "data" / "synthetic"
T0 = datetime(2026, 12, 1, tzinfo=timezone.utc)


@pytest.fixture(autouse=True)
def memory_db():
    storage.init_db("sqlite:///:memory:")
    yield
    storage.init_db("sqlite:///:memory:")


def make_run(run_id, txs, leaks=(), status="done", minutes=0):
    storage.save_run(run_id, status=status)
    with storage._transaction() as session:
        session.get(storage.Run, run_id).created_at = T0 + timedelta(minutes=minutes)
    storage.save_transactions(run_id, list(txs))
    storage.save_leaks(run_id, list(leaks))


def set_status(leak_id, status):
    with storage._transaction() as session:
        session.add(LeakStateRow(leak_id=leak_id, status=status))


def leak(leak_id, merchant, annual, kind=LeakKind.ghost_subscription):
    annual = Decimal(annual)
    return Leak(id=leak_id, kind=kind, merchant=merchant, monthly_amount=(annual / 12).quantize(Decimal("0.01")),
                annual_amount=annual, confidence=0.9, evidence=[], summary="x", details={})


def P(kind, ref):
    return Period(kind=kind, ref=ref)


# --- deduplication -------------------------------------------------------------


def test_transactions_dedupe_across_overlapping_runs_and_skip_not_done():
    a, b, c = tx("2026-10-01", 10, "A"), tx("2026-10-15", 20, "B"), tx("2026-11-02", 30, "C")
    make_run("r1", [a, b], minutes=0)
    make_run("r2", [b, c], minutes=1)  # b overlaps
    make_run("r3", [tx("2026-11-09", 99, "D")], status="failed", minutes=2)
    assert [t.id for t in ws.transactions()] == [a.id, b.id, c.id]
    assert [t.id for t in ws.transactions(P("month", "2026-11"))] == [c.id]


def test_empty_workspace():
    assert ws.transactions() == []
    assert ws.latest_date() is None
    with pytest.raises(ws.NoData):
        ws.parse_period("month")


def test_leaks_latest_run_per_kind_and_merchant_with_state():
    make_run("r1", [], [leak("old", "Netflix", "1000.00"), leak("keep", "Gym", "500.00")], minutes=0)
    make_run("r2", [], [leak("new", "Netflix", "1200.00")], minutes=1)
    set_status("new", "sent")
    found = {lk.id: st for lk, st in ws.leaks()}
    assert found == {"new": "sent", "keep": "detected"}


# --- periods -------------------------------------------------------------------


@pytest.mark.parametrize(
    "period, bounds",
    [
        (P("month", "2026-02"), (date(2026, 2, 1), date(2026, 2, 28))),
        (P("month", "2028-02"), (date(2028, 2, 1), date(2028, 2, 29))),
        (P("month", "2026-12"), (date(2026, 12, 1), date(2026, 12, 31))),
        (P("quarter", "2026-Q1"), (date(2026, 1, 1), date(2026, 3, 31))),
        (P("quarter", "2026-Q4"), (date(2026, 10, 1), date(2026, 12, 31))),
        (P("year", "2026"), (date(2026, 1, 1), date(2026, 12, 31))),
    ],
)
def test_period_bounds(period, bounds):
    assert ws.period_bounds(period) == bounds


@pytest.mark.parametrize(
    "period, expected",
    [
        (P("month", "2026-01"), P("month", "2025-12")),
        (P("month", "2026-11"), P("month", "2026-10")),
        (P("quarter", "2026-Q1"), P("quarter", "2025-Q4")),
        (P("quarter", "2026-Q4"), P("quarter", "2026-Q3")),
        (P("year", "2026"), P("year", "2025")),
    ],
)
def test_previous_period(period, expected):
    assert ws.previous_period(period) == expected


def test_parse_period_default_is_period_of_latest_transaction():
    make_run("r1", [tx("2026-11-03", 1, "A"), tx("2027-01-02", 2, "B")])
    assert ws.parse_period("month") == P("month", "2027-01")
    assert ws.parse_period(None) == P("month", "2027-01")
    assert ws.parse_period("quarter") == P("quarter", "2027-Q1")
    assert ws.parse_period("year") == P("year", "2027")
    assert ws.parse_period("quarter", "2026-Q4") == P("quarter", "2026-Q4")
    assert ws.previous_period(ws.parse_period("quarter")) == P("quarter", "2026-Q4")


@pytest.mark.parametrize("kind, ref", [("month", "2026-13"), ("quarter", "2026-Q5"), ("year", "26"), ("week", "x")])
def test_parse_period_invalid(kind, ref):
    with pytest.raises(ValueError):
        ws.parse_period(kind, ref)


def test_transactions_across_year_boundary():
    dec, jan = tx("2026-12-31", 5, "A"), tx("2027-01-01", 6, "B")
    make_run("r1", [dec, jan])
    assert [t.id for t in ws.transactions(P("quarter", "2026-Q4"))] == [dec.id]
    assert [t.id for t in ws.transactions(P("quarter", "2027-Q1"))] == [jan.id]
    assert [t.id for t in ws.transactions(P("year", "2026"))] == [dec.id]


# --- overview ------------------------------------------------------------------


def test_overview_figures_and_next_avoidable():
    series = monthly("Canva", "Suscripciones", ["149.00"] * 4, start="2026-08-14")
    make_run("r1", series, [
        leak("a", "Canva", "1788.00"),
        leak("b", "Gym", "1200.00"),
        leak("c", "Cable", "600.00"),
        leak("d", "Seguro", "300.00"),
        leak("e", "Adobe", "100.00"),
    ])
    for leak_id, st in (("b", "proposed"), ("c", "resolved_verified"), ("d", "ignored"), ("e", "sent")):
        set_status(leak_id, st)
    out = ws.overview(P("month", "2026-11"), today=date(2026, 12, 11))
    assert out["detected_annual"] == Decimal("3688.00")  # ignored excluded
    assert out["detected_monthly"] == Decimal("307.33")
    assert out["confirmed_annual"] == Decimal("700.00")  # sent + resolved_verified
    assert out["achieved_annual"] == Decimal("600.00")
    assert out["leaks_open"] == 3  # detected, proposed, sent
    assert out["actions_pending"] == 1
    assert out["next_avoidable"] == {
        "merchant": "Canva", "amount": Decimal("149.00"), "date": date(2026, 12, 14), "leak_id": "a",
    }


def test_overview_without_leaks():
    out = ws.overview(P("month", "2026-11"), today=date(2026, 12, 11))
    assert out["detected_annual"] == Decimal("0.00")
    assert out["next_avoidable"] is None and out["leaks_open"] == 0


def test_overview_over_synthetic_corpus():
    result = load_files(sorted(SYNTHETIC.glob("2026-*.csv")))
    make_run("r1", result.transactions, detect_all(result.transactions))
    assert ws.latest_date().year == 2026
    period = ws.parse_period("month")
    assert period.ref == "2026-11"
    out = ws.overview(period, today=date(2026, 12, 11))
    model = Overview(**out)  # schema-valid, Money with 2 decimals
    assert model.detected_annual > 0 and model.leaks_open > 0
    assert model.achieved_annual == Decimal("0.00")
    assert model.next_avoidable is not None and model.next_avoidable.date >= date(2026, 12, 11)


def test_overview_endpoint(monkeypatch):
    from bond.api.app import create_app

    # in-memory sqlite is per-connection: share one connection across request threads
    make_run("r1", monthly("Canva", "Suscripciones", ["149.00"] * 4, start="2026-08-14"), [leak("a", "Canva", "1788.00")])
    client = TestClient(create_app())
    body = client.get("/v2/overview").json()
    assert body["period"] == {"kind": "month", "ref": "2026-11"}
    assert body["detected_annual"] == "1788.00"
    assert client.get("/v2/overview?period=quarter&ref=2026-Q4").json()["period"]["ref"] == "2026-Q4"
    assert client.get("/v2/overview?period=month&ref=2026-13").status_code == 422
    assert client.get("/v2/overview?period=week").status_code == 422


def test_overview_endpoint_no_data():
    from bond.api.app import create_app

    response = TestClient(create_app()).get("/v2/overview")
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "no_data"
