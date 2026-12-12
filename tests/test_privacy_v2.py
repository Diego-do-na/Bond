"""Monitor de salida, modo avión y borrar todo (T085). Sin red."""
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient


@pytest.fixture()
def client(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("BOND_DB_URL", f"sqlite:///{tmp_path}/t.db")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-test-key")
    monkeypatch.setenv("OLLAMA_URL", "http://127.0.0.1:9")
    monkeypatch.delenv("BOND_AIRPLANE", raising=False)
    from bond.core import config, storage
    from bond.privacy import outbound

    config.reset_settings()
    outbound.reset_airplane_cache()
    storage.init_db(f"sqlite:///{tmp_path}/t.db")
    from bond.api.app import create_app

    yield TestClient(create_app())
    outbound.reset_airplane_cache()
    config.reset_settings()


@pytest.fixture()
def fake_api(monkeypatch):
    calls = []

    class FakeClient:
        def __init__(self, *a, **k):
            pass

        @property
        def messages(self):
            return self

        def create(self, **request):
            calls.append(request)
            return SimpleNamespace(
                content=[SimpleNamespace(type="text", text="ok")],
                usage=SimpleNamespace(input_tokens=3, output_tokens=2),
                stop_reason="end_turn",
            )

    import anthropic

    monkeypatch.setattr(anthropic, "Anthropic", FakeClient)
    return calls


def test_live_call_leaves_entry_with_preview_only(client, fake_api):
    from bond.core.llm import complete
    from bond.privacy import outbound

    long_text = "Resume esto. " + "x" * 400
    assert complete(long_text, already_redacted=True, agent="auditor").text == "ok"
    assert len(fake_api) == 1
    (entry,) = outbound.entries()
    assert entry["agent"] == "auditor" and entry["destination"] == "claude"
    assert entry["chars"] >= len(long_text)
    assert len(entry["preview"]) <= 120
    assert "x" * 200 not in entry["preview"]


def test_airplane_blocks_network_even_with_key(client, fake_api, caplog):
    from bond.core.llm import complete
    from bond.privacy import outbound

    r = client.post("/v2/privacy/airplane", json={"enabled": True})
    assert r.json() == {"airplane": True, "mode": "dry"}
    with caplog.at_level("WARNING"):
        out = complete("hola", already_redacted=True)
    assert out.text == "hola" and fake_api == []
    assert "avión" in caplog.text
    assert outbound.entries() == []
    client.post("/v2/privacy/airplane", json={"enabled": False})
    complete("hola", already_redacted=True)
    assert len(fake_api) == 1


def test_airplane_env_var(client, fake_api, monkeypatch):
    from bond.core import config
    from bond.core.llm import complete

    monkeypatch.setenv("BOND_AIRPLANE", "1")
    config.reset_settings()
    complete("hola", already_redacted=True)
    assert fake_api == []


def test_airplane_persisted_in_agent_config(client):
    from bond.core import storage
    from bond.privacy import outbound
    from bond.product.tables import AgentConfigRow

    outbound.set_airplane(True)
    outbound.reset_airplane_cache()
    assert outbound.is_airplane() is True
    with storage._transaction() as s:
        assert s.get(AgentConfigRow, outbound.AIRPLANE_KEY).paused is True


def test_outbound_and_summary_endpoints(client, fake_api):
    from bond.core.llm import complete

    complete("uno [CLABE]", already_redacted=True, agent="negotiator")
    complete("dos", already_redacted=True, agent="auditor")
    items = client.get("/v2/privacy/outbound?limit=1").json()["items"]
    assert len(items) == 1 and items[0]["agent"] == "auditor" and items[0]["redacted"] is True
    body = client.get("/v2/privacy/summary").json()
    assert body["outbound_count"] == 2 and body["pii_leaked"] == 0
    assert body["mode"] == "live" and body["airplane"] is False
    assert len(body["sample"]) == 3
    for pair in body["sample"]:
        assert pair["before"] != pair["after"]
    assert "llm_used" in body


def test_summary_flags_unverified_preview(client):
    from bond.core import storage
    from bond.product.tables import OutboundLogRow

    with storage._transaction() as s:
        s.add(OutboundLogRow(agent="auditor", destination="claude", chars=10, preview="a@b.com"))
    assert client.get("/v2/privacy/summary").json()["pii_leaked"] == 1


def test_preview_is_redacted_even_if_caller_forgot(client):
    from bond.privacy import outbound

    outbound.record("auditor", "claude", "SPEI 012180001234567897 y maria@example.com")
    (entry,) = outbound.entries()
    assert "0121800012" not in entry["preview"] and "@example" not in entry["preview"]


def test_delete_requires_confirm(client):
    r = client.delete("/v2/data")
    assert r.status_code == 400 and r.json()["error"]["code"] == "confirm_required"


def test_delete_empties_everything(client, fake_api, tmp_path):
    from bond.core import storage
    from bond.core.llm import complete
    from bond.privacy import outbound
    from bond.privacy.audit import AuditLog

    storage.save_run("run-1", status="done")
    complete("hola", already_redacted=True)
    AuditLog.get().record("run-1", {"[CLABE]": 2})
    (tmp_path / "outbox").mkdir()
    (tmp_path / "outbox" / "a.eml").write_text("x")
    (tmp_path / "bandeja" / "procesados").mkdir(parents=True)
    (tmp_path / "bandeja" / "procesados" / "e.csv").write_text("x")

    r = client.delete("/v2/data?confirm=BORRAR")
    assert r.status_code == 200
    deleted = r.json()["deleted"]
    assert deleted["runs"] == 1 and deleted["outbound_log"] == 1
    assert deleted["outbox"] == 1 and deleted["bandeja_procesada"] == 1
    assert list((tmp_path / "outbox").iterdir()) == []
    assert list((tmp_path / "bandeja" / "procesados").iterdir()) == []
    assert outbound.entries() == [] and AuditLog.get().to_dict() == {}
    with storage._transaction() as s:
        for table in storage.Base.metadata.sorted_tables:
            assert s.execute(table.select()).first() is None, table.name
    body = client.get("/v2/privacy/summary").json()
    assert body["stored_runs"] == 0 and body["redacted_total"] == 0
