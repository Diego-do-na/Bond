"""Tests for bond.privacy.pipeline and bond.privacy.audit."""

from __future__ import annotations

import json
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest

from bond.core import ollama
from bond.core.llm import complete
from bond.core.models import Transaction
from bond.ingest.pipeline import load_files
from bond.privacy import verify
from bond.privacy.audit import AuditLog
from bond.privacy.pipeline import PrivacyResult, is_redacted, redact_transactions

SYNTHETIC_DIR = Path(__file__).resolve().parents[1] / "data" / "synthetic"

REGEX_KEY_TO_TOKEN = {
    "clabe": "[CLABE]",
    "card": "[TARJETA]",
    "email": "[EMAIL]",
    "phone": "[TEL]",
    "rfc": "[RFC]",
}


def _make_tx(description: str, idx: int = 1) -> Transaction:
    return Transaction(
        id=f"tx{idx:014d}",
        date=date(2026, 6, 15),
        amount=Decimal("100.00"),
        description=description,
        merchant=None,
        category="other",
        source="test.csv",
        raw_hash=f"hash-{idx}",
    )


def _load_synthetic() -> tuple[list[Transaction], dict]:
    csv_paths = sorted(SYNTHETIC_DIR.glob("*.csv"))
    ingest = load_files(csv_paths)
    assert not ingest.errors
    expected = json.loads((SYNTHETIC_DIR / "expected.json").read_text(encoding="utf-8"))
    return ingest.transactions, expected


def test_synthetic_corpus_regex_counts_and_clean_without_llm(monkeypatch):
    txs, expected = _load_synthetic()

    def _boom(_prompt: str):
        raise AssertionError("ollama.generate must not be called when use_llm=False")

    monkeypatch.setattr(ollama, "generate", _boom)

    result = redact_transactions(txs, use_llm=False)
    assert isinstance(result, PrivacyResult)
    assert result.llm_used is False
    assert len(result.transactions) == expected["total_transactions"]

    for expected_key, token in REGEX_KEY_TO_TOKEN.items():
        assert result.counts.get(token, 0) == expected["pii"][expected_key]

    # Every final description passes verify and contains no planted fixed-format PII.
    for tx in result.transactions:
        clean, problems = verify.verify(tx.description)
        assert clean, f"verify failed: {problems}"
        assert getattr(tx, "_redacted", False) is True
        assert is_redacted(tx) is True
        assert "_redacted" not in tx.model_dump()

    for key in REGEX_KEY_TO_TOKEN:
        for planted in expected["pii_values"][key]:
            for tx in result.transactions:
                assert planted.lower() not in tx.description.lower()

    # Sample has up to 3 pairs and never exposes raw planted PII.
    assert 1 <= len(result.sample) <= 3
    all_fixed_pii = [v for k in REGEX_KEY_TO_TOKEN for v in expected["pii_values"][k]]
    for before, after in result.sample:
        assert verify.verify(before)[0]
        assert verify.verify(after)[0]
        for planted in all_fixed_pii:
            assert planted.lower() not in before.lower()
            assert planted.lower() not in after.lower()

    # Caller's original transactions were not mutated.
    assert any("012180001234567897" in tx.description for tx in txs)
    assert all(not getattr(tx, "_redacted", False) for tx in txs)


def test_ollama_unavailable_does_not_raise(monkeypatch):
    txs, expected = _load_synthetic()
    monkeypatch.setattr(ollama, "generate", lambda _prompt: None)

    result = redact_transactions(txs, use_llm=True)
    assert result.llm_used is False
    for expected_key, token in REGEX_KEY_TO_TOKEN.items():
        assert result.counts.get(token, 0) == expected["pii"][expected_key]
    for tx in result.transactions:
        assert verify.verify(tx.description)[0]


def test_synthetic_corpus_with_fake_ollama_redacts_names_and_builds_safe_sample(monkeypatch):
    txs, expected = _load_synthetic()
    planted_names = expected["pii_values"]["name"]

    def fake_generate(prompt: str) -> str:
        _, payload = prompt.split("\n", 1)
        batch: list[str] = json.loads(payload)
        out: list[str] = []
        for item in batch:
            redacted = item
            for name in planted_names:
                redacted = redacted.replace(name, "[NOMBRE]")
            out.append(redacted)
        return json.dumps(out, ensure_ascii=False)

    monkeypatch.setattr(ollama, "generate", fake_generate)

    result = redact_transactions(txs, use_llm=True)
    assert result.llm_used is True
    assert result.counts.get("[NOMBRE]") == expected["pii"]["name"]
    for expected_key, token in REGEX_KEY_TO_TOKEN.items():
        assert result.counts.get(token, 0) == expected["pii"][expected_key]

    for name in planted_names:
        for tx in result.transactions:
            assert name.lower() not in tx.description.lower()

    # Sample contains up to 3 (after_regex, final) pairs; 'before' is post-regex, never raw.
    assert len(result.sample) == 3
    for before, after in result.sample:
        assert before != after
        assert "[NOMBRE]" in after
        assert "012180001234567897" not in before
        assert verify.verify(before)[0]
        assert verify.verify(after)[0]


def test_header_strip_and_verify_fallback_counted(monkeypatch):
    monkeypatch.setattr(ollama, "generate", lambda _prompt: None)
    txs = [
        _make_tx("TITULAR: LUCIA FERNANDA ROBLES FICTICIA", idx=1),
        _make_tx("SALDO ANTERIOR 10000.00", idx=2),
        # 12 digits not matching Luhn/CLABE/account -> regex leaves it, verify replaces whole description.
        _make_tx("REF LARGA 123456789012", idx=3),
        # Bare '@' not matching email regex -> verify replaces whole description.
        _make_tx("CONTACTO @soporte", idx=4),
        _make_tx("NETFLIX.COM", idx=5),
    ]

    result = redact_transactions(txs, use_llm=False)
    assert len(result.transactions) == 3
    assert result.counts.get("[DESCRIPCION_TACHADA]") == 2
    descriptions = [tx.description for tx in result.transactions]
    assert descriptions.count("[DESCRIPCION_TACHADA]") == 2
    assert "NETFLIX.COM" in descriptions

    # Even in sample, unverified raw numbers / '@' must never leak.
    for before, after in result.sample:
        assert "123456789012" not in before
        assert "@" not in before
        assert verify.verify(before)[0]
        assert verify.verify(after)[0]


def test_audit_log_stores_counts_only_and_serializes():
    txs, expected = _load_synthetic()
    audit = AuditLog()

    result = redact_transactions(txs, use_llm=False, run_id="run-synth-1", audit_log=audit)
    assert audit.get_counts("run-synth-1") == result.counts

    summary = audit.to_dict("run-synth-1")
    assert summary["run_id"] == "run-synth-1"
    assert summary["counts"] == result.counts
    assert summary["total"] == sum(result.counts.values())
    assert summary["llm_used"] is False
    assert summary["transactions_count"] == expected["total_transactions"]

    all_runs = audit.to_dict()
    assert "run-synth-1" in all_runs
    serialized = json.dumps(all_runs)
    for values in expected["pii_values"].values():
        for planted in values:
            assert planted not in serialized

    # Rejects arbitrary non-token keys so raw values cannot be stored.
    with pytest.raises(ValueError):
        audit.record("run-bad", {"maria.gomez@example.com": 1})
    with pytest.raises(ValueError):
        audit.record("run-bad", {"[EMAIL]": -1})


def test_redacted_descriptions_pass_core_llm_guard(monkeypatch):
    txs, _ = _load_synthetic()
    monkeypatch.setenv("ANTHROPIC_API_KEY", "")
    result = redact_transactions(txs, use_llm=False)

    joined = "\n".join(tx.description for tx in result.transactions)
    # Passes both with already_redacted=False (guard active) and already_redacted=True.
    res_guarded = complete(joined, already_redacted=False)
    res_marked = complete(joined, already_redacted=True)
    assert res_guarded.text
    assert res_marked.text
