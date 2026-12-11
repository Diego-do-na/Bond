from fastapi.testclient import TestClient


def test_health_and_error_format(monkeypatch, tmp_path):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.setenv("BOND_DB_URL", f"sqlite:///{tmp_path}/t.db")
    monkeypatch.setenv("OLLAMA_URL", "http://127.0.0.1:9")
    from bond.core import config
    config.reset_settings()
    from bond.api.app import create_app
    c = TestClient(create_app())
    r = c.get("/health")
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "ok" and body["mode"] == "dry" and body["ollama"] is False
    r = c.get("/no-existe")
    assert r.status_code == 404 and "error" in r.json() and {"code", "message"} <= set(r.json()["error"])
