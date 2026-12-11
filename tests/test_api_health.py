from fastapi.testclient import TestClient
from pydantic import BaseModel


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
    assert r.json()["error"]["code"] == "not_found"

    class Payload(BaseModel):
        run_id: str

    app = create_app()

    def validation_route(payload: Payload) -> Payload:
        return payload

    app.post("/_validation")(validation_route)
    r = TestClient(app).post("/_validation", json={})
    assert r.status_code == 422
    assert r.json()["error"]["code"] == "validation_error"
    assert "obligatorio" in r.json()["error"]["message"]

    def internal_error() -> None:
        raise RuntimeError("private exception detail")

    app.get("/_internal-error")(internal_error)
    r = TestClient(app, raise_server_exceptions=False).get("/_internal-error")
    assert r.status_code == 500
    assert r.json()["error"]["code"] == "internal_server_error"
    assert "private exception detail" not in r.text

    preflight = c.options(
        "/health",
        headers={
            "Origin": "http://localhost:5173",
            "Access-Control-Request-Method": "GET",
        },
    )
    assert preflight.headers["access-control-allow-origin"] == "http://localhost:5173"
