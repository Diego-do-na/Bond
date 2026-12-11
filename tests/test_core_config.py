"""Contrato de core/config.py: defaults, modo dry/live, allowlist y secretos."""
import pytest


@pytest.fixture(autouse=True)
def isolated_env(monkeypatch, tmp_path):
    """Sin .env del repo y sin variables de Bond heredadas del entorno."""
    from bond.core import config

    for name in [
        "ANTHROPIC_API_KEY", "BOND_LLM_MODEL", "OLLAMA_URL", "OLLAMA_MODEL", "BOND_DB_URL",
        "EMAIL_PROVIDER", "SMTP_HOST", "SMTP_PORT", "SMTP_USER", "SMTP_PASSWORD", "SMTP_FROM",
        "RESEND_API_KEY", "EMAIL_ALLOWLIST", "BOND_HOST_URL", "BOND_HOST_TOKEN",
    ]:
        monkeypatch.delenv(name, raising=False)
    monkeypatch.chdir(tmp_path)
    config.reset_settings()
    yield
    config.reset_settings()


def test_no_variables_means_dry_and_spec_defaults():
    from bond.core.config import get_settings

    s = get_settings()
    assert s.llm_mode == "dry"
    assert s.email_provider == "dry"
    assert s.bond_db_url == "sqlite:///bond.db"
    assert s.ollama_model == "qwen3.5:9b"
    assert s.bond_llm_model == "claude-sonnet-5-5"
    assert s.email_allowlist == []


def test_api_key_present_means_live(monkeypatch):
    from bond.core.config import get_settings, reset_settings

    monkeypatch.setenv("ANTHROPIC_API_KEY", "x")
    reset_settings()
    assert get_settings().llm_mode == "live"


def test_blank_api_key_still_dry(monkeypatch):
    from bond.core.config import get_settings, reset_settings

    monkeypatch.setenv("ANTHROPIC_API_KEY", "   ")
    reset_settings()
    assert get_settings().llm_mode == "dry"


def test_allowlist_is_split_and_trimmed(monkeypatch):
    from bond.core.config import get_settings, reset_settings

    monkeypatch.setenv("EMAIL_ALLOWLIST", "a.com, b.com")
    reset_settings()
    assert get_settings().email_allowlist == ["a.com", "b.com"]


def test_empty_allowlist_allows_nothing(monkeypatch):
    from bond.core.config import get_settings, reset_settings

    monkeypatch.setenv("EMAIL_ALLOWLIST", "")
    reset_settings()
    assert get_settings().email_allowlist == []


def test_get_settings_is_cached_until_reset(monkeypatch):
    from bond.core.config import get_settings, reset_settings

    first = get_settings()
    assert get_settings() is first
    monkeypatch.setenv("BOND_LLM_MODEL", "claude-haiku-5-5")
    assert get_settings() is first  # still cached
    reset_settings()
    assert get_settings().bond_llm_model == "claude-haiku-5-5"


def test_secrets_never_appear_in_repr(monkeypatch):
    from bond.core.config import Settings

    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-secret-value-123")
    monkeypatch.setenv("SMTP_PASSWORD", "pw-secret-value-456")
    s = Settings.from_env()
    text = repr(s)
    assert "sk-secret-value-123" not in text
    assert "pw-secret-value-456" not in text


def test_dotenv_file_is_loaded_without_overriding_env(monkeypatch, tmp_path):
    from bond.core.config import get_settings, reset_settings

    (tmp_path / ".env").write_text("BOND_LLM_MODEL=from-file\nANTHROPIC_API_KEY=file-key\n", encoding="utf-8")
    monkeypatch.setenv("BOND_LLM_MODEL", "from-env")
    reset_settings()
    s = get_settings()
    assert s.bond_llm_model == "from-env"
    assert s.llm_mode == "live"


def test_invalid_email_provider_raises():
    from bond.core.config import Settings

    with pytest.raises(ValueError):
        Settings.from_env({"EMAIL_PROVIDER": "carrier-pigeon"})
