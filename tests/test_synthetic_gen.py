"""Contract of scripts/gen_synthetic.py (SPEC 5.11). No network."""
import csv
import json
import subprocess
import sys
from datetime import datetime
from decimal import Decimal
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "gen_synthetic.py"
COMMITTED = ROOT / "data" / "synthetic"
FILES = [f"2026-{month:02d}.csv" for month in range(6, 12)]


def run(out: Path) -> Path:
    subprocess.run([sys.executable, str(SCRIPT), "--out", str(out)], check=True, capture_output=True)
    return out


@pytest.fixture(scope="module")
def corpus(tmp_path_factory):
    return run(tmp_path_factory.mktemp("synthetic"))


@pytest.fixture(scope="module")
def expected(corpus):
    return json.loads((corpus / "expected.json").read_text(encoding="utf-8"))


def read_rows(path: Path) -> list[dict]:
    with path.open(encoding="utf-8", newline="") as handle:
        lines = list(csv.reader(handle))
    assert lines[3] == []
    assert lines[4] == ["Fecha", "Concepto", "Cargo", "Abono", "Saldo"]
    return [dict(zip(lines[4], line)) for line in lines[5:]]


def amount(text: str) -> Decimal:
    return Decimal(text.replace(",", "") or "0")


@pytest.fixture(scope="module")
def rows(corpus):
    return {name: read_rows(corpus / name) for name in FILES}


def test_six_files(corpus):
    assert sorted(p.name for p in corpus.glob("*.csv")) == FILES


def test_deterministic_and_matches_committed_corpus(corpus, tmp_path):
    again = run(tmp_path)
    for name in FILES + ["expected.json"]:
        assert (again / name).read_bytes() == (corpus / name).read_bytes(), name
        assert (COMMITTED / name).read_bytes() == (corpus / name).read_bytes(), name


def test_expected_keys_and_counts(expected, rows):
    assert {"transactions_per_file", "leaks", "pii"} <= set(expected)
    assert expected["transactions_per_file"] == {name: len(r) for name, r in rows.items()}
    assert expected["total_transactions"] == sum(map(len, rows.values()))
    for name, month in rows.items():
        assert expected["charges_per_file"][name] == f"{sum(amount(r['Cargo']) for r in month):.2f}"
        assert expected["credits_per_file"][name] == f"{sum(amount(r['Abono']) for r in month):.2f}"
    for leak in expected["leaks"]:
        assert {"kind", "merchant", "monthly", "annual"} <= set(leak)
    assert expected["pii"] == {"name": 3, "clabe": 1, "card": 1, "email": 1, "phone": 1, "rfc": 1}


def test_planted_leaks(expected):
    found = {(l["kind"], l["merchant"], l["monthly"], l["annual"]) for l in expected["leaks"]}
    assert found == {
        ("ghost_subscription", "Sports World", "1099.00", "13188.00"),
        ("ghost_subscription", "Disney+", "159.00", "1908.00"),
        ("ghost_subscription", "Canva", "149.00", "1788.00"),
        ("price_increase", "Spotify", "14.00", "168.00"),
        ("duplicate_charge", "Telcel", "499.00", "499.00"),
        ("avoidable_fee", "Comisión bancaria", "120.00", "1440.00"),
        ("avoidable_fee", "Comisión bancaria", "79.17", "950.00"),
    }


def test_row_format_and_running_balance(rows):
    balance = None
    for name in FILES:
        for row in rows[name]:
            day = datetime.strptime(row["Fecha"], "%d/%m/%Y")
            assert day.strftime("%Y-%m") == name[:7]
            assert bool(row["Cargo"]) != bool(row["Abono"])
            if balance is not None:
                assert amount(row["Saldo"]) == balance + amount(row["Abono"]) - amount(row["Cargo"])
            balance = amount(row["Saldo"])


def test_planted_patterns(rows):
    def charges(name, prefix):
        return [r["Cargo"] for r in rows[name] if r["Concepto"].startswith(prefix)]

    assert [charges(n, "SPOTIFY") for n in FILES] == [["115.00"]] * 3 + [["129.00"]] * 3
    assert [len(charges(n, "TELCEL")) for n in FILES] == [1, 1, 1, 1, 2, 1]
    assert [len(charges(n, "ANUALIDAD")) for n in FILES] == [0, 1, 0, 0, 0, 0]
    assert all(charges(n, "COMISION MANEJO") == ["120.00"] for n in FILES)
    assert all(charges(n, "SPORTS WORLD") == ["1,099.00"] for n in FILES)
    for name in FILES:
        assert sum(r["Concepto"] == "NOMINA QUINCENAL" for r in rows[name]) == 2
        variable = [r for r in rows[name]
                    if r["Concepto"] in {"WALMART SUPERCENTER", "SORIANA HIPER", "GASOLINERA PEMEX", "OXXO"}]
        assert 10 <= len(variable) <= 14


def test_pii_planted_exactly_once(expected, rows):
    concepts = [r["Concepto"] for month in rows.values() for r in month]
    for values in expected["pii_values"].values():
        for value in values:
            assert sum(value in c for c in concepts) == 1, value
