"""Servidor MCP de solo lectura (T098): herramientas, datos sintéticos, sin PII, sin escritura."""
from __future__ import annotations

import asyncio
import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from bond.api.v2 import schemas as s
from bond.core import config, storage
from bond.ingest.pipeline import load_files
from bond.leaks.report import detect_all
from bond.mcp import server
from bond.privacy import outbound, verify
from bond.product import agents_registry

SYNTHETIC = Path(__file__).resolve().parents[1] / "data" / "synthetic"
PII = json.loads((SYNTHETIC / "expected.json").read_text(encoding="utf-8"))["pii_values"]
PII_VALUES = [v for values in PII.values() for v in values]

WRITE_WORDS = ("crear", "borrar", "eliminar", "cancelar", "enviar", "ejecutar", "actualizar", "pagar",
               "create", "delete", "update", "send", "execute", "write", "cancel", "set_")

CALLS = {
    "resumen_dinero": {},
    "gasto": {"categoria": "Comida"},
    "listar_fugas": {},
    "proximos_cargos": {"dias": 30},
    "preguntar": {"pregunta": "¿Cuánto gasté este mes?"},
}


@pytest.fixture(autouse=True)
def env(monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.delenv("BOND_AIRPLANE", raising=False)
    monkeypatch.setenv("OLLAMA_URL", "http://127.0.0.1:9")
    config.reset_settings()
    storage.init_db("sqlite:///:memory:")
    outbound.reset_airplane_cache()
    agents_registry.reset_runtime()
    yield
    outbound.reset_airplane_cache()
    agents_registry.reset_runtime()
    config.reset_settings()
    storage.init_db("sqlite:///:memory:")


@pytest.fixture()
def corpus():
    result = load_files(sorted(SYNTHETIC.glob("2026-*.csv")))
    storage.save_run("r1", status="done")
    storage.save_transactions("r1", result.transactions)
    storage.save_leaks("r1", detect_all(result.transactions))
    return result


def test_tool_list_is_the_expected_read_only_set():
    assert set(server.TOOLS) == set(CALLS)
    for name in server.TOOLS:
        assert not any(word in name for word in WRITE_WORDS), name


def test_sdk_server_registers_same_tools():
    pytest.importorskip("mcp")
    tools = asyncio.run(server.build_server().list_tools())
    assert {t.name for t in tools} == set(CALLS)
    for tool in tools:
        assert not any(word in tool.name for word in WRITE_WORDS)


@pytest.mark.parametrize("name", list(CALLS))
def test_each_tool_answers_with_synthetic_data(corpus, name):
    out = server.TOOLS[name](**CALLS[name])
    assert out.strip()
    assert "error" not in out.lower()[:12]
    if name != "preguntar":
        data = json.loads(out)
        assert "error" not in data


def test_resumen_and_gasto_figures(corpus):
    data = json.loads(server.resumen_dinero("2026-09"))
    assert data["periodo"] == {"kind": "month", "ref": "2026-09"}
    assert float(data["gastos"]) > 0
    g = json.loads(server.gasto(comercio="Netflix", periodo="2026-09"))
    assert g["comercio"] == "Netflix"


def test_gasto_requires_exactly_one_filter(corpus):
    assert "error" in json.loads(server.gasto())
    assert "error" in json.loads(server.gasto(categoria="Comida", comercio="Netflix"))


def test_invalid_period_is_an_error_not_a_crash(corpus):
    assert "error" in json.loads(server.resumen_dinero("ayer"))


def test_no_data_message():
    assert "error" in json.loads(server.resumen_dinero())


@pytest.mark.parametrize("name", list(CALLS))
def test_no_tool_exposes_pii(corpus, name):
    out = server.TOOLS[name](**CALLS[name])
    assert verify.verify(out)[0]
    for value in PII_VALUES:
        assert value not in out


def test_pii_in_question_never_comes_back(corpus):
    out = server.preguntar("¿Cuánto le pagué a MARIA GOMEZ RUIZ con 012180001234567897?")
    assert verify.verify(out)[0]
    assert "012180001234567897" not in out and "MARIA GOMEZ RUIZ" not in out


def test_results_are_logged_as_mcp_client(corpus):
    server.resumen_dinero()
    server.listar_fugas()
    logged = [e for e in outbound.entries() if e["destination"] == "mcp_client"]
    assert len(logged) == 2
    assert all(e["agent"].startswith("mcp:") and e["redacted"] for e in logged)


def test_unsafe_output_is_replaced(monkeypatch):
    out = server._deliver("x", "contacto a@b.com")
    assert "@" not in out


def test_status_route(corpus):
    from bond.api.app import create_app

    client = TestClient(create_app())
    body = client.get("/v2/mcp/status").json()
    s.McpStatus.model_validate(body)
    assert body["read_only"] is True and body["transport"] == "stdio"
    assert body["tools"] == list(CALLS)
    assert "bond.mcp" in body["command"] or "-m" in json.loads(body["config_snippet"])["mcpServers"]["bond"]["args"]
    assert body["last_call_at"] is None and body["running"] is False

    server.resumen_dinero()
    after = client.get("/v2/mcp/status").json()
    assert after["last_call_at"] is not None
    assert after["clients_seen"] == 1
    cfg = json.loads(after["config_snippet"])
    assert cfg["mcpServers"]["bond"]["args"] == ["-m", "bond.mcp"]
