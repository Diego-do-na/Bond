import asyncio
import json

import httpx
import pytest
from sqlalchemy import func, select

from bond.core import config, storage
from bond.core.events import EventBus
from bond.replace import publish as pub
from bond.replace.engine import materialize
from bond.replace.examples.cotizador import get_example

HOST = "https://host.example.test"


def spec(spec_id="cotizaciones_ab12cd", version=1):
    return get_example("cotizaciones").model_copy(update={"id": spec_id, "version": version})


@pytest.fixture
def env(monkeypatch, tmp_path):
    """No .env, no host, fresh in-memory database."""
    monkeypatch.chdir(tmp_path)
    for key in ("BOND_HOST_URL", "BOND_HOST_TOKEN", "ANTHROPIC_API_KEY"):
        monkeypatch.delenv(key, raising=False)
    config.reset_settings()
    storage.init_db("sqlite:///:memory:")
    yield monkeypatch
    config.reset_settings()


@pytest.fixture
def host(env):
    env.setenv("BOND_HOST_URL", HOST)
    env.setenv("BOND_HOST_TOKEN", "test-token")
    config.reset_settings()
    return env


def use_handler(monkeypatch, handler):
    """Every HTTP client uses a MockTransport with ``handler``; returns the requests seen."""
    seen: list[httpx.Request] = []

    def recording(request):
        seen.append(request)
        return handler(request)

    transport = httpx.MockTransport(recording)
    monkeypatch.setattr(pub, "_new_client", lambda timeout: httpx.Client(transport=transport, timeout=timeout))
    return seen


def count_rows(spec_id, table):
    appdb = materialize(spec(spec_id), storage.init_db())
    with appdb.engine.connect() as conn:
        return conn.execute(select(func.count()).select_from(appdb.tables[table])).scalar()


def test_remote_success_returns_host_url(host):
    seen = use_handler(host, lambda req: httpx.Response(
        201, json={"url": f"{HOST}/a/cotizaciones_ab12cd", "app_id": "cotizaciones_ab12cd", "version": 1}))
    result = pub.publish(spec(), run_id="run-1")

    assert result.url == f"{HOST}/a/cotizaciones_ab12cd" and result.mode == "remote"
    assert result.app_id == "cotizaciones_ab12cd" and result.version == 1
    request = seen[0]
    assert request.method == "POST" and str(request.url) == f"{HOST}/apps"
    assert request.headers["X-Bond-Token"] == "test-token"
    body = json.loads(request.content)
    assert body["spec"]["id"] == "cotizaciones_ab12cd" and len(body["seed"]["clientes"]) == 3
    assert storage.load_spec_url("cotizaciones_ab12cd") == result.url
    event = result.event
    assert event.agent == "builder" and event.type == "tool_result" and event.run_id == "run-1"
    assert event.data == {"action": "publish", "app_id": "cotizaciones_ab12cd", "version": 1,
                          "url": result.url, "mode": "remote"}


def test_without_host_publishes_locally_and_saves_spec(env, monkeypatch):
    use_handler(monkeypatch, lambda req: pytest.fail("no HTTP call without BOND_HOST_URL"))
    result = pub.publish(spec(), run_id="run-2")

    assert result.mode == "local" and result.url == "http://localhost:8000/a/cotizaciones_ab12cd"
    assert storage.load_spec("cotizaciones_ab12cd") == spec()
    assert storage.load_spec_url("cotizaciones_ab12cd") == result.url
    assert count_rows("cotizaciones_ab12cd", "clientes") == 3
    assert count_rows("cotizaciones_ab12cd", "partidas") == 5
    assert "remote_error" not in result.event.data


def test_local_republish_keeps_data_and_does_not_reseed(env):
    pub.publish(spec(), run_id="run-3")
    result = pub.publish(spec(version=2), run_id="run-3")
    assert result.version == 2
    assert count_rows("cotizaciones_ab12cd", "clientes") == 3
    assert storage.load_spec("cotizaciones_ab12cd").version == 2


@pytest.mark.parametrize("handler,reason", [
    (lambda req: httpx.Response(500, text="boom"), "HTTP 500"),
    (lambda req: (_ for _ in ()).throw(httpx.ConnectError("refused", request=req)), "ConnectError"),
    (lambda req: httpx.Response(200, json={"app_id": "x"}), "URL"),
    (lambda req: httpx.Response(200, content=b"<html>"), "JSON"),
])
def test_remote_failure_falls_back_to_local(host, handler, reason):
    use_handler(host, handler)
    result = pub.publish(spec(), run_id="run-4")
    assert result.mode == "local" and result.url.startswith("http://localhost:8000/a/")
    assert reason in result.event.data["remote_error"]
    assert storage.load_spec_url("cotizaciones_ab12cd") == result.url


def test_no_event_without_run_id(env):
    assert pub.publish(spec(), run_id=None).event is None


def test_publish_and_announce_puts_event_on_bus(env):
    bus = EventBus()
    result = asyncio.run(pub.publish_and_announce(spec(), run_id="run-5", bus=bus))
    events = bus.history("run-5")
    assert len(events) == 1 and events[0] == result.event and events[0].agent == "builder"


def test_edit_remote_saves_new_version(host):
    new = spec(version=2).model_dump(mode="json")
    seen = use_handler(host, lambda req: httpx.Response(
        200, json={"spec": new, "url": f"{HOST}/a/cotizaciones_ab12cd"}))
    result = pub.edit_remote("cotizaciones_ab12cd", "agrega campo descuento", run_id="run-6")
    assert result.version == 2 and result.mode == "remote"
    assert str(seen[0].url) == f"{HOST}/apps/cotizaciones_ab12cd/edit"
    assert json.loads(seen[0].content) == {"instruction": "agrega campo descuento"}
    assert storage.load_spec("cotizaciones_ab12cd").version == 2
    assert result.event.data["action"] == "edit"


def test_edit_remote_errors(env, host):
    with pytest.raises(pub.PublishError):
        pub.edit_remote("../etc", "x")
    with pytest.raises(pub.PublishError):
        pub.edit_remote("cotizaciones_ab12cd", "  ")
    use_handler(host, lambda req: httpx.Response(502))
    with pytest.raises(pub.PublishError):
        pub.edit_remote("cotizaciones_ab12cd", "agrega campo descuento")


def test_edit_remote_needs_host(env):
    with pytest.raises(pub.PublishError):
        pub.edit_remote("cotizaciones_ab12cd", "agrega campo descuento")
