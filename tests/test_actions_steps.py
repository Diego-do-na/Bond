"""Tests for bond.actions.steps and data/cancel_steps.yaml."""

from __future__ import annotations

from bond.actions.steps import (
    DATA_PATH,
    GENERIC_STEP,
    CancelSteps,
    list_merchants,
    load_catalog,
    lookup,
)

EXPECTED_MERCHANTS = [
    "Netflix",
    "Spotify",
    "Disney+",
    "HBO Max",
    "Amazon Prime",
    "YouTube Premium",
    "Apple",
    "Google",
    "Microsoft 365",
    "Adobe",
    "Canva",
    "Dropbox",
    "Smart Fit",
    "Sports World",
    "Uber One",
    "Rappi Pro",
    "Telcel",
    "Totalplay",
    "Izzi",
]


def test_yaml_loads_and_all_steps_are_strings() -> None:
    assert DATA_PATH.is_file()
    catalog = load_catalog()
    assert len(catalog) >= 15
    for merchant in EXPECTED_MERCHANTS:
        assert merchant in catalog, f"Missing merchant: {merchant}"
    for merchant, entry in catalog.items():
        assert isinstance(entry, CancelSteps)
        assert entry.merchant == merchant
        assert 3 <= len(entry.steps) <= 6, f"{merchant} has {len(entry.steps)} steps"
        assert all(isinstance(s, str) and s.strip() for s in entry.steps)
        assert isinstance(entry.email_contact, str)
        assert isinstance(entry.url_cancel, str)
        assert isinstance(entry.notes, str)
        assert entry.is_generic is False


def test_lookup_netflix_has_at_least_three_steps() -> None:
    result = lookup("Netflix")
    assert result.merchant == "Netflix"
    assert result.is_generic is False
    assert len(result.steps) >= 3
    assert all(isinstance(s, str) for s in result.steps)
    assert result.url_cancel.startswith("https://")


def test_lookup_is_case_and_whitespace_insensitive() -> None:
    result = lookup("  netflix ")
    assert result.merchant == "Netflix"
    assert result.is_generic is False

    hbo = lookup("hbo max")
    assert hbo.merchant == "HBO Max"
    assert hbo.is_generic is False


def test_lookup_unknown_returns_generic() -> None:
    result = lookup("Desconocido")
    assert result.merchant == "Desconocido"
    assert result.is_generic is True
    assert result.steps == [GENERIC_STEP]
    assert result.email_contact == ""


def test_list_merchants_matches_expected() -> None:
    merchants = list_merchants()
    assert len(merchants) >= 15
    for expected in EXPECTED_MERCHANTS:
        assert expected in merchants
