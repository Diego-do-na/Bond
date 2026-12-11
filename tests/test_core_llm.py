"""Contrato de core/llm.py: guardia anti-PII y modo dry determinista. Sin red."""
from types import SimpleNamespace

import anthropic
import httpx
import pytest


@pytest.fixture(autouse=True)
def dry_mode(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)  # un .env real no debe activar el modo live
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


def _block(**kw):
    return SimpleNamespace(**kw)


def _response(*content, stop_reason="end_turn"):
    usage = SimpleNamespace(input_tokens=10, output_tokens=5, cache_read_input_tokens=2, cache_creation_input_tokens=0)
    return SimpleNamespace(content=list(content), stop_reason=stop_reason, usage=usage)


@pytest.fixture
def live(monkeypatch):
    """Modo live con un cliente falso: `replies` se consume en orden; sin red."""
    from bond.core import config, llm
    state = SimpleNamespace(replies=[], requests=[])

    def create(**request):
        state.requests.append(request)
        reply = state.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return reply

    client = SimpleNamespace(messages=SimpleNamespace(create=create))
    monkeypatch.setattr(llm.anthropic, "Anthropic", lambda **kw: client)
    monkeypatch.setattr(llm.time, "sleep", lambda s: None)
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key")
    for name in ("BOND_LLM_MODEL", "BOND_LLM_MODEL_LIGHT", "BOND_LLM_MODEL_STANDARD", "BOND_LLM_MODEL_HEAVY"):
        monkeypatch.delenv(name, raising=False)
    config.reset_settings()
    return state


@pytest.mark.parametrize("text", ["CURP GOMA900101HDFRRL09", "rfc abc-900101-ab3"])
def test_guard_rejects_curp_and_rfc(text):
    from bond.core.llm import PIIGuardError, complete
    with pytest.raises(PIIGuardError):
        complete(text)
    with pytest.raises(PIIGuardError):
        complete("hola", system=text)


def test_guard_allows_amounts_dates_and_short_references():
    from bond.core.llm import complete
    text = "NETFLIX 299.00 2026-01-15 REF 123456 MXN"
    assert complete(text).text == text


def test_dry_schema_with_nested_refs_and_enums():
    from bond.core.llm import complete
    schema = {
        "type": "object",
        "$defs": {"row": {"type": "object", "properties": {"kind": {"enum": ["a", "b"]}}}},
        "properties": {"rows": {"type": "array", "items": {"$ref": "#/$defs/row"}}},
    }
    assert complete("hola", json_schema=schema).json == {"rows": [{"kind": "a"}], "stub": True}


def test_live_retries_uses_tier_model_and_records_usage(live):
    from bond.core.ledger import Ledger
    from bond.core.llm import complete
    error = anthropic.APIConnectionError(request=httpx.Request("POST", "http://test"))
    live.replies = [error, _response(_block(type="text", text='{"ok": true}'))]
    schema = {"type": "object", "properties": {"ok": {"type": "boolean"}}, "required": ["ok"]}
    Ledger.get().reset()
    r = complete("hola", json_schema=schema, tier="light", run_id="run-live", agent="auditor")
    assert r.json == {"ok": True}
    assert len(live.requests) == 2
    assert live.requests[-1]["model"] == "claude-haiku-5-5"
    assert live.requests[-1]["output_config"]["format"]["schema"]["additionalProperties"] is False
    assert Ledger.get().summary("run-live")["total_tokens"] == 17


def test_live_gives_up_after_three_retries(live):
    from bond.core.llm import LLMError, complete
    live.replies = [anthropic.APIConnectionError(request=httpx.Request("POST", "http://test"))] * 4
    with pytest.raises(LLMError):
        complete("hola")
    assert len(live.requests) == 4


def test_tool_loop_runs_tools_until_final_answer(live):
    from bond.core.llm import run_tool_loop

    def double(n: int) -> int:
        """Duplica."""
        return n * 2

    call = _block(type="tool_use", id="t1", name="double", input={"n": 4})
    live.replies = [_response(call, stop_reason="tool_use"), _response(_block(type="text", text="8"))]
    steps = []
    r = run_tool_loop("duplica 4", {"double": double}, on_step=steps.append)
    assert (r.text, r.stop_reason) == ("8", "end_turn")
    assert [s["type"] for s in steps] == ["tool_call", "tool_result", "final"]
    assert live.requests[0]["tools"][0]["input_schema"]["properties"] == {"n": {"type": "integer"}}
    assert live.requests[1]["messages"][1]["content"] == [call]
    assert live.requests[1]["messages"][2]["content"][0]["content"] == "8"
    assert r.usage["input_tokens"] == 20


def test_tool_loop_guards_tool_results(live):
    from bond.core.llm import PIIGuardError, run_tool_loop
    call = _block(type="tool_use", id="t1", name="leak", input={})
    live.replies = [_response(call, stop_reason="tool_use")]
    with pytest.raises(PIIGuardError):
        run_tool_loop("hola", {"leak": lambda: "maria@example.com"})
    assert len(live.requests) == 1


def test_tool_loop_stops_at_max_steps(live):
    from bond.core.llm import run_tool_loop
    ran = []
    call = _block(type="tool_use", id="t1", name="ping", input={})
    live.replies = [_response(call, stop_reason="tool_use")]
    r = run_tool_loop("hola", {"ping": lambda: ran.append(1)}, max_steps=1)
    assert r.stop_reason == "max_steps"
    assert ran == []
