"""Aplatissement de l'identité d'extension sur la liste des sources."""

from unittest.mock import patch

import httpx
import pytest
from adapters.persistence.suwayomi_adapter import SuwayomiAdapter


@pytest.fixture(autouse=True)
def _no_real_http(monkeypatch):
    """Aucun test de ce fichier ne doit joindre le réseau.

    Ils l'ont pourtant fait pendant trois jours. Ils patchaient `_query`, que
    `get_sources` a cessé d'emprunter le 2026-08-06 (`3657aaa3`, extraction de
    `_query_or_raise`) : la couture patchée n'était plus sur le chemin de code,
    donc chaque test partait pour de vrai vers `127.0.0.1:4567`. Ils ne
    vérifiaient plus rien, et ne rougissaient que sur une machine SANS Suwayomi
    local — c'est-à-dire jamais sur celle où ils ont été écrits.

    Ce garde rend le prochain déplacement de couture BRUYANT plutôt que
    silencieux : un appel réel échoue ici avec un message qui nomme la cause,
    au lieu de dépendre de ce qui écoute sur le port.

    Il hérite de `BaseException`, et pas de `Exception`, parce que
    `_query_or_raise` finit par un `except Exception` qui traduit tout en
    `SuwayomiQueryFailed` — que `get_sources` avale à son tour en `[]`. Un
    garde ordinaire serait donc converti en liste vide, et le test échouerait
    sur une comparaison de données sans jamais dire qu'un appel réseau a eu
    lieu : le diagnostic exact qui a manqué pendant trois jours.
    """

    class _RealHttpAttempted(BaseException):
        pass

    def _forbidden(*args, **kwargs):
        raise _RealHttpAttempted(
            "appel HTTP réel depuis un test unitaire : la couture patchée "
            "n'est plus sur le chemin de code emprunté par get_sources()"
        )

    monkeypatch.setattr(httpx.Client, "post", _forbidden)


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
    with patch.object(adapter, "_query_or_raise", return_value=RAW):
        sources = adapter.get_sources()

    assert [s["pkg"] for s in sources] == [MANGADEX, MANGADEX, None]


def test_sources_keep_their_existing_shape():
    """Le champ s'ajoute, il ne remplace rien : l'explorateur consomme déjà
    `id`, `name` et `lang`."""
    adapter = SuwayomiAdapter()
    with patch.object(adapter, "_query_or_raise", return_value=RAW):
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
    with patch.object(adapter, "_query_or_raise", return_value=payload):
        assert adapter.get_sources()[0]["pkg"] is None


def test_empty_payload_yields_an_empty_list():
    adapter = SuwayomiAdapter()
    with patch.object(adapter, "_query_or_raise", return_value={}):
        assert adapter.get_sources() == []


def test_a_schema_without_extension_falls_back_instead_of_losing_sources():
    """`extension` est un ajout : sur un Suwayomi qui ne l'expose pas, la
    requête entière est invalide et rend `{}`. Sans repli, la liste
    des sources se vide — en mono-source aussi, où ce champ ne sert à rien."""
    adapter = SuwayomiAdapter()
    without_extension = {
        "sources": {"nodes": [{"id": "1", "name": "MangaDex", "lang": "en"}]}
    }
    with patch.object(
        adapter, "_query_or_raise", side_effect=[{}, without_extension]
    ) as query:
        sources = adapter.get_sources()

    assert sources == [{"id": "1", "name": "MangaDex", "lang": "en", "pkg": None}]
    # Le repli doit vraiment retirer le champ fautif, pas rejouer à l'identique.
    assert "extension" in query.call_args_list[0].args[0]
    assert "extension" not in query.call_args_list[1].args[0]


def test_the_enriched_query_is_not_replayed_when_it_worked():
    """Un serveur sain ne doit pas payer un aller-retour de plus."""
    adapter = SuwayomiAdapter()
    with patch.object(adapter, "_query_or_raise", return_value=RAW) as query:
        adapter.get_sources()

    assert query.call_count == 1
