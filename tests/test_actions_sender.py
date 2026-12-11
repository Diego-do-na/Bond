import email
from pathlib import Path

import pytest


@pytest.fixture
def dry_env(monkeypatch, tmp_path):
    monkeypatch.setenv("EMAIL_PROVIDER", "dry")
    monkeypatch.setenv("EMAIL_ALLOWLIST", "equipo-bond.test, example.com")
    monkeypatch.chdir(tmp_path)
    from bond.core import config
    config.reset_settings()
    yield tmp_path
    config.reset_settings()


def test_dry_writes_valid_eml(dry_env):
    from bond.actions.sender import Email, send
    r = send(Email(to="bajas@equipo-bond.test", subject="Solicitud de cancelación", body_text="Hola"))
    assert r.ok and r.provider == "dry" and r.message_id
    files = list(Path("outbox").glob("*.eml"))
    assert len(files) == 1
    msg = email.message_from_bytes(files[0].read_bytes())
    assert msg["To"] == "bajas@equipo-bond.test" and "cancelaci" in msg["Subject"].lower()


def test_allowlist_rejects_foreign_domain(dry_env):
    from bond.actions.sender import Email, send
    r = send(Email(to="soporte@netflix.com", subject="x", body_text="y"))
    assert not r.ok and r.error and not list(Path("outbox").glob("*.eml"))


def test_smtp_provider_uses_starttls(monkeypatch, dry_env):
    monkeypatch.setenv("EMAIL_PROVIDER", "smtp")
    monkeypatch.setenv("SMTP_HOST", "smtp.test")
    monkeypatch.setenv("SMTP_PORT", "587")
    monkeypatch.setenv("SMTP_USER", "u")
    monkeypatch.setenv("SMTP_PASSWORD", "p")
    monkeypatch.setenv("SMTP_FROM", "bond@example.com")
    from bond.core import config
    config.reset_settings()
    calls = []

    class FakeSMTP:
        def __init__(self, host, port, timeout=None): calls.append(("init", host, port))
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def starttls(self): calls.append(("starttls",))
        def login(self, u, p): calls.append(("login", u))
        def send_message(self, msg): calls.append(("send", msg["To"]))

    import smtplib
    monkeypatch.setattr(smtplib, "SMTP", FakeSMTP)
    from bond.actions.sender import Email, send
    r = send(Email(to="bajas@example.com", subject="s", body_text="b"))
    assert r.ok and ("starttls",) in calls and ("send", "bajas@example.com") in calls
