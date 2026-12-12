"""Merchant variant grouping (bond.insights.merchants_norm).

Descriptions are synthetic but shaped like the statement lines in
data/synthetic/ and like the variants real banks print.
"""

import random

import pytest

from bond.insights import merchants_norm as mn
from bond.insights.merchants_norm import (
    SIMILARITY_THRESHOLD,
    canonical,
    cluster,
    resolve,
    similarity,
)
from tests.helpers import tx


# 1. Canonical names: catalog first, then normalization (>= 20 cases)
@pytest.mark.parametrize(
    "description, expected",
    [
        ("UBER *TRIP", "Uber"),
        ("UBER EATS MX", "Uber Eats"),
        ("UBR* PENDING", "Uber"),
        ("UBR*EATS MX", "Uber Eats"),
        ("UBER ONE", "Uber One"),
        ("NETFLIX.COM", "Netflix"),
        ("SPOTIFY P2A1B2C3", "Spotify"),
        ("MICROSOFT*365", "Microsoft 365"),
        ("WALMART SUPERCENTER 1234", "Walmart"),
        ("WAL-MART SUC 0456", "Walmart"),
        ("OXXO 1234 SUC 45", "OXXO"),
        ("OXXO GAS 0098", "OXXO Gas"),
        ("DOMINOS PIZZA", "Domino's"),
        ("GASOLINERA PEMEX", "Pemex"),
        ("COMISION MANEJO DE CUENTA", "Comisión bancaria"),
        ("COMISION POR CONVERSION DIVISAS", "Comisión bancaria"),
        ("CFE SUMINISTRADOR", "CFE"),
        ("AT&T MOVIL 2026", "AT&T"),
        ("FARMACIAS BENAVIDES SA DE CV", "Farmacias Benavides"),
        ("PANADERIA LA ESPIGA S.A. DE C.V. 15/03/26", "Panaderia La Espiga"),
        ("TIENDA DON PEPE SUC 0123 MX", "Tienda Don Pepe"),
        ("ferreteria  el tornillo #4411", "Ferreteria El Tornillo"),
        ("LIBRERIA GANDHI 2026-11-03", "Libreria Gandhi"),
        ("CAFE DE OLLA MX 08/11/26", "Cafe De Olla"),
        ("PAYPAL *GIMNASIO XYZ", "Paypal Gimnasio Xyz"),
    ],
)
def test_canonical_names(description, expected):
    assert canonical(description) == expected


def test_uber_variants_resolve_to_the_right_merchant():
    assert canonical("UBER *TRIP") == "Uber"
    assert canonical("UBER EATS MX") == "Uber Eats"
    assert canonical("UBR* PENDING") == "Uber"


def test_resolution_methods():
    assert resolve("UBER *TRIP").method == "catalogo"
    assert resolve("UBR* PENDING").method == "catalogo_normalizado"
    assert resolve("LIBRERIA GANDHI 2026-11-03").method == "normalizado"
    assert resolve("12345").method == "sin_clave"


def test_resolve_never_raises_on_empty_input():
    assert resolve("").name == "Sin comercio"
    assert resolve(None).method == "sin_clave"  # type: ignore[arg-type]


def test_catalog_category_is_reported():
    assert resolve("NETFLIX.COM").category == "streaming"
    assert resolve("UBR* PENDING").category == "transport"
    assert resolve("LIBRERIA GANDHI").category is None


# 2. Similarity
def test_threshold_is_082():
    assert SIMILARITY_THRESHOLD == 0.82


def test_similarity_values():
    assert similarity("FARMACIA BENAVIDES", "FARMACIAS BENAVIDES") >= SIMILARITY_THRESHOLD
    assert similarity("LIBRERIA GANDHI", "PAPELERIA ZETA") < SIMILARITY_THRESHOLD


# 3. Clustering
def test_empty_input():
    assert cluster([]) == []


def test_uber_variants_form_separate_groups():
    txs = [
        tx("2026-11-02", "169.86", "UBER TRIP"),
        tx("2026-11-09", "97.57", "UBER *TRIP"),
        tx("2026-11-12", "250.00", "UBR* PENDING"),
        tx("2026-11-20", "180.00", "UBER EATS MX"),
        tx("2026-11-21", "99.00", "UBER ONE"),
    ]
    groups = {g.name: g for g in cluster(txs)}
    assert set(groups) == {"Uber", "Uber Eats", "Uber One"}
    assert groups["Uber"].count == 3
    assert groups["Uber"].variants == ("UBER", "UBER TRIP")
    assert groups["Uber Eats"].count == 1
    assert groups["Uber Eats"].method == "catalogo"


def test_similar_unknown_variants_are_clustered():
    txs = [
        tx("2026-10-03", "350.00", "FARMACIA BENAVIDES SUC 12"),
        tx("2026-10-17", "410.00", "FARMACIA BENAVIDES 0456"),
        tx("2026-11-03", "120.00", "FARMACIAS BENAVIDES SA DE CV"),
    ]
    groups = cluster(txs)
    assert len(groups) == 1
    group = groups[0]
    assert group.name == "Farmacia Benavides"
    assert group.count == 3
    assert group.variants == ("FARMACIA BENAVIDES", "FARMACIAS BENAVIDES")
    assert group.method == "normalizado"


def test_dissimilar_unknown_merchants_stay_apart():
    txs = [
        tx("2026-11-03", "120.00", "LIBRERIA GANDHI"),
        tx("2026-11-04", "80.00", "PAPELERIA ZETA"),
    ]
    assert sorted(g.name for g in cluster(txs)) == ["Libreria Gandhi", "Papeleria Zeta"]


def test_bank_fee_variants_share_one_group():
    txs = [
        tx("2026-11-01", "120.00", "COMISION MANEJO DE CUENTA"),
        tx("2026-11-02", "8.90", "COMISION POR CONVERSION DIVISAS"),
        tx("2026-11-03", "3500.00", "COMISION ANUALIDAD TARJETA"),
    ]
    groups = cluster(txs)
    assert [g.name for g in groups] == ["Comisión bancaria"]
    assert groups[0].count == 3
    assert groups[0].category == "bank_fee"


def test_catalog_never_overruled_by_similarity():
    # "UBER EATS" and "UBER" are close strings but must not merge.
    txs = [tx("2026-11-01", "10.00", "UBER EATS MX"), tx("2026-11-02", "20.00", "UBER TRIP")]
    assert {g.name for g in cluster(txs)} == {"Uber", "Uber Eats"}


def test_clustering_is_order_independent():
    txs = [
        tx("2026-10-03", "350.00", "FARMACIA BENAVIDES SUC 12"),
        tx("2026-10-17", "410.00", "FARMACIA BENAVIDES 0456"),
        tx("2026-11-03", "120.00", "FARMACIAS BENAVIDES SA DE CV"),
        tx("2026-11-02", "169.86", "UBER TRIP"),
        tx("2026-11-12", "250.00", "UBR* PENDING"),
        tx("2026-11-04", "80.00", "PAPELERIA ZETA"),
        tx("2026-11-03", "120.00", "LIBRERIA GANDHI"),
    ]

    def snapshot(groups):
        return [(g.name, g.count, g.variants, g.method) for g in groups]

    expected = snapshot(cluster(txs))
    rng = random.Random(81)
    for _ in range(5):
        shuffled = txs[:]
        rng.shuffle(shuffled)
        assert snapshot(cluster(shuffled)) == expected


def test_groups_are_sorted_by_count_then_name():
    txs = [
        tx("2026-11-01", "10.00", "NETFLIX.COM"),
        tx("2026-11-02", "20.00", "SPOTIFY P2A1B2C3"),
        tx("2026-11-03", "30.00", "SPOTIFY P9Z8Y7X6"),
    ]
    assert [g.name for g in cluster(txs)] == ["Spotify", "Netflix"]


def test_tx_ids_cover_every_transaction_once():
    txs = [
        tx("2026-11-01", "10.00", "UBER TRIP"),
        tx("2026-11-02", "20.00", "UBER *TRIP"),
        tx("2026-11-03", "30.00", "LIBRERIA GANDHI"),
    ]
    groups = cluster(txs)
    ids = sorted(i for g in groups for i in g.tx_ids)
    assert ids == sorted(t.id for t in txs)


# 4. Explanations and privacy
def test_explain_mentions_name_and_counts():
    txs = [tx("2026-11-01", "10.00", "NETFLIX.COM"), tx("2026-11-02", "10.00", "NETFLIX.COM")]
    group = cluster(txs)[0]
    assert "Netflix" in group.explain
    assert "2 cargo(s)" in group.explain
    assert "catálogo" in group.explain


def test_explain_for_similarity_group_states_threshold():
    txs = [
        tx("2026-10-03", "350.00", "FARMACIA BENAVIDES SUC 12"),
        tx("2026-11-03", "120.00", "FARMACIAS BENAVIDES SA DE CV"),
    ]
    assert "0.82" in cluster(txs)[0].explain


def test_explain_and_variants_hide_folios_and_symbols():
    txs = [
        tx("2026-11-01", "129.00", "SPOTIFY P2A1B2C3"),
        tx("2026-11-02", "59.00", "PAYPAL *GIMNASIO XYZ"),
    ]
    text = " ".join(g.explain + " " + " ".join(g.variants) for g in cluster(txs))
    assert "P2A1B2C3" not in text
    assert "*" not in text


def test_module_exposes_public_api():
    for name in ("resolve", "canonical", "cluster", "similarity", "SIMILARITY_THRESHOLD"):
        assert hasattr(mn, name)
