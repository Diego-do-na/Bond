"""Tests de bond.core.ollama con httpx.MockTransport (sin red)."""
from __future__ import annotations

import json

import httpx
import pytest

from bond.core import ollama
from bond.core.config import reset_settings


@pytest.fixture(autouse=True)
def _isolated_env(monkeypatch, tmp_path):
    # Sin .env del desarrollador y con URL fija.
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("OLLAMA_URL", "http://ollama.test:11434")
    monkeypatch.setenv("OLLAMA_MODEL", "qwen3.5:9b")
    reset_settings()
    yield
    reset_settings()


def _use_handler(monkeypatch, handler):
    """Hace que cada cliente HTTP use el MockTransport con `handler`. Devuelve la lista de requests."""
    seen: list[httpx.Request] = []

    def recording(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return handler(request)

    transport = httpx.MockTransport(recording)
    monkeypatch.setattr(
        ollama,
        "_new_client",
        lambda timeout: httpx.Client(transport=transport, timeout=timeout),
    )
    return seen


def test_generate_success_returns_stripped_text(monkeypatch):
    seen = _use_handler(
        monkeypatch,
        lambda req: httpx.Response(200, json={"response": "  Juan Pérez  \n", "done": True}),
    )

    assert ollama.generate("tacha: Juan Pérez compró") == "Juan Pérez"
    assert len(seen) == 1
    assert str(seen[0].url) == "http://ollama.test:11434/api/generate"


def test_request_body_has_think_false_and_temperature_zero(monkeypatch):
    seen = _use_handler(monkeypatch, lambda req: httpx.Response(200, json={"response": "ok"}))

    ollama.generate("hola", model="qwen2.5:14b", seed=7)

    body = json.loads(seen[0].content)
    assert body["think"] is False
    assert body["stream"] is False
    assert body["model"] == "qwen2.5:14b"
    assert body["prompt"] == "hola"
    assert body["options"] == {"temperature": 0, "seed": 7}


def test_default_model_and_seed_come_from_settings(monkeypatch):
    seen = _use_handler(monkeypatch, lambda req: httpx.Response(200, json={"response": "ok"}))

    ollama.generate("hola")

    body = json.loads(seen[0].content)
    assert body["model"] == "qwen3.5:9b"
    assert body["options"]["seed"] == 42


def test_http_500_returns_none(monkeypatch, caplog):
    _use_handler(monkeypatch, lambda req: httpx.Response(500, text="boom"))

    with caplog.at_level("WARNING"):
        assert ollama.generate("secreto Juan Pérez") is None
    assert "500" in caplog.text
    # El prompt nunca aparece en los logs.
    assert "Juan Pérez" not in caplog.text


def test_timeout_returns_none(monkeypatch):
    def handler(req: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("slow", request=req)

    _use_handler(monkeypatch, handler)

    assert ollama.generate("hola") is None


def test_connection_refused_returns_none(monkeypatch):
    def handler(req: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("connection refused", request=req)

    _use_handler(monkeypatch, handler)

    assert ollama.generate("hola") is None


def test_invalid_json_returns_none(monkeypatch):
    _use_handler(monkeypatch, lambda req: httpx.Response(200, content=b"<html>no json</html>"))

    assert ollama.generate("hola") is None


def test_missing_response_field_returns_none(monkeypatch):
    _use_handler(monkeypatch, lambda req: httpx.Response(200, json={"done": True}))

    assert ollama.generate("hola") is None


def test_is_available_true_on_200(monkeypatch):
    seen = _use_handler(monkeypatch, lambda req: httpx.Response(200, text="Ollama is running"))

    assert ollama.is_available() is True
    assert seen[0].method == "GET"
    assert str(seen[0].url) == "http://ollama.test:11434"


def test_is_available_false_on_connection_error(monkeypatch):
    def handler(req: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("refused", request=req)

    _use_handler(monkeypatch, handler)

    assert ollama.is_available() is False


def test_is_available_uses_two_second_timeout(monkeypatch):
    timeouts: list[float] = []

    def fake_client(timeout: float) -> httpx.Client:
        timeouts.append(timeout)
        return httpx.Client(
            transport=httpx.MockTransport(lambda req: httpx.Response(200)), timeout=timeout
        )

    monkeypatch.setattr(ollama, "_new_client", fake_client)

    ollama.is_available()

    assert timeouts == [2.0]


def test_generate_serializes_requests(monkeypatch):
    """D4: una petición a la vez. Dentro del handler el lock debe estar tomado."""
    held_during_call: list[bool] = []

    def handler(req: httpx.Request) -> httpx.Response:
        held_during_call.append(ollama._lock.locked())
        return httpx.Response(200, json={"response": "ok"})

    _use_handler(monkeypatch, handler)

    ollama.generate("uno")
    ollama.generate("dos")

    assert held_during_call == [True, True]
    assert not ollama._lock.locked()
