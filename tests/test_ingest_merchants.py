import re
from pathlib import Path

import pytest

from bond.ingest.merchants import MERCHANTS, OPTIONAL_CATEGORIES, classify, is_optional


def test_catalog_size():
    assert len(MERCHANTS) >= 40


@pytest.mark.parametrize("desc,canonical,category", [
    ("NETFLIX.COM 866-579-7172", "Netflix", "streaming"),
    ("SPOTIFY P2A1B2C3", "Spotify", "streaming"),
    ("DISNEY PLUS", "Disney+", "streaming"),
    ("CANVA* PRO ANNUAL", "Canva", "software"),
    ("MICROSOFT*365 PERSONAL", "Microsoft 365", "software"),
    ("TELCEL RECARGA 3312345678", "Telcel", "telecom"),
    ("SPORTS WORLD MENSUALIDAD", "Sports World", "gym"),
    ("COMISION MANEJO DE CUENTA", "Comisión bancaria", "bank_fee"),
    ("ANUALIDAD TARJETA ORO", "Comisión bancaria", "bank_fee"),
])
def test_classify_known(desc, canonical, category):
    assert classify(desc) == (canonical, category)


def test_classify_unknown_is_other():
    canonical, category = classify("TACOS JUAN CARLOS CALLE HIDALGO 45")
    assert canonical is None and category == "other"


def test_optional_categories():
    assert {"streaming", "gym", "software", "delivery"} <= set(OPTIONAL_CATEGORIES)
    assert is_optional("streaming") and not is_optional("telecom") and not is_optional("bank_fee")


def test_docs_examples_match_catalog():
    docs = Path(__file__).resolve().parents[1] / "docs" / "comercios.md"
    documented = set()
    for line in docs.read_text(encoding="utf-8").splitlines():
        row = re.match(r"\| ([^|]+?) \| `(\w+)` \| (.+) \|$", line)
        if not row:
            continue
        canonical, category, examples = row.groups()
        documented.add(canonical)
        for example in re.findall(r"`([^`]+)`", examples):
            assert classify(example) == (canonical, category), example
    assert documented == {canonical for _, canonical, _ in MERCHANTS}
