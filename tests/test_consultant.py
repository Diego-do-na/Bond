"""Consultor (T092): 20 demo questions, 5 chained conversations, SSE route and privacy.

Figures are checked against sums read straight from the synthetic CSVs (independent of
the parser) or, for categories, against `bond.product.money.summary` (another code
path). No network: live mode uses a fake `llm._send`.
"""
from __future__ import annotations

import csv
import json
from datetime import date
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from bond.agents import consultant
from bond.api.v2 import schemas as s
from bond.core import config, llm, storage
from bond.ingest.pipeline import load_files
from bond.leaks.report import detect_all
from bond.privacy import outbound
from bond.product import agents_registry, money

SYNTHETIC = Path(__file__).resolve().parents[1] / "data" / "synthetic"
PII = json.loads((SYNTHETIC / "expected.json").read_text(encoding="utf-8"))["pii_values"]
PII_VALUES = [v for values in PII.values() for v in values]
CENT = Decimal("0.01")


# --- fixtures ---------------------------------------------------------------------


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


@pytest.fixture()
def client():
    from bond.api.app import create_app

    return TestClient(create_app())


# --- independent figures ----------------------------------------------------------------


def raw_rows():
    """(date, description, charge, credit) straight from the CSV files."""
    rows = []
    for path in sorted(SYNTHETIC.glob("2026-*.csv")):
        with path.open(encoding="utf-8", newline="") as handle:
            lines = list(csv.reader(handle))
        start = next(i for i, row in enumerate(lines) if row[:1] == ["Fecha"]) + 1
        for row in lines[start:]:
            if len(row) < 4 or not row[0].strip():
                continue
            day, month, year = row[0].split("/")
            cell = lambda c: Decimal(c.replace(",", "")) if c.strip() else Decimal("0")  # noqa: E731
            rows.append((date(int(year), int(month), int(day)), row[1].upper(), cell(row[2]), cell(row[3])))
    return rows


def months_of(kind: str, ref: str) -> set[str]:
    if kind == "month":
        return {ref}
    if kind == "quarter":
        q = int(ref[-1])
        return {f"{ref[:4]}-{m:02d}" for m in range(3 * q - 2, 3 * q + 1)}
    return {f"{ref}-{m:02d}" for m in range(1, 13)}


def raw_charges(kind, ref, contains=None):
    months = months_of(kind, ref)
    return sum(
        (c for d, desc, c, _ in raw_rows() if f"{d:%Y-%m}" in months and (contains is None or contains in desc)),
        Decimal("0"),
    ).quantize(CENT)


def raw_count(kind, ref, contains):
    months = months_of(kind, ref)
    return sum(1 for d, desc, c, _ in raw_rows() if f"{d:%Y-%m}" in months and contains in desc and c > 0)


def raw_credits(kind, ref):
    months = months_of(kind, ref)
    return sum((a for d, _, _, a in raw_rows() if f"{d:%Y-%m}" in months), Decimal("0")).quantize(CENT)


def category_amount(kind, ref, category) -> Decimal:
    summary = money.summary(s.Period(kind=kind, ref=ref))
    for row in summary["by_category"]:
        if row["category"] == category:
            return row["amount"]
    return Decimal("0.00")


# --- helpers -------------------------------------------------------------------------


def blocks_of(answer, kind):
    return [b for b in answer["blocks"] if b["type"] == kind]


def metric(answer):
    found = blocks_of(answer, "metric")
    assert found, answer["blocks"]
    return found[0]


def ask(question, conversation_id=None, steps=None):
    answer = consultant.ask(question, conversation_id, on_step=(steps.append if steps is not None else None))
    s.Answer.model_validate(answer.model_dump(mode="json"))  # contract-valid
    return answer.model_dump(mode="json")


def assert_no_pii(text: str):
    low = text.lower()
    for value in PII_VALUES:
        assert value.lower() not in low


# --- 20 demo questions (dry) -----------------------------------------------------------------


def _check_total_month(a):
    assert Decimal(metric(a)["value"]) == raw_charges("month", "2026-11")
    assert Decimal(metric(a)["delta"]) == raw_charges("month", "2026-11") - raw_charges("month", "2026-10")
    assert a["pinnable"]["intent"] == "spend_total"


def _check_food(a):
    assert Decimal(metric(a)["value"]) == category_amount("month", "2026-11", "Comida")
    assert a["pinnable"]["slots"]["category"] == "Comida"
    assert blocks_of(a, "chart")


def _check_uber_oct(a):
    assert Decimal(metric(a)["value"]) == raw_charges("month", "2026-10", "UBER TRIP")
    assert a["pinnable"]["slots"]["merchant"] == "Uber"


def _check_netflix_q4(a):
    assert Decimal(metric(a)["value"]) == raw_charges("quarter", "2026-Q4", "NETFLIX")
    assert a["pinnable"]["slots"]["period"] == {"kind": "quarter", "ref": "2026-Q4"}
    # an open Netflix leak (if the auditor flags it) shows up as a leak card
    netflix_leak = any(lk.merchant == "Netflix" for lk in stored_leaks())
    assert any(b["merchant"] == "Netflix" for b in blocks_of(a, "leak")) == netflix_leak


def _check_compare_months(a):
    m = metric(a)
    assert Decimal(m["value"]) == raw_charges("month", "2026-11")
    assert Decimal(m["delta"]) == raw_charges("month", "2026-11") - raw_charges("month", "2026-10")
    chart = blocks_of(a, "chart")[0]
    assert chart["series"][0]["data"] == [float(raw_charges("month", "2026-11")), float(raw_charges("month", "2026-10"))]
    assert a["pinnable"] is None


def _check_compare_oct_sep(a):
    assert Decimal(metric(a)["value"]) == raw_charges("month", "2026-10")
    assert Decimal(metric(a)["delta"]) == raw_charges("month", "2026-10") - raw_charges("month", "2026-09")


def _check_by_category(a):
    table = blocks_of(a, "table")[0]
    assert sum(Decimal(r["monto"]) for r in table["rows"]) == raw_charges("month", "2026-11")
    for row in table["rows"]:
        assert Decimal(row["monto"]) == category_amount("month", "2026-11", row["categoria"])
    assert blocks_of(a, "chart")[0]["kind"] == "donut"
    assert a["pinnable"]["intent"] == "spend_by_category"


def _check_top_merchants(a):
    table = blocks_of(a, "table")[0]
    amounts = [Decimal(r["monto"]) for r in table["rows"]]
    assert amounts == sorted(amounts, reverse=True) and 1 <= len(amounts) <= 5
    walmart = [r for r in table["rows"] if r["comercio"] == "Walmart"]
    assert walmart and Decimal(walmart[0]["monto"]) == raw_charges("month", "2026-11", "WALMART")
    assert a["pinnable"]["intent"] == "top_merchants"


def _check_income_oct(a):
    assert Decimal(metric(a)["value"]) == raw_credits("month", "2026-10")
    assert a["pinnable"]["slots"]["metric"] == "income"


def _check_balance_nov(a):
    expected = raw_credits("month", "2026-11") - raw_charges("month", "2026-11")
    assert Decimal(metric(a)["value"]) == expected
    assert a["pinnable"]["intent"] == "balance"


def _check_subscriptions(a):
    assert Decimal(metric(a)["value"]) == category_amount("month", "2026-11", "Suscripciones")
    assert blocks_of(a, "leak"), "an open subscription leak should show up"
    assert a["pinnable"]["slots"]["category"] == "Suscripciones"


def _check_upcoming(a):
    table = blocks_of(a, "table")[0]
    expected = [i for i in money.upcoming(30)["items"] if i["amount"] > 0]
    assert len(table["rows"]) == len(expected)
    assert sum(Decimal(r["monto"]) for r in table["rows"]) == sum(i["amount"] for i in expected)
    assert a["pinnable"]["intent"] == "upcoming_charges"


def stored_leaks():
    """Leaks of the run, one per (kind, merchant) as the workspace defines them (last wins)."""
    latest = {}
    for leak in storage.load_leaks("r1"):
        latest[(leak.kind.value, leak.merchant)] = leak
    return list(latest.values())


def _check_leaks(a):
    leaks = stored_leaks()
    assert Decimal(metric(a)["value"]) == sum((lk.annual_amount for lk in leaks), Decimal("0"))
    assert 1 <= len(blocks_of(a, "leak")) <= 3
    assert a["pinnable"]["slots"]["metric"] == "leaks_annual"


def _check_forecast(a):
    expected = next(p for p in money.forecast("expenses")["points"] if p["forecast"] is not None)
    assert Decimal(metric(a)["value"]) == expected["forecast"]
    assert blocks_of(a, "chart")[0]["kind"] == "line"


def _check_anomalies(a):
    rows = blocks_of(a, "table")[0]["rows"]
    assert any(r["comercio"] == "CFE" and r["monto"] == "1350.00" for r in rows)


def _check_super_q3(a):
    assert Decimal(metric(a)["value"]) == category_amount("quarter", "2026-Q3", "Súper")
    assert a["pinnable"]["slots"]["period"] == {"kind": "quarter", "ref": "2026-Q3"}


def _check_uber_count(a):
    m = metric(a)
    assert m["unit"] == "count" and int(m["value"]) == raw_count("month", "2026-11", "UBER TRIP")
    assert a["pinnable"]["slots"]["metric"] == "tx_count"


def _check_spotify_movements(a):
    rows = blocks_of(a, "table")[0]["rows"]
    assert len(rows) == raw_count("month", "2026-11", "SPOTIFY") and len(rows) <= 10
    assert all(r["comercio"] == "Spotify" for r in rows)


def _check_food_trend(a):
    chart = blocks_of(a, "chart")[0]
    assert chart["x"] == [f"2026-{m:02d}" for m in range(6, 12)]
    for month, value in zip(chart["x"], chart["series"][0]["data"]):
        assert Decimal(str(value)).quantize(CENT) == category_amount("month", month, "Comida")


def _check_food_vs_super(a):
    data = blocks_of(a, "chart")[0]["series"][0]["data"]
    assert data == [float(category_amount("month", "2026-11", "Comida")),
                    float(category_amount("month", "2026-11", "Súper"))]


DEMO = [
    ("¿Cuánto gasté este mes?", "spend_total", _check_total_month),
    ("¿Cuánto gasté en comida este mes?", "spend_total", _check_food),
    ("¿Cuánto gasté en Uber en octubre?", "spend_total", _check_uber_oct),
    ("¿Cuánto pagué de Netflix este trimestre?", "spend_total", _check_netflix_q4),
    ("Compara este mes contra el mes pasado", "compare", _check_compare_months),
    ("compara octubre contra septiembre", "compare", _check_compare_oct_sep),
    ("¿En qué gasto más este mes?", "spend_by_category", _check_by_category),
    ("¿Dónde gasté más este mes?", "top_merchants", _check_top_merchants),
    ("¿Cuáles fueron mis ingresos en octubre?", "income_total", _check_income_oct),
    ("¿Cuál es mi balance de noviembre?", "balance", _check_balance_nov),
    ("¿Mis suscripciones?", "subscriptions", _check_subscriptions),
    ("¿Qué cargos vienen?", "upcoming_charges", _check_upcoming),
    ("¿Tengo fugas?", "leaks_summary", _check_leaks),
    ("¿Cuánto voy a gastar el próximo mes?", "forecast", _check_forecast),
    ("¿Hay algo raro este mes?", "anomalies", _check_anomalies),
    ("¿Cuánto gasté en súper el trimestre pasado?", "spend_total", _check_super_q3),
    ("¿Cuántas veces pedí Uber este mes?", "spend_total", _check_uber_count),
    ("Muéstrame mis movimientos de Spotify", "transactions", _check_spotify_movements),
    ("¿Cómo ha ido mi gasto en comida mes a mes?", "spend_trend", _check_food_trend),
    ("Compara comida contra súper este mes", "compare_entities", _check_food_vs_super),
]


@pytest.mark.parametrize("question,intent,check", DEMO, ids=[q for q, _, _ in DEMO])
def test_demo_questions(corpus, question, intent, check):
    steps = []
    answer = ask(question, steps=steps)
    trace = answer["explain"]["trace"]
    assert trace[0]["tool"] == "consultor.parse" and trace[0]["output_summary"] == f"intent={intent}"
    assert len(trace) >= 2, "at least one local tool ran"
    assert steps and steps[0].tool == "consultor.parse" and steps[0].summary.startswith("Entendí")
    assert len(steps) >= 2
    assert blocks_of(answer, "text")[0]["text"]
    assert answer["explain"]["short"] and answer["explain"]["detail"] and answer["explain"]["method"]
    assert answer["tx_refs"] and len(set(answer["tx_refs"])) == len(answer["tx_refs"])
    assert answer["turn_id"] == f"{answer['conversation_id']}-t1"
    check(answer)
    assert_no_pii(json.dumps(answer, ensure_ascii=False))


def test_year_question_matches_raw_total(corpus):
    answer = ask("¿Cuánto gasté en 2026?")
    assert Decimal(metric(answer)["value"]) == raw_charges("year", "2026")


def test_unknown_question_offers_suggestions(corpus):
    answer = ask("hola")
    assert answer["pinnable"] is None
    assert len(blocks_of(answer, "suggestion")) == 4


def test_empty_workspace_answers_without_data():
    answer = ask("¿Cuánto gasté este mes?")
    assert "Todavía no tengo movimientos" in answer["blocks"][0]["text"]
    assert answer["pinnable"] is None and answer["tx_refs"] == []


# --- 5 chained conversations ---------------------------------------------------------------


def test_chain_food_then_last_quarter(corpus):
    first = ask("¿Cuánto gasté en comida este mes?")
    second = ask("¿y el trimestre pasado?", first["conversation_id"])
    assert second["turn_id"] == f"{first['conversation_id']}-t2"
    assert second["pinnable"]["slots"]["category"] == "Comida"
    assert second["pinnable"]["slots"]["period"] == {"kind": "quarter", "ref": "2026-Q3"}
    assert Decimal(metric(second)["value"]) == category_amount("quarter", "2026-Q3", "Comida")


def test_chain_uber_then_netflix(corpus):
    first = ask("¿Cuánto gasté en Uber en octubre?")
    second = ask("¿y en Netflix?", first["conversation_id"])
    assert second["pinnable"]["slots"]["merchant"] == "Netflix"
    assert second["pinnable"]["slots"]["period"] == {"kind": "month", "ref": "2026-10"}
    assert Decimal(metric(second)["value"]) == raw_charges("month", "2026-10", "NETFLIX")


def test_chain_super_then_october_then_previous(corpus):
    first = ask("¿Cuánto gasté en súper en noviembre?")
    cid = first["conversation_id"]
    second = ask("¿y octubre?", cid)
    third = ask("¿y el anterior?", cid)
    assert Decimal(metric(first)["value"]) == category_amount("month", "2026-11", "Súper")
    assert Decimal(metric(second)["value"]) == category_amount("month", "2026-10", "Súper")
    assert Decimal(metric(third)["value"]) == category_amount("month", "2026-09", "Súper")
    assert third["turn_id"] == f"{cid}-t3"


def test_chain_top_merchants_then_last_month(corpus):
    first = ask("¿Dónde gasté más este mes?")
    second = ask("¿y el mes pasado?", first["conversation_id"])
    assert second["pinnable"]["intent"] == "top_merchants"
    assert second["pinnable"]["slots"]["period"] == {"kind": "month", "ref": "2026-10"}
    table = blocks_of(second, "table")[0]
    walmart = [r for r in table["rows"] if r["comercio"] == "Walmart"]
    assert walmart and Decimal(walmart[0]["monto"]) == raw_charges("month", "2026-10", "WALMART")


def test_chain_quarter_then_source_then_previous(corpus):
    first = ask("¿Cuánto gasté este trimestre?")
    cid = first["conversation_id"]
    source = ask("¿De dónde sale?", cid)
    n_charges = sum(1 for d, _, c, _ in raw_rows() if f"{d:%Y-%m}" in months_of("quarter", "2026-Q4") and c > 0)
    assert f"{n_charges} movimientos" in source["blocks"][0]["text"]
    rows = blocks_of(source, "table")[0]["rows"]
    assert 1 <= len(rows) <= 20
    assert source["pinnable"] is None
    assert_no_pii(json.dumps(source, ensure_ascii=False))
    # the "source" turn keeps the context: "anterior" moves the quarter back
    third = ask("¿y el anterior?", cid)
    assert Decimal(metric(third)["value"]) == raw_charges("quarter", "2026-Q3")


# --- persistence and HTTP --------------------------------------------------------------------


def _events(text: str) -> list[tuple[str, dict]]:
    out = []
    for chunk in text.strip().split("\n\n"):
        lines = dict(line.split(": ", 1) for line in chunk.strip().splitlines())
        out.append((lines["event"], json.loads(lines["data"])))
    return out


def test_post_ask_streams_steps_answer_done(client, corpus):
    response = client.post("/v2/ask", json={"question": "¿Cuánto gasté en comida este mes?"})
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/event-stream")
    events = _events(response.text)
    names = [e for e, _ in events]
    assert names[0] == "step" and names[-1] == "done" and names.count("answer") == 1
    assert names.index("answer") == len(names) - 2
    for name, data in events:
        if name == "step":
            s.AskStep.model_validate(data)
            assert data["agent"] == "consultor"
    answer = s.Answer.model_validate(dict(events)["answer"])

    chained = client.post("/v2/ask", json={"question": "¿y el trimestre pasado?",
                                            "conversation_id": answer.conversation_id})
    second = s.Answer.model_validate(dict(_events(chained.text))["answer"])
    assert second.turn_id == f"{answer.conversation_id}-t2"

    listing = client.get("/v2/conversations").json()
    s.ConversationList.model_validate(listing)
    assert listing["items"][0]["id"] == answer.conversation_id
    assert listing["items"][0]["turns_count"] == 2
    assert listing["items"][0]["last_question"] == "¿y el trimestre pasado?"

    conversation = client.get(f"/v2/conversations/{answer.conversation_id}").json()
    s.Conversation.model_validate(conversation)
    assert [t["turn_id"] for t in conversation["turns"]] == [answer.turn_id, second.turn_id]


def test_conversation_not_found(client, corpus):
    assert client.get("/v2/conversations/cv-nope").status_code == 404
    response = client.post("/v2/ask", json={"question": "hola", "conversation_id": "cv-nope"})
    assert response.status_code == 404 and response.json()["error"]["code"] == "not_found"
    assert client.post("/v2/ask", json={"question": ""}).status_code == 422


def test_paused_consultor_streams_error(client, corpus):
    agents_registry.pause("consultor")
    events = _events(client.post("/v2/ask", json={"question": "¿Cuánto gasté?"}).text)
    assert [e for e, _ in events] == ["error", "done"]
    assert events[0][1]["error"]["code"] == "agent_paused"
    agents_registry.resume("consultor")
    events = _events(client.post("/v2/ask", json={"question": "¿Cuánto gasté?"}).text)
    assert "answer" in [e for e, _ in events]


def test_registry_records_consultor_activity(corpus):
    ask("¿Cuánto gasté este mes?")
    types = [e["type"] for e in agents_registry.activity(agent="consultor")]
    assert {"started", "decision", "finished"} <= set(types)
    assert agents_registry.agent_info("consultor")["metrics"]["decisions"] >= 1


# --- privacy ------------------------------------------------------------------------------


PII_QUESTION = ("¿Cuánto gasté en comida con MARIA GOMEZ RUIZ (maria.gomez@example.com, tel 3312345678, "
                "CLABE 012180001234567897)?")


def test_dry_question_is_stored_redacted(corpus):
    answer = ask(PII_QUESTION)
    assert Decimal(metric(answer)["value"]) == category_amount("month", "2026-11", "Comida")
    conversation = consultant.get_conversation(answer["conversation_id"])
    stored = conversation["turns"][0]["question"]
    assert_no_pii(stored + conversation["title"])
    assert "[NOMBRE]" in stored and "[EMAIL]" in stored
    assert_no_pii(json.dumps(answer, ensure_ascii=False))


def test_source_of_income_shows_only_redacted_descriptions(corpus):
    first = ask("¿Cuáles fueron mis ingresos en noviembre?")
    source = ask("¿De dónde sale?", first["conversation_id"])
    rows = blocks_of(source, "table")[0]["rows"]
    assert any(r["descripcion"] == "[DESCRIPCION_TACHADA]" for r in rows)  # DEPOSITO <name>
    assert_no_pii(json.dumps(first, ensure_ascii=False) + json.dumps(source, ensure_ascii=False))


def _usage():
    return SimpleNamespace(input_tokens=10, output_tokens=5, cache_read_input_tokens=0, cache_creation_input_tokens=0)


def _tool_use(i, name, args):
    return SimpleNamespace(type="tool_use", id=f"tu{i}", name=name, input=args)


@pytest.fixture()
def live(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-test-not-a-real-key")
    config.reset_settings()
    assert config.get_settings().llm_mode == "live"
    sent: list[str] = []
    script: list = []

    def fake_send(api_key, request):
        sent.append(json.dumps(request, ensure_ascii=False, default=str))
        if not script:
            raise AssertionError("unexpected call")
        item = script.pop(0)
        if isinstance(item, Exception):
            raise item
        return item

    monkeypatch.setattr(llm, "_send", fake_send)
    return SimpleNamespace(sent=sent, script=script)


def test_live_sends_only_redacted_text_to_claude(corpus, live):
    pii_ids = [t.id for t in corpus.transactions
               if any(v.lower() in t.description.lower() for v in PII_VALUES)]
    assert len(pii_ids) >= 6
    year = {"kind": "year", "ref": "2026"}
    calls = [
        ("transactions", {"filters": {"ids": pii_ids}, "limit": 20}),
        ("transactions", {"filters": {"sign": "credit", "period": year}, "limit": 20}),
        ("income", {"period": year}),
        ("top_merchants", {"period": year, "n": 20}),
        ("compare", {"period_a": year, "period_b": {"kind": "year", "ref": "2025"}, "by": "merchant"}),
        ("leaks_summary", {}),
        ("upcoming", {"days": 45}),
        ("anomalies", {"period": year}),
        ("spend", {"metric": "spend", "category": "Comida", "period": {"kind": "month", "ref": "2026-11"}}),
    ]
    live.script.append(SimpleNamespace(content=[_tool_use(i, n, a) for i, (n, a) in enumerate(calls)],
                                       usage=_usage(), stop_reason="tool_use"))
    live.script.append(SimpleNamespace(content=[SimpleNamespace(type="text", text="Gastaste poco en comida.")],
                                       usage=_usage(), stop_reason="end_turn"))
    steps = []
    answer = ask(PII_QUESTION, steps=steps)

    assert len(live.sent) == 2
    blob = "\n".join(live.sent)
    assert_no_pii(blob)
    assert "[NOMBRE]" in blob and "[EMAIL]" in blob
    assert "tool_result" in live.sent[1]
    # the text is Claude's; the figures are rebuilt locally from its last tool call
    assert answer["blocks"][0] == {"type": "text", "text": "Gastaste poco en comida.", "tx_refs": answer["blocks"][0]["tx_refs"]}
    assert Decimal(metric(answer)["value"]) == category_amount("month", "2026-11", "Comida")
    assert answer["pinnable"]["slots"]["category"] == "Comida"
    assert "Claude" in answer["explain"]["method"]
    assert any(st.tool == "consultor.transactions" for st in steps)
    assert_no_pii(json.dumps(answer, ensure_ascii=False))
    # every live send is in the outbound log, already redacted
    assert outbound.summary()["outbound_count"] >= 2
    assert_no_pii(json.dumps(outbound.entries(), ensure_ascii=False, default=str))


def test_live_failure_falls_back_to_dry(corpus, live):
    live.script.append(RuntimeError("boom"))
    steps = []
    answer = ask("¿Cuánto gasté en comida este mes?", steps=steps)
    assert len(live.sent) == 1
    assert any(st.tool == "consultor.fallback" for st in steps)
    assert Decimal(metric(answer)["value"]) == category_amount("month", "2026-11", "Comida")
    assert "reglas" in answer["explain"]["method"]


def test_airplane_mode_never_calls_claude(corpus, live):
    outbound.set_airplane(True, persist=False)
    try:
        answer = ask("¿Cuánto gasté en comida este mes?")
    finally:
        outbound.set_airplane(False, persist=False)
    assert live.sent == []
    assert "Modo avión" in answer["explain"]["detail"]
    assert Decimal(metric(answer)["value"]) == category_amount("month", "2026-11", "Comida")


def test_budget_exhausted_answers_in_dry(corpus, live):
    agents_registry.set_budget("consultor", 0)
    answer = ask("¿Cuánto gasté en comida este mes?")
    assert live.sent == []
    assert "presupuesto" in answer["explain"]["detail"]


# --- parser units ------------------------------------------------------------------------------


@pytest.mark.parametrize("question,kind,ref", [
    ("cuánto gasté en octubre", "month", "2026-10"),
    ("cuánto gasté en diciembre", "month", "2025-12"),
    ("gasto del tercer trimestre", "quarter", "2026-Q3"),
    ("gasto de este año", "year", "2026"),
    ("gasto del año pasado", "year", "2025"),
    ("gasto de marzo de 2026", "month", "2026-03"),
])
def test_parser_periods(question, kind, ref):
    plan = consultant.parse(question, date(2026, 11, 30))
    assert (plan.period.kind, plan.period.ref) == (kind, ref)


def test_parser_amount_is_not_a_year():
    plan = consultant.parse("¿gasté más de 2000 en comida?", date(2026, 11, 30))
    assert plan.period.ref == "2026-11" and plan.category == "Comida"


def test_redact_question_masks_names_but_keeps_merchants():
    text = consultant.redact_question("¿Cuánto le pagué a Juan Perez Lopez por Uber Eats?")
    assert "Juan" not in text and "[NOMBRE]" in text and "Uber Eats" in text
