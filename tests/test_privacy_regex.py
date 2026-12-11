import pytest

from bond.privacy.regex_redact import PATTERNS, redact


@pytest.mark.parametrize("text,token", [
    ("SPEI A CLABE 012180001234567897", "[CLABE]"),
    ("PAGO TDC 4152313412345678", "[TARJETA]"),
    ("PAGO TDC 4152 3134 1234 5678", "[TARJETA]"),
    ("TEL 3312345678", "[TEL]"),
    ("TEL +52 33 1234 5678", "[TEL]"),
    ("REF maria.gomez@example.com", "[EMAIL]"),
    ("RFC GORM900101AB3", "[RFC]"),
    ("RFC ABC010203XY9", "[RFC]"),
    ("CURP GORM900101MJCMZR09", "[CURP]"),
    ("CTA 0012345678", "[CUENTA]"),
    ("IBAN DE89370400440532013000", "[IBAN]"),
])
def test_redacts(text, token):
    out, counts = redact(text)
    assert token in out, out
    assert sum(counts.values()) >= 1
    # el valor original desaparece por completo
    digits = "".join(ch for ch in text if ch.isdigit())
    if len(digits) >= 10:
        assert digits not in "".join(ch for ch in out if ch.isdigit())


@pytest.mark.parametrize("text", [
    "NETFLIX.COM 219.00",
    "COMPRA OXXO 05/06/2026 $1,234.56",
    "REF 123456",
    "FOLIO AB1234",
    "SPOTIFY P2A1B2C3",
    "TACOS JUAN CARLOS CALLE HIDALGO 45 COL CENTRO $320.00",
])
def test_does_not_touch(text):
    out, counts = redact(text)
    assert out == text, out
    assert sum(counts.values()) == 0


def test_counts_by_type():
    _, counts = redact("SPEI A CLABE 012180001234567897 Y TARJETA 4152313412345678 CORREO a@b.mx")
    assert counts.get("[CLABE]") == 1 and counts.get("[TARJETA]") == 1 and counts.get("[EMAIL]") == 1


def test_patterns_exposed():
    assert isinstance(PATTERNS, dict) and {"[CLABE]", "[TARJETA]", "[EMAIL]", "[RFC]"} <= set(PATTERNS)
