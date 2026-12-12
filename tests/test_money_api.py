"""GET /v2/money/*: totals checked against an independent sum of the raw CSVs. No network."""
import csv
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from bond.api.v2 import schemas as s
from bond.core import storage
from bond.ingest.pipeline import load_files
from bond.leaks.report import detect_all
from tests.helpers import monthly

SYNTHETIC = Path(__file__).resolve().parents[1] / "data" / "synthetic"
CENT = Decimal("0.01")


@pytest.fixture(autouse=True)
def memory_db():
    storage.init_db("sqlite:///:memory:")
    yield
    storage.init_db("sqlite:///:memory:")


@pytest.fixture()
def client():
    from bond.api.app import create_app

    return TestClient(create_app())


@pytest.fixture()
def corpus():
    result = load_files(sorted(SYNTHETIC.glob("2026-*.csv")))
    storage.save_run("r1", status="done")
    storage.save_transactions("r1", result.transactions)
    storage.save_leaks("r1", detect_all(result.transactions))
    return result


def raw_rows():
    """(date, charge, credit) read straight from the CSV files, independent of the parser."""
    rows = []
    for path in sorted(SYNTHETIC.glob("2026-*.csv")):
        with path.open(encoding="utf-8", newline="") as handle:
            lines = list(csv.reader(handle))
        start = next(i for i, row in enumerate(lines) if row[:1] == ["Fecha"]) + 1
        for row in lines[start:]:
            if len(row) < 4 or not row[0].strip():
                continue
            day, month, year = row[0].split("/")
            money = lambda cell: Decimal(cell.replace(",", "")) if cell.strip() else Decimal("0")  # noqa: E731
            rows.append((date(int(year), int(month), int(day)), money(row[2]), money(row[3])))
    return rows


def expected_totals(months):
    charges = sum((c for d, c, _ in raw_rows() if f"{d:%Y-%m}" in months), Decimal("0"))
    credits = sum((a for d, _, a in raw_rows() if f"{d:%Y-%m}" in months), Decimal("0"))
    return charges.quantize(CENT), credits.quantize(CENT)


PERIODS = [
    ("month", "2026-11", {"2026-11"}),
    ("month", "2026-07", {"2026-07"}),
    ("quarter", "2026-Q3", {"2026-07", "2026-08", "2026-09"}),
    ("quarter", "2026-Q4", {"2026-10", "2026-11", "2026-12"}),
    ("year", "2026", {f"2026-{m:02d}" for m in range(1, 13)}),
]


@pytest.mark.parametrize("kind,ref,months", PERIODS)
def test_summary_totals_match_independent_sum(client, corpus, kind, ref, months):
    charges, credits = expected_totals(months)
    body = client.get(f"/v2/money/summary?period={kind}&ref={ref}").json()
    s.MoneySummary(**{k: v for k, v in body.items() if k != "tx_refs"})  # schema-valid
    assert body["expenses"] == f"{charges:.2f}"
    assert body["income"] == f"{credits:.2f}"
    assert Decimal(body["balance"]) == credits - charges
    # categories break down the expenses: amounts and shares add up
    assert sum(Decimal(c["amount"]) for c in body["by_category"]) == charges
    assert sum(c["share"] for c in body["by_category"]) == pytest.approx(1, abs=0.01)
    assert body["tx_refs"] and len(set(body["tx_refs"])) == len(body["tx_refs"])
    assert body["explain"]["short"] and body["explain"]["trace"]


def test_summary_defaults_to_latest_month_and_top_merchants(client, corpus):
    body = client.get("/v2/money/summary").json()
    assert body["period"] == {"kind": "month", "ref": "2026-11"}
    top = body["top_merchants"]
    assert 1 <= len(top) <= 5
    amounts = [Decimal(m["amount"]) for m in top]
    assert amounts == sorted(amounts, reverse=True)
    assert any(c["delta_pct"] is not None for c in body["by_category"])


def test_summary_errors(client, corpus):
    assert client.get("/v2/money/summary?period=month&ref=2026-13").status_code == 422
    assert client.get("/v2/money/summary?period=week").status_code == 422


def test_no_data(client):
    for path in ("summary", "trend", "upcoming", "forecast"):
        response = client.get(f"/v2/money/{path}")
        assert response.status_code == 404, path
        assert response.json()["error"]["code"] == "no_data"
    assert client.get("/v2/money/habits").json()["items"] == []
    assert client.get("/v2/money/sources").json()["items"] == []


def test_trend_has_six_months_and_forecast(client, corpus):
    body = client.get("/v2/money/trend?period=month&ref=2026-11").json()
    assert [p["period"] for p in body["points"]] == [f"2026-{m:02d}" for m in range(6, 12)]
    for point in body["points"]:
        charges, credits = expected_totals({point["period"]})
        assert point["expenses"] == f"{charges:.2f}" and point["income"] == f"{credits:.2f}"
    forecast = body["forecast"]
    assert forecast["period"] == "2026-12"
    assert Decimal(forecast["low"]) <= Decimal(forecast["forecast"]) <= Decimal(forecast["high"])
    assert body["tx_refs"] and body["explain"]["short"]


def test_trend_with_too_few_months_has_no_forecast(client):
    from tests.test_workspace import make_run

    make_run("r1", monthly("Canva", "Suscripciones", ["149.00"] * 2, start="2026-10-05"))
    body = client.get("/v2/money/trend").json()
    assert len(body["points"]) == 2 and body["forecast"] is None


def test_upcoming_within_window(client, corpus):
    body = client.get("/v2/money/upcoming?days=45").json()
    assert body["items"] and len(body["projected_balance"]) == 45
    dates = [i["date"] for i in body["items"]]
    assert dates == sorted(dates)
    assert all("2026-11-30" < d <= "2027-01-14" for d in dates)
    assert any(i["leak_id"] for i in body["items"])
    assert any(Decimal(i["amount"]) < 0 for i in body["items"])  # expected payroll
    assert "$0.00" in body["explain"]["detail"]
    assert client.get("/v2/money/upcoming?days=0").status_code == 422
    assert client.get("/v2/money/upcoming?days=121").status_code == 422


def test_forecast_balance_reports_lowest_day_and_zero_start(client, corpus):
    body = client.get("/v2/money/forecast?metric=balance").json()
    assert len(body["points"]) == 30 and body["metric"] == "balance"
    balances = {p["period"]: Decimal(p["forecast"]) for p in body["points"]}
    lowest = body["lowest"]
    assert Decimal(lowest["balance"]) == min(balances.values())
    assert balances[lowest["date"]] == Decimal(lowest["balance"])
    assert "$0.00" in body["explain"]["detail"]


def test_forecast_expenses_and_income(client, corpus):
    for metric in ("expenses", "income"):
        body = client.get(f"/v2/money/forecast?metric={metric}").json()
        actual = [p for p in body["points"] if p["actual"] is not None]
        ahead = [p for p in body["points"] if p["forecast"] is not None]
        assert len(actual) == 6 and len(ahead) == 3
        assert ahead[0]["period"] == "2026-12"
    total = sum(Decimal(p["actual"]) for p in client.get("/v2/money/forecast?metric=expenses").json()["points"] if p["actual"])
    assert total == expected_totals({f"2026-{m:02d}" for m in range(1, 13)})[0]
    assert client.get("/v2/money/forecast?metric=expenses&category=Súper").status_code == 200
    assert client.get("/v2/money/forecast?metric=nope").status_code == 422


def test_anomalies_habits_sources_are_schema_valid(client, corpus):
    anomalies = client.get("/v2/money/anomalies?period=year&ref=2026").json()
    s.AnomalyList(items=anomalies["items"])
    assert anomalies["tx_refs"] == [i["tx_id"] for i in anomalies["items"]]
    assert anomalies["explain"]["short"]
    habits = client.get("/v2/money/habits").json()
    s.HabitList(items=habits["items"])
    assert habits["explain"]["short"]
    sources = client.get("/v2/money/sources").json()
    s.SourceList(items=sources["items"], watch_dir=sources["watch_dir"], watching=sources["watching"])
    assert len(sources["items"]) == 1
    item = sources["items"][0]
    assert item["run_id"] == "r1" and item["transactions"] == len(corpus.transactions)
    assert item["status"] == "done" and item["origin"] == "upload"
    assert "2026-06.csv" in item["filename"]


def test_sources_watch_dir_state(client, monkeypatch, tmp_path):
    from bond.core import config

    watch = tmp_path / "bandeja"
    monkeypatch.setenv("BOND_WATCH_DIR", str(watch))
    config.reset_settings()
    try:
        assert client.get("/v2/money/sources").json()["watching"] is False
        watch.mkdir()
        assert client.get("/v2/money/sources").json()["watching"] is True
    finally:
        config.reset_settings()


def test_description_text_does_not_reach_explain(client, corpus):
    body = client.get("/v2/money/summary").json()
    text = str(body["explain"])
    for tx in corpus.transactions[:40]:
        assert tx.description not in text
