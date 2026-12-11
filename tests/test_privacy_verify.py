from bond.privacy.verify import assert_clean, enforce, verify
from tests.helpers import tx


def test_verify_detects_violations():
    ok, problems = verify("SPEI A [NOMBRE] 012180001234567897")
    assert not ok and problems
    ok, problems = verify("REF a@b.mx")
    assert not ok
    ok, problems = verify("RFC GORM900101AB3")
    assert not ok
    ok, problems = verify("NETFLIX.COM 219.00 [TARJETA]")
    assert ok and problems == []


def test_enforce_replaces_whole_description():
    assert enforce("SPEI 012180001234567897") == "[DESCRIPCION_TACHADA]"
    assert enforce("NETFLIX.COM") == "NETFLIX.COM"


def test_assert_clean_on_transactions():
    txs = [tx("2026-06-05", 219, "NETFLIX.COM"), tx("2026-06-06", 500, "SPEI A 012180001234567897")]
    out = assert_clean(txs)
    descs = [t.description for t in out]
    assert "NETFLIX.COM" in descs and "[DESCRIPCION_TACHADA]" in descs
    assert not any(any(ch.isdigit() for ch in d) and len([c for c in d if c.isdigit()]) >= 10 for d in descs)
