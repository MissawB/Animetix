"""Aplatissement de l'identité d'extension sur la liste des sources."""

from unittest.mock import patch

from adapters.persistence.suwayomi_adapter import SuwayomiAdapter

MANGADEX = "eu.kanade.tachiyomi.extension.all.mangadex"

RAW = {
    "sources": {
        "nodes": [
            {
                "id": "1",
                "name": "MangaDex",
                "lang": "en",
                "extension": {"pkgName": MANGADEX},
            },
            {
                "id": "2",
                "name": "MangaDex",
                "lang": "fr",
                "extension": {"pkgName": MANGADEX},
            },
            # Une source dont l'extension manque : elle ne doit pas disparaître
            # de la liste, sinon une source devient inatteignable à cause d'un
            # champ absent.
            {"id": "3", "name": "Local source", "lang": "localsourcelang"},
        ]
    }
}


def test_sources_carry_their_extension_package():
    adapter = SuwayomiAdapter()
    with patch.object(adapter, "_query", return_value=RAW):
        sources = adapter.get_sources()

    assert [s["pkg"] for s in sources] == [MANGADEX, MANGADEX, None]


def test_sources_keep_their_existing_shape():
    """Le champ s'ajoute, il ne remplace rien : l'explorateur consomme déjà
    `id`, `name` et `lang`."""
    adapter = SuwayomiAdapter()
    with patch.object(adapter, "_query", return_value=RAW):
        sources = adapter.get_sources()

    assert sources[1] == {"id": "2", "name": "MangaDex", "lang": "fr", "pkg": MANGADEX}


def test_a_source_with_a_null_extension_yields_none():
    """Suwayomi peut rendre `extension: null` plutôt que d'omettre la clé."""
    adapter = SuwayomiAdapter()
    payload = {
        "sources": {
            "nodes": [{"id": "9", "name": "X", "lang": "en", "extension": None}]
        }
    }
    with patch.object(adapter, "_query", return_value=payload):
        assert adapter.get_sources()[0]["pkg"] is None


def test_empty_payload_yields_an_empty_list():
    adapter = SuwayomiAdapter()
    with patch.object(adapter, "_query", return_value={}):
        assert adapter.get_sources() == []
