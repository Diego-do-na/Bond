from decimal import Decimal

import pytest

from bond.core import llm
from bond.core.models import Leak, LeakKind
from bond.replace.evaluator import FAMILIES, Feasibility, evaluate


@pytest.fixture(autouse=True)
def dry_mode(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)  # a real .env would turn the calls live
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)


def leak(merchant, category="software"):
    return Leak(
        id="l", kind=LeakKind.ghost_subscription, merchant=merchant,
        monthly_amount=Decimal("299.00"), annual_amount=Decimal("3588.00"), confidence=0.8,
        evidence=[], summary="s", details={"category": category} if category else {},
    )


def fake_llm(monkeypatch, answer):
    calls = []

    def complete(prompt, **kwargs):
        calls.append((prompt, kwargs))
        if isinstance(answer, Exception):
            raise answer
        return llm.LLMResult(json=answer)

    monkeypatch.setattr(llm, "complete", complete)
    return calls


@pytest.mark.parametrize(
    "merchant, family",
    [
        ("Alegra", "cotizaciones"),
        ("Calendly", "agenda"),
        ("Bind", "inventario"),
        ("Zoho", "crm"),
        ("HubSpot", "crm"),
        ("Invoice Simple", "facturacion_simple"),
        ("Jotform", "formularios"),
        ("TYPEFORM", "formularios"),
        ("Cotización Fácil", "cotizaciones"),
    ],
)
def test_known_software_is_replaceable(merchant, family):
    result = evaluate(leak(merchant))
    assert result.replaceable and result.family == family and result.reason_es


@pytest.mark.parametrize(
    "merchant",
    ["QuickBooks", "Contpaqi", "Shopify", "Google Workspace", "Microsoft 365", "Zoho Books",
     "Zoho Mail", "GoDaddy", "Nómina Express", "Comisión bancaria"],
)
def test_excluded_services_are_not_replaceable(merchant):
    result = evaluate(leak(merchant))
    assert not result.replaceable and result.family is None


def test_netflix_streaming_is_not_replaceable():
    assert not evaluate(leak("Netflix", "streaming")).replaceable
    assert not evaluate(leak("Netflix", None)).replaceable  # category from the catalog


def test_known_merchant_outside_the_catalog_is_replaceable():
    assert evaluate(leak("Calendly", "other")).replaceable
    assert evaluate(leak("Calendly", None)).replaceable


def test_unknown_software_in_dry_mode_is_not_replaceable():
    result = evaluate(leak("Zyntrix"))
    assert not result.replaceable and result.family is None
    assert "ejemplo" not in result.reason_es


def test_rules_and_other_categories_never_call_the_model(monkeypatch):
    calls = fake_llm(monkeypatch, llm.LLMError("unexpected"))
    for item in (leak("Alegra"), leak("QuickBooks"), leak("Netflix", "streaming"), leak("Zyntrix", "other")):
        evaluate(item)
    assert calls == []


def test_unknown_software_asks_the_light_model(monkeypatch):
    answer = {"replaceable": True, "family": "agenda", "reason_es": "Solo agenda citas.", "confidence": 0.7}
    calls = fake_llm(monkeypatch, answer)
    assert evaluate(leak("Zyntrix"), run_id="run-1") == Feasibility(**answer)
    prompt, kwargs = calls[0]
    assert "Zyntrix" in prompt and "299.00" in prompt and all(f in prompt for f in FAMILIES)
    assert kwargs["tier"] == "light" and kwargs["already_redacted"] is True
    assert kwargs["json_schema"] == Feasibility.model_json_schema() and kwargs["run_id"] == "run-1"


@pytest.mark.parametrize(
    "answer",
    [
        {"replaceable": True, "family": "contabilidad", "reason_es": "r", "confidence": 0.9},
        {"replaceable": True, "family": None, "reason_es": "r", "confidence": 0.9},
        {"replaceable": True, "family": "crm", "reason_es": "r", "confidence": 7},
        llm.LLMError("down"),
    ],
)
def test_unusable_model_answers_are_not_replaceable(monkeypatch, answer):
    fake_llm(monkeypatch, answer)
    result = evaluate(leak("Zyntrix"))
    assert not result.replaceable and result.family is None
