import re
import textwrap

import pytest

from bond.core import config, llm
from bond.replace import generator
from bond.replace.examples.cotizador import get_example
from bond.replace.generator import PROMPT_TEMPLATE, build_prompt, propose_spec
from bond.replace.validator import assert_valid

ID_RE = re.compile(r"^cotizaciones_[0-9a-f]{6}$")


@pytest.fixture
def dry_mode(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)  # a developer's real .env must not turn this live
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    config.reset_settings()
    yield
    config.reset_settings()


@pytest.fixture
def live_mode(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key-not-real")
    config.reset_settings()
    yield
    config.reset_settings()


def fake_complete(monkeypatch, answers):
    """Replace llm.complete: each call pops the next answer (dict or exception)."""
    calls = []

    def complete(prompt, **kwargs):
        calls.append({"prompt": prompt, **kwargs})
        answer = answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return llm.LLMResult(json=answer)

    monkeypatch.setattr(llm, "complete", complete)
    return calls


def valid_answer():
    spec = get_example("cotizaciones").model_dump(mode="json")
    spec["seed"] = {}  # what structured output can actually return
    spec["name"] = "Cotizador del taller"
    return spec


def invalid_answer():
    spec = valid_answer()
    spec["tables"][0]["name"] = "Clientes Ñ"  # not snake_case
    return spec


def test_dry_returns_valid_example_with_unique_id(dry_mode, monkeypatch):
    monkeypatch.setattr(llm, "complete", lambda *a, **k: pytest.fail("dry mode must not call the model"))
    a = propose_spec("cotizaciones", {"merchant": "Alegra"}, run_id="r1")
    b = propose_spec("cotizaciones", {"merchant": "Alegra"}, run_id="r1")
    assert_valid(a)
    assert ID_RE.match(a.id) and ID_RE.match(b.id) and a.id != b.id
    assert a.version == 1 and a.tables == get_example("cotizaciones").tables
    assert a.seed == get_example("cotizaciones").seed


def test_dry_other_families(dry_mode):
    for family in ("agenda", "inventario", "crm", "formularios"):
        spec = propose_spec(family, {}, run_id=None)
        assert_valid(spec)
        assert spec.id.startswith(f"{family}_")


def test_unknown_family_raises(dry_mode):
    with pytest.raises(ValueError):
        propose_spec("no_existe", {}, run_id=None)


def test_live_invalid_twice_retries_then_falls_back(live_mode, monkeypatch):
    calls = fake_complete(monkeypatch, [invalid_answer(), invalid_answer()])
    spec = propose_spec("cotizaciones", {"merchant": "Alegra", "business": "imprenta"}, run_id="r2")
    assert len(calls) == 2
    assert_valid(spec)
    assert ID_RE.match(spec.id) and spec.name == "Cotizador"  # the example, not the model's answer
    first, second = calls
    assert first["tier"] == "heavy" and first["already_redacted"] is True and first["agent"] == "builder"
    assert first["json_schema"]["title"] == "MiniAppSpec" and first["run_id"] == "r2"
    assert "se rechazó" not in first["prompt"]
    assert "se rechazó" in second["prompt"] and "snake_case" in second["prompt"]


def test_live_valid_after_retry_keeps_answer_with_our_id(live_mode, monkeypatch):
    answer = valid_answer()
    answer["id"] = "x; drop table"  # never trusted: the id ends up in SQL table names
    answer["version"] = 7
    calls = fake_complete(monkeypatch, [invalid_answer(), answer])
    spec = propose_spec("cotizaciones", {"merchant": "Alegra"}, run_id="r3")
    assert len(calls) == 2
    assert spec.name == "Cotizador del taller"
    assert ID_RE.match(spec.id) and spec.version == 1
    # The model cannot send seed rows; the example's ones are carried over.
    assert spec.seed == get_example("cotizaciones").seed
    assert_valid(spec)


def test_live_unparseable_answer_is_retried(live_mode, monkeypatch):
    calls = fake_complete(monkeypatch, [{"tables": "nope"}, valid_answer()])
    spec = propose_spec("cotizaciones", {}, run_id=None)
    assert len(calls) == 2 and spec.name == "Cotizador del taller"


def test_live_api_failure_falls_back_without_retry(live_mode, monkeypatch):
    calls = fake_complete(monkeypatch, [llm.LLMError("boom")])
    spec = propose_spec("cotizaciones", {}, run_id=None)
    assert len(calls) == 1 and spec.name == "Cotizador"
    assert_valid(spec)


def test_seed_not_carried_when_tables_change(live_mode, monkeypatch):
    answer = valid_answer()
    # Drop "clientes": cotizaciones.cliente must go too, and its seed can't refer to missing rows.
    answer["tables"] = [t for t in answer["tables"] if t["name"] != "clientes"]
    for table in answer["tables"]:
        table["fields"] = [f for f in table["fields"] if f.get("ref_table") != "clientes"]
    answer["views"] = [v for v in answer["views"] if v["table"] != "clientes"]
    for view in answer["views"]:
        if view["columns"]:
            view["columns"] = [c for c in view["columns"] if c != "cliente"]
    fake_complete(monkeypatch, [answer])
    spec = propose_spec("cotizaciones", {}, run_id=None)
    assert_valid(spec)
    assert "clientes" not in spec.seed and "cotizaciones" not in spec.seed  # old rows still name "cliente"
    assert spec.seed["productos"] == get_example("cotizaciones").seed["productos"]


def test_prompt_has_context_example_and_rules():
    prompt = build_prompt("cotizaciones", {"merchant": "Alegra", "business": "imprenta"},
                          get_example("cotizaciones"))
    assert "Servicio que reemplaza: Alegra" in prompt and "Giro del negocio: imprenta" in prompt
    assert "Notas: no se sabe" in prompt
    assert '"name": "partidas"' in prompt and "sum(partidas.total)" in prompt
    assert "laesquina" not in prompt  # the example's seed is not sent
    assert "seed: deja {}." in prompt


def test_docstring_shows_the_full_prompt():
    after = generator.__doc__.split("as JSON without its seed)::\n", 1)[1]
    block = []
    for line in after.splitlines():
        if line.strip() and not line.startswith("    "):
            break  # end of the indented literal block
        block.append(line)
    assert textwrap.dedent("\n".join(block)).strip() == PROMPT_TEMPLATE.strip()
