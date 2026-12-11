from datetime import date
from decimal import Decimal

from bond.actions.templates import render_cancel, render_claim


def test_cancel_email_formal_spanish():
    e = render_cancel("Netflix", "Ana Torres", "4417", date(2026, 12, 31), reference=None)
    assert "Netflix" in e.subject
    for word in ("cancel", "4417", "Ana Torres", "confirmaci"):
        assert word.lower() in e.body_text.lower(), word
    assert "31" in e.body_text and e.missing_fields == []
    assert "4152" not in e.body_text


def test_cancel_email_marks_missing_last4():
    e = render_cancel("Spotify", "Ana Torres", None, date(2026, 12, 31), reference=None)
    assert "[ÚLTIMOS 4 DÍGITOS]" in e.body_text
    assert "last4" in e.missing_fields


def test_claim_email_lists_both_charges_and_deadline():
    e = render_claim("Telcel", [(date(2026, 10, 3), Decimal("499.00")), (date(2026, 10, 3), Decimal("499.00"))],
                     account_last4="8801", reference="REF123")
    assert e.body_text.count("499") >= 2 and "03/10/2026" in e.body_text
    assert "10 días" in e.body_text or "diez días" in e.body_text.lower()
    assert "REF123" in e.body_text and "CONDUSEF" in e.body_text
