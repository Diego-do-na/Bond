"""Proactive proposals (T096): each kind with data/synthetic, dedupe, suppression, accept. No network."""
from __future__ import annotations

from collections import Counter
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from bond.agents.auditor import detect_with_v2
from bond.api.v2.schemas import Proposal
from bond.core import config, storage
from bond.core.ledger import Ledger
from bond.ingest.pipeline import load_files
from bond.insights import anomalies as anom, upcoming
from bond.product import agents_registry, custom_agents, proposals, scheduler, workspace as ws
from bond.product.tables import (
    AgentConfigRow, ConversationRow, ConversationTurnRow, ProposalRow, ProposalSuppressionRow,
)

SYNTHETIC = Path(__file__).resolve().parents[1] / "data" / "synthetic"
NOW = datetime(2026, 12, 11, 9, 0, tzinfo=UTC)


@pytest.fixture(autouse=True)
def isolated(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    for key in ("ANTHROPIC_API_KEY", "BOND_HOST_URL", "BOND_HOST_TOKEN", "BOND_AIRPLANE"):
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setenv("OLLAMA_URL", "http://127.0.0.1:9")
    config.reset_settings()
    Ledger.get().reset()
    storage.init_db(f"sqlite:///{tmp_path / 'proposals.db'}")
    agents_registry.reset_runtime()
    custom_agents.reset_runtime()
    yield
    scheduler.unregister_callback("weekly", proposals._weekly)
    scheduler.unregister_callback("weekly", custom_agents._weekly)
    config.reset_settings()
    Ledger.get().reset()


@pytest.fixture()
def client():
    from bond.api.app import create_app

    return TestClient(create_app())


@pytest.fixture()
def synthetic():
    result = load_files(sorted(SYNTHETIC.glob("2026-*.csv")))
    storage.save_run("r1", status="done")
    storage.save_transactions("r1", result.transactions)
    storage.save_leaks("r1", detect_with_v2(result.transactions))
    return ws.transactions()


def _rows():
    with storage._transaction() as session:
        return [(r.id, r.kind, r.key, r.status) for r in session.scalars(select(ProposalRow))]


def _ask(conversation: str, n: int, intent: str, slots: dict, days_ago: int = 1):
    created = (NOW - timedelta(days=days_ago)).replace(tzinfo=None)
    with storage._transaction() as session:
        if session.get(ConversationRow, conversation) is None:
            session.add(ConversationRow(id=conversation, title="t"))
        for i in range(n):
            session.add(ConversationTurnRow(
                id=f"{conversation}-t{i}", conversation_id=conversation, position=i, question="q",
                answer_json="{}", context={"intent": intent, "slots": slots}, created_at=created,
            ))


def _top_merchant(txs) -> str:
    totals = Counter()
    for t in txs:
        if t.amount > 0 and t.merchant:
            totals[t.merchant] += 1
    return totals.most_common(1)[0][0]


# --- one test per kind -------------------------------------------------------------


def test_upcoming_charge_for_open_leak_within_seven_days(synthetic):
    leaks = ws.leaks()
    charges = [c for c in upcoming.charges(synthetic, days=45, leaks=[l for l, _ in leaks]) if c.is_leak]
    assert charges, "synthetic data must have an upcoming leak charge"
    target = charges[0]
    today = target.date - timedelta(days=3)
    found = proposals.upcoming_charge(synthetic, leaks, today)
    mine = [c for c in found if c["payload"]["leak_id"] == target.leak_id]
    assert len(mine) == 1
    c = mine[0]
    assert c["kind"] == "upcoming_charge"
    assert c["key"] == f"upcoming_charge:{target.leak_id}:{target.date.isoformat()}"
    assert c["payload"]["date"] == target.date.isoformat()
    assert c["payload"]["amount"] == f"{target.amount:.2f}"
    # outside the 7 day window: nothing for that charge
    far = proposals.upcoming_charge(synthetic, leaks, target.date - timedelta(days=10))
    assert all(x["payload"]["leak_id"] != target.leak_id or x["payload"]["date"] != target.date.isoformat()
               for x in far)


def test_upcoming_charge_skips_resolved_leaks(synthetic):
    from bond.product.tables import LeakStateRow

    leaks = ws.leaks()
    target = next(c for c in upcoming.charges(synthetic, days=45, leaks=[l for l, _ in leaks]) if c.is_leak)
    with storage._transaction() as session:
        session.add(LeakStateRow(leak_id=target.leak_id, status="resolved"))
    today = target.date - timedelta(days=2)
    found = proposals.upcoming_charge(synthetic, ws.leaks(), today)
    assert all(c["payload"]["leak_id"] != target.leak_id for c in found)


def test_anomaly_in_latest_period(synthetic):
    flagged = anom.anomalies(synthetic, by="merchant")
    assert flagged, "synthetic data has an anomalous charge (CFE)"
    top = flagged[0]
    found = proposals.anomaly(synthetic, top.date)
    assert any(c["payload"]["tx_id"] == top.tx_id for c in found)
    c = next(c for c in found if c["payload"]["tx_id"] == top.tx_id)
    assert c["kind"] == "anomaly" and c["key"] == f"anomaly:{top.tx_id}"
    assert c["payload"]["amount"] == f"{top.amount:.2f}"
    # a month with no anomalies yields nothing for that tx
    other = top.date - timedelta(days=120)
    assert all(x["payload"]["tx_id"] != top.tx_id for x in proposals.anomaly(synthetic, other))


def test_new_leak_after_a_run(synthetic):
    first = proposals.new_leak()
    assert 0 < len(first) <= proposals.MAX_NEW_LEAKS
    assert all(c["kind"] == "new_leak" and c["payload"]["leak_id"] for c in first)
    # a second run that finds the same leaks proposes nothing new
    storage.save_run("r2", status="done")
    storage.save_transactions("r2", synthetic)
    storage.save_leaks("r2", [leak for leak, _ in ws.leaks()])
    with storage._transaction() as session:
        session.get(storage.Run, "r2").created_at = datetime.now(UTC) + timedelta(minutes=5)
    assert proposals.new_leak() == []


def test_budget_at_eighty_percent():
    with storage._transaction() as session:
        session.add(AgentConfigRow(agent_id="auditor", budget_tokens=1000, used_tokens=850, budget_month=f"{NOW:%Y-%m}"))
        session.add(AgentConfigRow(agent_id="builder", budget_tokens=1000, used_tokens=300, budget_month=f"{NOW:%Y-%m}"))
    found = proposals.budget(NOW)
    assert [c["payload"]["agent_id"] for c in found] == ["auditor"]
    assert found[0]["key"] == "budget:auditor:2026-12"
    assert found[0]["payload"]["used_pct"] == 0.85


def test_create_agent_after_three_questions_in_14_days(synthetic):
    merchant = _top_merchant(synthetic)
    _ask("cv-a", 3, "spend_total", {"merchant": merchant, "category": None})
    found = proposals.create_agent(synthetic, NOW)
    assert len(found) == 1
    c = found[0]
    assert c["kind"] == "create_agent"
    assert f"Veo que preguntas seguido por {merchant}" in c["title"]
    spec = c["payload"]["spec"]
    assert spec["condition"]["metric"] == "merchant_spend" and spec["condition"]["target"] == merchant
    assert spec["condition"]["op"] == "gt" and spec["trigger"] == "on_upload" and spec["effect"] == "notify"
    threshold = Decimal(spec["condition"]["threshold"])
    assert threshold >= 100 and threshold % 100 == 0
    assert proposals.suggested_threshold(synthetic, merchant=merchant) == threshold
    assert f"${threshold:,.2f}" in c["title"]


def test_create_agent_needs_three_recent_questions(synthetic):
    merchant = _top_merchant(synthetic)
    _ask("cv-a", 2, "spend_total", {"merchant": merchant})
    assert proposals.create_agent(synthetic, NOW) == []
    _ask("cv-old", 5, "spend_total", {"merchant": merchant}, days_ago=30)
    assert proposals.create_agent(synthetic, NOW) == []
    _ask("cv-b", 1, "top_merchants", {"merchant": merchant})  # same slot, another intent: 3 total
    assert len(proposals.create_agent(synthetic, NOW)) == 1


def test_threshold_is_p75_of_monthly_spend_rounded_to_hundreds():
    from tests.helpers import tx

    txs = [tx("2026-06-05", 1000, "UBER A", "Uber"), tx("2026-07-05", 1200, "UBER B", "Uber"),
           tx("2026-08-05", 1400, "UBER C", "Uber"), tx("2026-09-05", 1840, "UBER D", "Uber")]
    # monthly [1000, 1200, 1400, 1840]; p75 = 1400 + 0.25 * 440 = 1510 -> 1500
    assert proposals.suggested_threshold(txs, merchant="Uber") == Decimal("1500.00")
    assert proposals.suggested_threshold(txs, merchant="Nadie") is None


# --- store, dedupe, suppression ----------------------------------------------------


def test_generate_dedupes_by_key(synthetic):
    first = proposals.generate(NOW)
    assert first
    assert proposals.generate(NOW) == []
    keys = [k for _, _, k, _ in _rows()]
    assert len(keys) == len(set(keys))
    assert {p.kind for p in first} <= set(proposals.KINDS)


def test_every_kind_is_stored_with_synthetic_and_conversations(synthetic):
    leaks = ws.leaks()
    charge = next(c for c in upcoming.charges(synthetic, days=45, leaks=[l for l, _ in leaks]) if c.is_leak)
    spike = anom.anomalies(synthetic, by="merchant")[0]
    merchant = _top_merchant(synthetic)
    _ask("cv-a", 3, "spend_total", {"merchant": merchant})
    with storage._transaction() as session:
        session.add(AgentConfigRow(agent_id="auditor", budget_tokens=1000, used_tokens=900, budget_month=f"{NOW:%Y-%m}"))
    candidates = (
        proposals.upcoming_charge(synthetic, leaks, charge.date - timedelta(days=2))
        + proposals.anomaly(synthetic, spike.date)
        + proposals.new_leak() + proposals.budget(NOW) + proposals.create_agent(synthetic, NOW)
    )
    stored = proposals._store(candidates, NOW)
    assert {p.kind for p in stored} == set(proposals.KINDS)
    assert all(isinstance(p, Proposal) for p in stored)


def test_dismiss_without_suppress_snoozes_then_returns(synthetic):
    merchant = _top_merchant(synthetic)
    _ask("cv-a", 3, "spend_total", {"merchant": merchant})
    [created] = [p for p in proposals.generate(NOW) if p.kind == "create_agent"]
    proposals.dismiss(created.id)
    assert all(p.kind != "create_agent" for p in proposals.generate(NOW))
    with storage._transaction() as session:
        row = session.get(ProposalRow, created.id)
        row.created_at = (NOW - timedelta(days=proposals.SNOOZE_DAYS + 1)).replace(tzinfo=None)
    assert any(p.kind == "create_agent" for p in proposals.generate(NOW))


def test_suppress_prevents_reappearing(synthetic):
    merchant = _top_merchant(synthetic)
    _ask("cv-a", 3, "spend_total", {"merchant": merchant})
    [created] = [p for p in proposals.generate(NOW) if p.kind == "create_agent"]
    key = next(k for i, _, k, _ in _rows() if i == created.id)
    proposals.dismiss(created.id, suppress=True)
    with storage._transaction() as session:
        assert session.get(ProposalSuppressionRow, key).kind == "create_agent"
        # even long after the snooze window it stays away
        session.get(ProposalRow, created.id).created_at = datetime(2020, 1, 1)
    assert all(p.kind != "create_agent" for p in proposals.generate(NOW))
    assert [r for r in _rows() if r[2] == key and r[3] == "open"] == []


def test_closed_and_unknown_proposals():
    with pytest.raises(proposals.ProposalNotFound):
        proposals.accept("pr-nope")
    with pytest.raises(proposals.ProposalNotFound):
        proposals.dismiss("pr-nope")


# --- accept ------------------------------------------------------------------------


def test_accept_create_agent_makes_a_paused_agent(synthetic):
    merchant = _top_merchant(synthetic)
    _ask("cv-a", 3, "spend_total", {"merchant": merchant})
    [created] = [p for p in proposals.generate(NOW) if p.kind == "create_agent"]
    result = proposals.accept(created.id)
    agent_id = result["agent_id"]
    assert custom_agents.exists(agent_id) and result["paused"] is True
    assert agents_registry.check_gate(agent_id) == "paused"
    assert custom_agents.agent_info(agent_id)["status"] == "paused"
    assert custom_agents.get_spec(agent_id).condition.target == merchant
    with pytest.raises(proposals.ProposalClosed):
        proposals.accept(created.id)
    # an agent on that target now exists: no new suggestion
    _ask("cv-c", 3, "spend_total", {"merchant": merchant})
    assert proposals.create_agent(synthetic, NOW) == []


def test_accept_upcoming_charge_returns_leak_to_open(synthetic):
    leaks = ws.leaks()
    charge = next(c for c in upcoming.charges(synthetic, days=45, leaks=[l for l, _ in leaks]) if c.is_leak)
    [stored] = [p for p in proposals._store(
        [c for c in proposals.upcoming_charge(synthetic, leaks, charge.date - timedelta(days=1))
         if c["payload"]["leak_id"] == charge.leak_id], NOW)]
    result = proposals.accept(stored.id)
    assert result["leak_id"] == charge.leak_id
    assert result["route"] == f"#/fugas/{charge.leak_id}"
    assert stored.title.startswith("Mañana se cobra")


# --- API ---------------------------------------------------------------------------


def test_api_list_accept_dismiss_and_suppress(client, synthetic):
    merchant = _top_merchant(synthetic)
    _ask("cv-a", 3, "spend_total", {"merchant": merchant})
    # the API regenerates against the real clock: make the asks recent
    with storage._transaction() as session:
        for turn in session.scalars(select(ConversationTurnRow)):
            turn.created_at = datetime.now(UTC).replace(tzinfo=None) - timedelta(days=1)
    listed = client.get("/v2/proposals")
    assert listed.status_code == 200, listed.text
    items = listed.json()["items"]
    kinds = {i["kind"] for i in items}
    assert "create_agent" in kinds and "new_leak" in kinds
    assert all(set(i) >= {"id", "kind", "title", "body", "cta", "payload", "created_at"} for i in items)

    agent = next(i for i in items if i["kind"] == "create_agent")
    accepted = client.post(f"/v2/proposals/{agent['id']}/accept")
    assert accepted.status_code == 200
    body = accepted.json()
    assert body["status"] == "accepted" and body["result"]["agent_id"].startswith("ag-")
    assert client.post(f"/v2/proposals/{agent['id']}/accept").status_code == 409

    leak = next(i for i in items if i["kind"] == "new_leak")
    dismissed = client.post(f"/v2/proposals/{leak['id']}/dismiss", json={"suppress": True})
    assert dismissed.status_code == 200 and dismissed.json()["status"] == "dismissed"
    again = client.get("/v2/proposals").json()["items"]
    assert leak["id"] not in {i["id"] for i in again}
    assert all(i["payload"].get("leak_id") != leak["payload"]["leak_id"] or i["kind"] != "new_leak" for i in again)
    with storage._transaction() as session:
        assert session.scalar(select(ProposalSuppressionRow.key)) is not None

    plain = client.post(f"/v2/proposals/{items[-1]['id']}/dismiss")
    assert plain.status_code in (200, 409)
    assert client.post("/v2/proposals/pr-missing/accept").status_code == 404
    assert client.post("/v2/proposals/pr-missing/dismiss", json={"suppress": False}).status_code == 404


def test_api_empty_workspace(client):
    response = client.get("/v2/proposals")
    assert response.status_code == 200 and response.json() == {"items": []}
    assert proposals.sync_weekly() is False


def test_weekly_callback_registered_only_with_data(synthetic):
    from bond.product import scheduler as sched

    assert proposals.sync_weekly() is True
    assert proposals._weekly in sched._callbacks.get("weekly", [])
    proposals.regenerate()
    assert _rows()
