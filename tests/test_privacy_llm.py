import json
import logging

import pytest

from bond.core import ollama
from bond.privacy.llm_redact import BATCH_SIZE, PROMPT, needs_llm, redact_batch

LINE = "TRANSF DE JUAN PEREZ LOPEZ $1,500.00 05/06/2026"
REDACTED = "TRANSF DE [NOMBRE] $1,500.00 05/06/2026"


@pytest.fixture
def answer(monkeypatch):
    """Make `ollama.generate` return the given value (or call it); record prompts."""
    prompts: list[str] = []

    def install(reply):
        def fake(prompt, **kwargs):
            prompts.append(prompt)
            return reply(prompt) if callable(reply) else reply

        monkeypatch.setattr(ollama, "generate", fake)
        return prompts

    return install


def test_valid_answer_redacts_and_counts(answer):
    prompts = answer(json.dumps([REDACTED, "ENVIO A [NOMBRE] EN [DIRECCION]"]))
    result = redact_batch([LINE, "ENVIO A ANA RUIZ EN CALLE ROBLE"])
    assert result == [REDACTED, "ENVIO A [NOMBRE] EN [DIRECCION]"]
    assert result.counts == {"[NOMBRE]": 2, "[DIRECCION]": 1}
    assert result.llm_used
    assert prompts[0].startswith(PROMPT + "\n")
    assert json.loads(prompts[0].split("\n", 1)[1])[0] == LINE


def test_code_fence_is_tolerated(answer):
    answer(f"```json\n{json.dumps([REDACTED])}\n```")
    assert redact_batch([LINE]) == [REDACTED]


@pytest.mark.parametrize(
    "reply",
    [
        None,
        "no puedo ayudar",
        "[no es json]",
        json.dumps([REDACTED, "sobra"]),
        json.dumps([]),
        json.dumps({"a": 1}),
    ],
)
def test_bad_answer_keeps_input(answer, reply):
    answer(reply)
    result = redact_batch([LINE])
    assert result == [LINE]
    assert result.counts == {}
    assert not result.llm_used


@pytest.mark.parametrize(
    "output",
    [
        "TRANSF DE [NOMBRE] $1,500.01 05/06/2026",  # amount changed
        "TRANSF DE [NOMBRE] 1,500.00 05/06/2026",  # $ dropped
        "TRANSF DE [NOMBRE] $1,500.00",  # date dropped
        "TRANSF DE CARLOS SOTO $1,500.00 05/06/2026",  # invented text
        "",
        None,
        7,
    ],
)
def test_invalid_element_keeps_input(answer, output):
    answer(json.dumps([output]))
    result = redact_batch([LINE])
    assert result == [LINE]
    assert result.counts == {}


def test_lost_placeholder_keeps_input(answer):
    line = "SPEI A ANA RUIZ [CLABE]"
    answer(json.dumps(["SPEI A [NOMBRE]"]))
    assert redact_batch([line]) == [line]


def test_one_bad_element_does_not_discard_the_rest(answer):
    answer(json.dumps(["PAGO A [NOMBRE] 1", "PAGO A [NOMBRE]"]))
    result = redact_batch(["PAGO A ANA RUIZ 1", "PAGO A LUIS SOTO 2"])
    assert result == ["PAGO A [NOMBRE] 1", "PAGO A LUIS SOTO 2"]
    assert result.counts == {"[NOMBRE]": 1}


def test_batches_of_at_most_twelve(answer):
    sizes: list[int] = []

    def reply(prompt):
        batch = json.loads(prompt.split("\n", 1)[1])
        sizes.append(len(batch))
        if len(sizes) == 2:
            return None
        return json.dumps([line.replace("ANA RUIZ", "[NOMBRE]") for line in batch])

    answer(reply)
    lines = [f"PAGO A ANA RUIZ {i}" for i in range(2 * BATCH_SIZE + 1)]
    result = redact_batch(lines)
    assert sizes == [12, 12, 1]
    assert result[0] == "PAGO A [NOMBRE] 0"
    assert result[12:24] == lines[12:24]
    assert result[24] == "PAGO A [NOMBRE] 24"
    assert result.counts == {"[NOMBRE]": 13}


def test_empty_input_does_not_call_the_model(answer):
    prompts = answer(None)
    assert redact_batch([]) == []
    assert prompts == []


def test_logs_never_include_descriptions(answer, caplog):
    answer(None)
    with caplog.at_level(logging.DEBUG):
        redact_batch([LINE])
    assert "JUAN" not in caplog.text


@pytest.mark.parametrize(
    "description",
    [
        "TRANSF DE JUAN PEREZ LOPEZ",
        "SPEI A Maria Gómez",
        "ABONO JUAN DE LA CRUZ",
        "PAGO PEREZ/JUAN",
        "NETFLIX JUAN PEREZ",
    ],
)
def test_needs_llm_true(description):
    assert needs_llm(description)


@pytest.mark.parametrize(
    "description",
    [
        "NETFLIX.COM",
        "SMART FIT",
        "MERCADO LIBRE",
        "SPORTS WORLD 123",
        "COMPRA TDC CAJERO RETIRO",
        "DEPÓSITO REF 123456",
        "SPEI CLABE [CLABE]",
        "pago de la renta",
        "",
    ],
)
def test_needs_llm_false(description):
    assert not needs_llm(description)
