"""Contrato de core/llm.py: guardia anti-PII y modo dry determinista. Sin red."""
import pytest


@pytest.fixture(autouse=True)
def dry_mode(monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    from bond.core import config
    config.reset_settings()
    yield
    config.reset_settings()


def test_guard_rejects_long_digit_runs_and_emails():
    from bond.core.llm import PIIGuardError, complete
    with pytest.raises(PIIGuardError):
        complete("SPEI A CLABE 012180001234567897")
    with pytest.raises(PIIGuardError):
        complete("escribe a maria@example.com")
    with pytest.raises(PIIGuardError):
        complete("RFC GORM900101AB3 del cliente")


def test_guard_bypassed_only_with_flag():
    from bond.core.llm import complete
    r = complete("ya tachado [CLABE] 012180001234567897", already_redacted=True)
    assert r is not None


def test_dry_with_json_schema_returns_object_marked_stub():
    from bond.core.llm import complete
    schema = {"type": "object", "properties": {"replaceable": {"type": "boolean"}, "family": {"type": "string"}},
              "required": ["replaceable", "family"]}
    r = complete("¿se puede reemplazar Alegra?", json_schema=schema, already_redacted=True)
    assert isinstance(r.json, dict)
    assert "replaceable" in r.json and "family" in r.json
    assert r.json.get("stub") is True


def test_dry_without_schema_returns_text_and_zero_tool_calls():
    from bond.core.llm import complete
    r = complete("hola", tools=[{"name": "detect_leaks", "description": "x", "input_schema": {"type": "object"}}],
                 already_redacted=True)
    assert r.tool_calls == []
    assert isinstance(r.text, str)


def test_usage_recorded_in_ledger():
    from bond.core.ledger import Ledger
    from bond.core.llm import complete
    complete("hola", already_redacted=True, run_id="run-llm-test", agent="auditor")
    s = Ledger.get().summary("run-llm-test") if hasattr(Ledger, "get") else Ledger().summary("run-llm-test")
    assert "by_agent" in s and "total_tokens" in s
