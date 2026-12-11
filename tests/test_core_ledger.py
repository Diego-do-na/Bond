"""Contrato de core/ledger.py: suma por agente, costo > 0, run desconocido en ceros."""
import json

import pytest


@pytest.fixture(autouse=True)
def clean_ledger():
    from bond.core.ledger import Ledger

    Ledger.get().reset()
    yield
    Ledger.get().reset()


def test_two_records_add_up_per_agent():
    from bond.core.ledger import Ledger

    led = Ledger.get()
    led.record("run-a", "auditor", "claude-sonnet-5-5", 1000, 200)
    led.record("run-a", "auditor", "claude-sonnet-5-5", 500, 100, cached_tokens=300)

    s = led.summary("run-a")
    agent = s["by_agent"]["auditor"]
    assert agent["calls"] == 2
    assert agent["input_tokens"] == 1500
    assert agent["output_tokens"] == 300
    assert agent["cached_tokens"] == 300
    assert agent["total_tokens"] == 2100
    assert s["total_tokens"] == 2100


def test_agents_are_separated_and_totals_sum():
    from bond.core.ledger import Ledger

    led = Ledger.get()
    led.record("run-b", "coordinator", "claude-haiku-5-5", 100, 50)
    led.record("run-b", "negotiator", "claude-opus-5-5", 200, 80)

    s = led.summary("run-b")
    assert set(s["by_agent"]) == {"coordinator", "negotiator"}
    assert s["by_agent"]["coordinator"]["total_tokens"] == 150
    assert s["by_agent"]["negotiator"]["total_tokens"] == 280
    assert s["total_tokens"] == 430


def test_cost_is_positive_for_priced_model():
    from bond.core.ledger import Ledger

    led = Ledger.get()
    led.record("run-cost", "builder", "claude-sonnet-5-5", 10_000, 2_000)
    s = led.summary("run-cost")
    assert s["estimated_usd"] > 0
    assert s["by_agent"]["builder"]["estimated_usd"] > 0
    assert s["estimated_usd"] == s["by_agent"]["builder"]["estimated_usd"]


def test_unknown_run_is_all_zeros():
    from bond.core.ledger import Ledger

    s = Ledger.get().summary("run-does-not-exist")
    assert s == {"by_agent": {}, "total_tokens": 0, "estimated_usd": 0.0}


def test_singleton_same_instance_from_both_forms():
    from bond.core.ledger import Ledger

    assert Ledger() is Ledger.get()


def test_to_json_contains_run_id_and_summary():
    from bond.core.ledger import Ledger

    led = Ledger.get()
    led.record("run-json", "privacy", "qwen3.5:9b", 40, 10)
    data = json.loads(led.to_json("run-json"))
    assert data["run_id"] == "run-json"
    assert data["by_agent"]["privacy"]["total_tokens"] == 50
    assert data["total_tokens"] == 50
    assert data["estimated_usd"] == 0.0  # local model: no cloud cost


def test_negative_tokens_rejected():
    from bond.core.ledger import Ledger

    with pytest.raises(ValueError):
        Ledger.get().record("run-neg", "auditor", "claude-sonnet-5-5", -1, 0)
