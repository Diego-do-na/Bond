"""v2 plants of scripts/gen_synthetic.py (docs/spec-v2.md section 7). No network."""
import calendar
import csv
import json
import subprocess
import sys
from decimal import Decimal
from pathlib import Path

import pytest

from bond.ingest.merchants import classify

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "gen_synthetic.py"
COMMITTED = ROOT / "data" / "synthetic"
FILES = [f"2026-{month:02d}.csv" for month in range(6, 12)]


def run(out: Path) -> Path:
    subprocess.run([sys.executable, str(SCRIPT), "--out", str(out)], check=True, capture_output=True)
    return out


@pytest.fixture(scope="module")
def corpus(tmp_path_factory):
    return run(tmp_path_factory.mktemp("synthetic_v2"))


@pytest.fixture(scope="module")
def v2(corpus):
    return json.loads((corpus / "expected.json").read_text(encoding="utf-8"))["expected_v2"]


def amount(text: str) -> Decimal:
    return Decimal(text.replace(",", "") or "0")


@pytest.fixture(scope="module")
def rows(corpus):
    out = {}
    for name in FILES:
        with (corpus / name).open(encoding="utf-8", newline="") as handle:
            lines = list(csv.reader(handle))
        out[name] = [dict(zip(lines[4], line)) for line in lines[5:]]
    return out


def find(rows, prefix):
    """(file, row) of every row whose concept starts with `prefix`."""
    return [(name, r) for name, month in rows.items() for r in month if r["Concepto"].startswith(prefix)]


def test_deterministic_and_committed(corpus, tmp_path):
    again = run(tmp_path)
    for name in FILES + ["expected.json"]:
        assert (again / name).read_bytes() == (corpus / name).read_bytes(), name
        assert (COMMITTED / name).read_bytes() == (corpus / name).read_bytes(), name


def test_v1_leaks_untouched(corpus):
    expected = json.loads((corpus / "expected.json").read_text(encoding="utf-8"))
    assert {(l["kind"], l["merchant"], l["monthly"]) for l in expected["leaks"]} == {
        ("ghost_subscription", "Sports World", "1099.00"),
        ("ghost_subscription", "Disney+", "159.00"),
        ("ghost_subscription", "Canva", "149.00"),
        ("price_increase", "Spotify", "14.00"),
        ("duplicate_charge", "Telcel", "499.00"),
        ("avoidable_fee", "Comisión bancaria", "120.00"),
        ("avoidable_fee", "Comisión bancaria", "79.17"),
    }


def test_alegra_monthly_and_replaceable(rows, v2):
    alegra = find(rows, "ALEGRA")
    assert [r["Cargo"] for _, r in alegra] == ["699.00"] * 6
    assert classify("ALEGRA SUSCRIPCION") == ("Alegra", "software")
    leak = next(l for l in v2["leaks"] if l["merchant"] == "Alegra")
    assert (leak["kind"], leak["monthly"], leak["annual"], leak["replaceable_family"]) == (
        "ghost_subscription", "699.00", "8388.00", "cotizaciones")


def test_duolingo_trial_then_monthly(rows, v2):
    charges = [r["Cargo"] for _, r in find(rows, "DUOLINGO PLUS")]
    assert charges == ["1.00"] + ["229.00"] * 6
    leak = next(l for l in v2["leaks"] if l["kind"] == "free_trial_converted")
    assert (leak["trial_date"], leak["converted_date"]) == ("2026-06-09", "2026-06-23")
    assert leak["monthly"] == "229.00"


def test_aws_usd_with_same_day_fee(rows, v2):
    aws = find(rows, "AWS EMEA USD 12.40")
    fees = find(rows, "COMISION POR CONVERSION DIVISAS")
    assert len(aws) == len(fees) == 3
    for (aws_file, aws_row), (fee_file, fee_row) in zip(aws, fees):
        assert aws_file == fee_file and aws_row["Fecha"] == fee_row["Fecha"]
        assert fee_row["Cargo"] == "8.90"
    leak = next(l for l in v2["leaks"] if l["kind"] == "fx_fee")
    assert (leak["merchant"], leak["fee_each"], leak["occurrences"]) == ("AWS", "8.90", 3)
    assert classify("AWS EMEA USD 12.40") == ("AWS", "software")


def test_duplicate_music(rows, v2):
    assert len(find(rows, "SPOTIFY")) == len(find(rows, "APPLE MUSIC")) == 6
    assert {r["Cargo"] for _, r in find(rows, "APPLE MUSIC")} == {"129.00"}
    assert classify("APPLE MUSIC") == ("Apple Music", "streaming")
    leak = next(l for l in v2["leaks"] if l["kind"] == "overlapping_service")
    assert leak["overlaps_with"] == ["Spotify", "Apple Music"]


def test_payroll_and_freelance_income(rows, v2):
    for name, month in rows.items():
        payroll = [r for r in month if r["Concepto"] == "NOMINA ACME SA"]
        assert len(payroll) == 2 and {r["Abono"] for r in payroll} == {"18,500.00"}
        assert [r["Fecha"][:2] for r in payroll] == ["15", str(calendar.monthrange(2026, int(name[5:7]))[1])]
        credits = sum(amount(r["Abono"]) for r in month)
        assert v2["income_per_month"][name[:7]]["total_credits"] == f"{credits:.2f}"
    freelance = find(rows, "SPEI RECIBIDO CLIENTE")
    assert len(freelance) == 2
    assert [r["Abono"] for _, r in freelance] == ["8,500.00", "12,300.00"]
    assert [f["amount"] for f in v2["freelance"]] == ["8500.00", "12300.00"]
    assert classify("SPEI RECIBIDO CLIENTE") == ("SPEI recibido", "income")
    assert classify("NOMINA ACME SA") == ("Nómina", "payroll")


def test_cfe_anomaly(rows, v2):
    bills = [amount(r["Cargo"]) for _, r in find(rows, "CFE SUMINISTRADOR")]
    assert bills == [Decimal("478.20"), Decimal("484.70"), Decimal("1350.00")]
    anomaly = v2["anomaly"]
    assert (anomaly["merchant"], anomaly["amount"], anomaly["date"]) == ("CFE", "1350.00", "2026-11-18")
    assert anomaly["typical"] == "481.45"


def test_variable_categories_have_body(rows):
    categories = {}
    for month in rows.values():
        for r in month:
            if r["Cargo"]:
                category = classify(r["Concepto"])[1]
                categories[category] = categories.get(category, 0) + 1
    for category in ("food", "groceries", "transport", "health", "fuel"):
        assert categories.get(category, 0) >= 12, category


def test_v2_expected_leaks_are_present_in_data(rows, v2):
    merchants = {l["merchant"] for l in v2["leaks"]}
    assert merchants == {"Alegra", "Duolingo", "AWS", "Apple Music"}
    seen = {classify(r["Concepto"])[0] for month in rows.values() for r in month}
    assert merchants <= seen
