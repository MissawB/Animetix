import json

import pytest
from animetix.api.core.suwayomi_filters import (
    FilterFormatError,
    filters_fingerprint,
    parse_filter_changes,
)


def test_absent_or_empty_yields_no_filters():
    assert parse_filter_changes(None) == []
    assert parse_filter_changes("") == []


def test_accepts_every_state_kind():
    raw = json.dumps(
        [
            {"position": 0, "checkBoxState": True},
            {"position": 1, "triState": "EXCLUDE"},
            {"position": 2, "selectState": 3},
            {"position": 3, "textState": "naruto"},
            {"position": 4, "sortState": {"index": 2, "ascending": False}},
            {"position": 9, "groupChange": {"position": 17, "triState": "INCLUDE"}},
        ]
    )
    assert parse_filter_changes(raw) == json.loads(raw)


def test_same_position_twice_is_legitimate():
    """`groupChange` ne porte qu'UN changement : cocher deux enfants d'un même
    groupe produit deux entrées de même position. Les dédupliquer perdrait un
    filtre."""
    raw = json.dumps(
        [
            {"position": 9, "groupChange": {"position": 17, "triState": "INCLUDE"}},
            {"position": 9, "groupChange": {"position": 0, "triState": "INCLUDE"}},
        ]
    )
    assert len(parse_filter_changes(raw)) == 2


@pytest.mark.parametrize(
    "payload",
    [
        # bool hérite de int : sans garde, `true` serait passé pour la position 1
        # et aurait filtré sur un nœud que personne n'a désigné
        '[{"position": true, "checkBoxState": true}]',
        '[{"position": -1, "checkBoxState": true}]',
        '[{"position": 0}]',  # aucune clé d'état
        '[{"position": 0, "checkBoxState": true, "triState": "INCLUDE"}]',  # deux clés
        '[{"position": 0, "wat": 1}]',  # aucune clé d'état
        '[{"position": 0, "checkBoxState": true, "extra": 5}]',  # clé inconnue
        '[{"position": 0, "triState": "MAYBE"}]',
        '[{"position": 0, "selectState": "3"}]',
        '[{"position": 0, "sortState": {"index": 0}}]',  # `ascending` manquant
        '[{"position": 0, "sortState": {"index": 0, "ascending": "yes"}}]',
        '[{"position": 0, "groupChange": {"position": 0, "triState": "MAYBE"}}]',
        '[{"position": 0, "groupChange": {"position": 0, "groupChange": {"position": 0, "groupChange": {"position": 0, "groupChange": {"position": 0, "triState": "INCLUDE"}}}}}]',  # trop profond
        '{"position": 0}',  # pas une liste
        "pas du json",
    ],
)
def test_rejects_malformed_selections(payload):
    with pytest.raises(FilterFormatError):
        parse_filter_changes(payload)


def test_fingerprint_is_stable_and_discriminating():
    a = parse_filter_changes('[{"position": 1, "triState": "INCLUDE"}]')
    b = parse_filter_changes('[{"position": 2, "triState": "INCLUDE"}]')
    assert filters_fingerprint(a) == filters_fingerprint(a)
    assert filters_fingerprint(a) != filters_fingerprint(b)


def test_empty_selection_keeps_todays_cache_key():
    """L'empreinte vide laisse la clé identique à celle d'avant les filtres :
    les entrées déjà en cache restent valides."""
    assert filters_fingerprint([]) == ""
