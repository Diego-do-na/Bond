"""v2 contract (docs/contratos-v2.md): fixtures validate against the schemas and every route exists."""
from __future__ import annotations

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from pydantic import BaseModel, TypeAdapter

from bond.api.v2 import schemas as s
from bond.core.models import LeakKind, LeakStatus, Transaction

FIXTURES = Path(__file__).resolve().parent.parent / "web" / "src" / "api" / "v2" / "fixtures"


class _TransactionList(BaseModel):
    items: list[Transaction]


class _ConversationFixture(BaseModel):
    items: list[s.Conversation]


FIXTURE_SCHEMAS: dict[str, object] = {
    "overview.json": s.Overview,
    "leaks.json": s.LeakList,
    "money_summary.json": dict[str, s.MoneySummary],
    "money_trend.json": s.MoneyTrend,
    "money_upcoming.json": s.MoneyUpcoming,
    "money_forecast.json": s.MoneyForecast,
    "money_anomalies.json": s.AnomalyList,
    "money_habits.json": s.HabitList,
    "money_sources.json": s.SourceList,
    "categories.json": s.CategoryList,
    "transactions.json": _TransactionList,
    "conversations.json": _ConversationFixture,
    "widgets.json": s.WidgetList,
    "widget_data.json": dict[str, s.WidgetData],
    "proposals.json": s.ProposalList,
    "agents.json": s.AgentList,
    "agent_draft.json": s.AgentDraft,
    "agent_activity.json": s.ActivityList,
    "backtest.json": s.BacktestResult,
    "apps.json": s.AppList,
    "app_templates.json": s.AppTemplateList,
    "app_versions.json": dict[str, s.AppVersionList],
    "app_diffs.json": dict[str, list[s.SpecDiffText]],
    "app_compare.json": dict[s.AppFamily, s.Compare],
    "outbound.json": s.OutboundList,
    "privacy_summary.json": s.PrivacySummary,
    "mcp_status.json": s.McpStatus,
}


def _load(name: str):
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


def _validate(name: str):
    return TypeAdapter(FIXTURE_SCHEMAS[name]).validate_python(_load(name))


def test_every_fixture_has_a_schema():
    assert {p.name for p in FIXTURES.glob("*.json")} == set(FIXTURE_SCHEMAS)


@pytest.mark.parametrize("name", sorted(FIXTURE_SCHEMAS))
def test_fixture_validates_against_schema(name):
    _validate(name)


def test_fixture_money_is_two_decimal_strings():
    def walk(node, key=""):
        if isinstance(node, dict):
            for k, v in node.items():
                walk(v, k)
        elif isinstance(node, list):
            for item in node:
                walk(item, key)
        elif key in {"amount", "monthly_amount", "annual_amount", "income", "expenses", "balance", "saas_annual",
                     "app_annual", "money_detected", "threshold", "expected", "before_monthly", "after_monthly",
                     "detected_annual", "detected_monthly", "confirmed_annual", "achieved_annual"} and node is not None:
            assert isinstance(node, str) and s._MONEY_RE.match(node), (key, node)

    for name in FIXTURE_SCHEMAS:
        walk(_load(name))


def test_fixtures_are_rich_and_coherent():
    tx_ids = {t.id for t in _validate("transactions.json").items}
    months = {t.date.strftime("%Y-%m") for t in _validate("transactions.json").items}
    assert len(months) == 6

    leaks = _validate("leaks.json").items
    assert len(leaks) == 11
    assert {lk.kind for lk in leaks} == set(LeakKind)
    assert any(lk.status == LeakStatus.resolved_verified for lk in leaks)
    assert len({lk.id for lk in leaks}) == len(leaks)
    for lk in leaks:
        assert set(lk.evidence) <= tx_ids and lk.evidence
        assert {p.tx_id for p in lk.timeline} <= tx_ids

    overview = _validate("overview.json")
    assert overview.next_avoidable is not None
    assert overview.next_avoidable.leak_id in {lk.id for lk in leaks}

    assert len(_validate("widgets.json").items) == 3
    assert set(_validate("widget_data.json")) == {w.id for w in _validate("widgets.json").items}
    agents = _validate("agents.json").items
    assert sorted(a.id for a in agents if a.builtin) == sorted(s.BUILTIN_AGENTS)
    custom = [a for a in agents if not a.builtin]
    assert len(custom) == 1 and custom[0].spec is not None
    assert len(_validate("apps.json").items) == 3
    assert len(_validate("proposals.json").items) == 6
    assert {p.kind for p in _validate("proposals.json").items} == set(s.ProposalKind.__args__)
    assert len(_validate("outbound.json").items) == 10

    conversations = _validate("conversations.json").items
    assert len(conversations) == 4
    block_types = set()
    for conv in conversations:
        for turn in conv.turns:
            assert turn.answer.conversation_id == conv.id and turn.answer.turn_id == turn.turn_id
            assert set(turn.answer.tx_refs) <= tx_ids
            block_types |= {block.type for block in turn.answer.blocks}
    assert block_types == {"text", "metric", "chart", "table", "leak", "suggestion"}
    # at least one chained conversation
    assert any(len(conv.turns) >= 2 for conv in conversations)


def test_period_and_money_validation():
    assert s.Period(kind="quarter", ref="2026-Q4").ref == "2026-Q4"
    for kind, ref in [("month", "2026-13"), ("quarter", "2026-11"), ("year", "26")]:
        with pytest.raises(ValueError):
            s.Period(kind=kind, ref=ref)
    with pytest.raises(ValueError):
        s.NextAvoidable(merchant="x", amount=1.5, date="2026-12-01", leak_id="LK-1")
    with pytest.raises(ValueError):
        s.NextAvoidable(merchant="x", amount="1.5", date="2026-12-01", leak_id="LK-1")
    dumped = s.NextAvoidable(merchant="x", amount="1099.00", date="2026-12-01", leak_id="LK-1").model_dump(mode="json")
    assert dumped["amount"] == "1099.00"
    diff = s.SpecDiffText.model_validate({"from": 1, "to": 2, "unified": ""})
    assert diff.model_dump(by_alias=True)["from"] == 1


def test_v1_models_still_accept_old_kinds():
    assert LeakKind("ghost_subscription") is LeakKind.ghost_subscription
    assert {"free_trial_converted", "fx_fee", "overlapping_service"} <= {k.value for k in LeakKind}
    assert [st.value for st in LeakStatus] == [
        "detected", "proposed", "sent", "resolved", "resolved_verified", "ignored"
    ]


def test_v2_tables_are_created():
    from sqlalchemy import inspect

    from bond.core import storage
    from bond.product.tables import V2_TABLES

    engine = storage.init_db("sqlite:///:memory:")
    names = set(inspect(engine).get_table_names())
    assert set(V2_TABLES) <= names
    assert {"runs", "transactions", "leaks"} <= names


def test_v2_settings_defaults_and_parsing():
    from bond.core.config import Settings

    settings = Settings.from_env({})
    assert settings.bond_watch_dir == "./bandeja"
    assert settings.bond_reanalyze_minutes == 30
    assert settings.bond_airplane is False and settings.bond_demo is False
    assert settings.bond_agent_budget_tokens == 200000
    airplane = Settings.from_env({"ANTHROPIC_API_KEY": "k", "BOND_AIRPLANE": "1", "BOND_DEMO": "1"})
    assert airplane.llm_mode == "dry" and airplane.bond_demo is True
    with pytest.raises(ValueError):
        Settings.from_env({"BOND_REANALYZE_MINUTES": "cero"})


ROUTES = [
    ("GET", "/v2/overview?period=month&ref=2026-11", None),
    ("GET", "/v2/leaks?status=detected", None),
    ("GET", "/v2/leaks/LK-001", None),
    ("PATCH", "/v2/leaks/LK-001", {"status": "ignored"}),
    ("GET", "/v2/money/summary", None),
    ("GET", "/v2/money/trend", None),
    ("GET", "/v2/money/upcoming", None),
    ("GET", "/v2/money/forecast", None),
    ("GET", "/v2/money/anomalies", None),
    ("GET", "/v2/money/habits", None),
    ("GET", "/v2/money/sources", None),
    ("PATCH", "/v2/transactions/abc/category", {"category": "Comida"}),
    ("GET", "/v2/categories", None),
    ("POST", "/v2/ask", {"question": "¿Cuánto gasté en comida?"}),
    ("GET", "/v2/conversations", None),
    ("GET", "/v2/conversations/cv-001", None),
    ("GET", "/v2/widgets", None),
    ("POST", "/v2/widgets", {"title": "Comida", "query": {"intent": "spend_total", "slots": {
        "metric": "spend", "category": "Comida", "period": {"kind": "month", "ref": "2026-11"}}}}),
    ("DELETE", "/v2/widgets/wg-001", None),
    ("GET", "/v2/widgets/wg-001/data", None),
    ("PATCH", "/v2/widgets/order", {"ids": ["wg-001"]}),
    ("GET", "/v2/proposals", None),
    ("POST", "/v2/proposals/pr-001/accept", None),
    ("POST", "/v2/proposals/pr-001/dismiss", None),
    ("GET", "/v2/agents", None),
    ("POST", "/v2/agents", {"name": "Vigía", "goal": "Avisar", "trigger": "on_upload", "condition": {
        "metric": "category_spend", "target": "Súper", "op": "gt", "threshold": "4000.00", "window": "month"},
        "effect": "notify", "permissions": ["read"]}),
    ("PATCH", "/v2/agents/auditor", {"paused": True}),
    ("DELETE", "/v2/agents/ag-001", None),
    ("POST", "/v2/agents/draft", {"text": "Avísame si gasto más de 4000 en súper"}),
    ("POST", "/v2/agents/ag-001/backtest", None),
    ("GET", "/v2/agents/activity", None),
    ("GET", "/v2/apps", None),
    ("GET", "/v2/apps/templates", None),
    ("POST", "/v2/apps/from-template", {"family": "inventario"}),
    ("GET", "/v2/apps/app-cotizador/versions", None),
    ("GET", "/v2/apps/app-cotizador/diff?from=1&to=2", None),
    ("GET", "/v2/apps/compare/cotizador", None),
    ("GET", "/v2/privacy/summary", None),
    ("GET", "/v2/privacy/outbound", None),
    ("POST", "/v2/privacy/airplane", {"enabled": True}),
    ("DELETE", "/v2/data?confirm=BORRAR", None),
    ("GET", "/v2/mcp/status", None),
    ("GET", "/v2/demo/status", None),
    ("POST", "/v2/demo/reset", None),
]


@pytest.fixture()
def client(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("BOND_DB_URL", f"sqlite:///{tmp_path}/t.db")
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.setenv("OLLAMA_URL", "http://127.0.0.1:9")
    from bond.core import config

    config.reset_settings()
    from bond.api.app import create_app

    yield TestClient(create_app())
    config.reset_settings()


@pytest.mark.parametrize("method,path,body", ROUTES, ids=[f"{m} {p}" for m, p, _ in ROUTES])
def test_v2_route_exists_and_is_stubbed(client, method, path, body):
    """Every contract route answers; until implemented it is a 501 `not_implemented`.

    Implementations replace the stub, so any non-501 status is accepted here as long
    as the route matched (no 405) and validation accepted the contract body (no 422).
    """
    response = client.request(method, path, json=body)
    assert response.status_code not in (405, 422), response.text
    if response.status_code == 501:
        assert response.json()["error"]["code"] == "not_implemented"
        assert response.json()["error"]["message"]


CONTRACT_ROUTES = {
    ("GET", "/v2/overview"),
    ("GET", "/v2/leaks"),
    ("GET", "/v2/leaks/{leak_id}"),
    ("PATCH", "/v2/leaks/{leak_id}"),
    ("GET", "/v2/money/summary"),
    ("GET", "/v2/money/trend"),
    ("GET", "/v2/money/upcoming"),
    ("GET", "/v2/money/forecast"),
    ("GET", "/v2/money/anomalies"),
    ("GET", "/v2/money/habits"),
    ("GET", "/v2/money/sources"),
    ("PATCH", "/v2/transactions/{tx_id}/category"),
    ("GET", "/v2/categories"),
    ("POST", "/v2/ask"),
    ("GET", "/v2/conversations"),
    ("GET", "/v2/conversations/{conversation_id}"),
    ("GET", "/v2/widgets"),
    ("POST", "/v2/widgets"),
    ("DELETE", "/v2/widgets/{widget_id}"),
    ("GET", "/v2/widgets/{widget_id}/data"),
    ("PATCH", "/v2/widgets/order"),
    ("GET", "/v2/proposals"),
    ("POST", "/v2/proposals/{proposal_id}/accept"),
    ("POST", "/v2/proposals/{proposal_id}/dismiss"),
    ("GET", "/v2/agents"),
    ("POST", "/v2/agents"),
    ("PATCH", "/v2/agents/{agent_id}"),
    ("DELETE", "/v2/agents/{agent_id}"),
    ("POST", "/v2/agents/draft"),
    ("POST", "/v2/agents/{agent_id}/backtest"),
    ("GET", "/v2/agents/activity"),
    ("GET", "/v2/apps"),
    ("GET", "/v2/apps/templates"),
    ("POST", "/v2/apps/from-template"),
    ("GET", "/v2/apps/{app_id}/versions"),
    ("GET", "/v2/apps/{app_id}/diff"),
    ("GET", "/v2/apps/compare/{family}"),
    ("GET", "/v2/privacy/summary"),
    ("GET", "/v2/privacy/outbound"),
    ("POST", "/v2/privacy/airplane"),
    ("DELETE", "/v2/data"),
    ("GET", "/v2/mcp/status"),
    ("GET", "/v2/demo/status"),
    ("POST", "/v2/demo/reset"),
}


def test_v2_route_table_is_complete(client):
    paths = client.app.openapi()["paths"]
    declared = {
        (method.upper(), path)
        for path, operations in paths.items()
        if path.startswith("/v2/")
        for method in operations
        if method.upper() in {"GET", "POST", "PATCH", "PUT", "DELETE"}
    }
    assert len(CONTRACT_ROUTES) == len(ROUTES)
    missing = sorted(CONTRACT_ROUTES - declared)
    extra = sorted(declared - CONTRACT_ROUTES)
    assert not missing and not extra, f"missing={missing} extra={extra}"


def test_v1_routes_still_work(client):
    assert client.get("/health").status_code == 200
    assert client.get("/no-existe").json()["error"]["code"] == "not_found"
