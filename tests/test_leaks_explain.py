from decimal import Decimal

import bond.leaks.explain as explain_module
from bond.core.models import Leak, LeakKind
from bond.leaks.explain import explain


def make_leak(**details):
    return Leak(
        id="leak-id",
        kind=LeakKind.duplicate_charge,
        merchant="Comercio de prueba",
        monthly_amount=Decimal("125.00"),
        annual_amount=Decimal("125.00"),
        confidence=0.8,
        evidence=["transaction-id"],
        summary="Cobro doble de Comercio de prueba",
        details=details,
    )


def test_dry_returns_leak_summary(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)

    leak = make_leak()

    assert explain(leak, run_id="run-test") == leak.summary


def test_prompt_only_contains_leak_metadata_not_transaction_descriptions(monkeypatch):
    leak = make_leak(
        dates=["2026-03-10", "2026-03-11"],
        description="DESCRIPCION PRIVADA DE TRANSACCION",
    )
    captured = {}

    def fake_complete(prompt, **kwargs):
        captured["prompt"] = prompt
        captured["kwargs"] = kwargs
        return type("Result", (), {"text": "Se repitió el cobro de Comercio de prueba."})()

    monkeypatch.setattr(explain_module, "complete", fake_complete)

    result = explain(leak, run_id="run-test")

    assert result == "Se repitió el cobro de Comercio de prueba."
    assert "DESCRIPCION PRIVADA DE TRANSACCION" not in captured["prompt"]
    assert "transaction-id" not in captured["prompt"]
    assert "2026-03-10, 2026-03-11" in captured["prompt"]
    assert captured["kwargs"] == {
        "tier": "light",
        "already_redacted": True,
        "run_id": "run-test",
    }


def test_llm_error_returns_leak_summary(monkeypatch):
    leak = make_leak()

    def fail_complete(*args, **kwargs):
        raise explain_module.LLMError("unavailable")

    monkeypatch.setattr(explain_module, "complete", fail_complete)

    assert explain(leak) == leak.summary
