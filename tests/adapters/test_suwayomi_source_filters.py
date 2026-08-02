import re
from unittest.mock import patch

from adapters.persistence.suwayomi_adapter import SuwayomiAdapter

# Réponse calquée sur ce que renvoie MangaDex sur l'instance locale.
RAW = {
    "source": {
        "filters": [
            {
                "__typename": "CheckBoxFilter",
                "name": "Has available chapters",
                "boolDefault": False,
            },
            {
                "__typename": "GroupFilter",
                "name": "Status",
                "filters": [
                    {
                        "__typename": "CheckBoxFilter",
                        "name": "Ongoing",
                        "boolDefault": False,
                    },
                    {
                        "__typename": "CheckBoxFilter",
                        "name": "Completed",
                        "boolDefault": False,
                    },
                ],
            },
            {
                "__typename": "SortFilter",
                "name": "Sort",
                "values": ["Alphabetic", "Number of follows"],
                "sortDefault": {"index": 1, "ascending": False},
            },
            {"__typename": "HeaderFilter", "name": "Advanced"},
            {"__typename": "SeparatorFilter", "name": ""},
            {"__typename": "TextFilter", "name": "Author", "textDefault": ""},
            {
                "__typename": "SelectFilter",
                "name": "Mode",
                "values": ["AND", "OR"],
                "selectDefault": 0,
            },
            {"__typename": "TriStateFilter", "name": "Gore", "triDefault": "IGNORE"},
        ]
    }
}


def _filters():
    with patch.object(SuwayomiAdapter, "_query", return_value=RAW) as query:
        return SuwayomiAdapter().get_source_filters("42"), query


def test_position_is_the_index_in_the_list():
    nodes, _ = _filters()
    assert [n["position"] for n in nodes] == list(range(8))
    assert nodes[1]["filters"][1]["position"] == 1


def test_every_declared_kind_is_normalised():
    nodes, _ = _filters()
    assert [n["type"] for n in nodes] == [
        "checkbox",
        "group",
        "sort",
        "header",
        "separator",
        "text",
        "select",
        "tristate",
    ]
    # Assertions sur les valeurs par défaut, y compris les cas falsy
    # où un repli `... or 0` / `... or ""` pourrait masquer une régression.
    assert nodes[0]["default"] is False  # checkbox avec boolDefault: False
    assert nodes[2]["default"] == {"index": 1, "ascending": False}
    assert nodes[2]["values"] == ["Alphabetic", "Number of follows"]
    assert nodes[1]["filters"][0]["name"] == "Ongoing"
    assert nodes[5]["default"] == ""  # text avec textDefault: ""
    assert nodes[6]["default"] == 0  # select avec selectDefault: 0
    assert nodes[7]["default"] == "IGNORE"


def test_query_aliases_every_default_field():
    """Les membres de l'union typent `default` différemment (String, Boolean,
    TriState, SortSelection) : sans alias, Suwayomi refuse la requête avec
    `FieldsConflict` et l'arbre revient vide."""
    _, query = _filters()
    sent = query.call_args[0][0]
    for alias in (
        "textDefault:",
        "boolDefault:",
        "triDefault:",
        "selectDefault:",
        "sortDefault:",
    ):
        assert alias in sent.replace(" ", ""), alias

    # Vérification exhaustive : tout `default` doit être aliasé, aux deux
    # niveaux (racine + sous-arbre des groupes).
    # `\bdefault\b` ne matche PAS l'intérieur de `textDefault` (D majuscule).
    total = re.findall(r"\bdefault\b", sent)
    aliased = re.findall(r"\b\w+\s*:\s*default\b", sent)
    assert len(total) == len(
        aliased
    ), "un `default` sans alias subsiste dans la requête"
    # 5 alias × 2 niveaux (racine + sous-arbre des groupes).
    assert len(aliased) == 10


def test_unknown_kind_keeps_its_slot():
    """Un type inconnu ne doit pas être filtré : le retirer décalerait toutes
    les positions suivantes, donc tous les filtres qui les suivent."""
    with patch.object(
        SuwayomiAdapter,
        "_query",
        return_value={
            "source": {
                "filters": [
                    {"__typename": "WhatsThisFilter", "name": "?"},
                    {
                        "__typename": "CheckBoxFilter",
                        "name": "Real",
                        "boolDefault": False,
                    },
                ]
            }
        },
    ):
        nodes = SuwayomiAdapter().get_source_filters("42")
    assert [n["type"] for n in nodes] == ["unsupported", "checkbox"]
    assert nodes[1]["position"] == 1


def test_group_with_null_filters_yields_empty_list():
    """Un GroupFilter avec `filters: null` doit produire `filters: []` sans lever."""
    with patch.object(
        SuwayomiAdapter,
        "_query",
        return_value={
            "source": {
                "filters": [
                    {
                        "__typename": "GroupFilter",
                        "name": "Category",
                        "filters": None,
                    }
                ]
            }
        },
    ):
        nodes = SuwayomiAdapter().get_source_filters("42")
    assert len(nodes) == 1
    assert nodes[0]["type"] == "group"
    assert nodes[0]["filters"] == []


def test_missing_source_yields_an_empty_tree():
    with patch.object(SuwayomiAdapter, "_query", return_value={}):
        assert SuwayomiAdapter().get_source_filters("42") == []
