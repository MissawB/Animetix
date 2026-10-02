"""La fiche du résultat renvoyée par la confirmation (page de fin de partie).

Avant le 2026-10-02, « C'est ça » relançait aussitôt une partie : le client ne
connaissait que le TITRE deviné, sans affiche ni fiche. La confirmation rend
désormais de quoi composer l'écran de fin, dans les deux sens.
"""

from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from animetix.containers import container
from dependency_injector import providers
from django.urls import reverse

NARUTO = {
    "id": 20,
    "idMal": 20,
    "title": "Naruto",
    "image": "https://img/naruto.jpg",
    "year": 2002,
    "format": "TV",
    "studios": ["Pierrot"],
    "genres": ["Action"],
}
BLEACH = {"id": 269, "title": "Bleach", "image": "https://img/bleach.jpg", "year": 2004}


def _state(**kwargs):
    defaults = dict(
        current_q="Est-ce que tu penses à : Naruto ?",
        history=[
            {"q": "Q1", "a": "OUI"},
            {"q": "Q2", "a": "NON"},
            {"q": "Q3", "a": "OUI"},
        ],
        game_over=True,
        ai_guess="Naruto",
        is_daily=False,
        confidence=1.0,
        asked_attrs=["genre:Action"],
        rejected_guesses=["Bleach"],
    )
    defaults.update(kwargs)
    return SimpleNamespace(**defaults)


def _confirm(api_client, state, payload):
    ak = MagicMock()
    ak.get_state.return_value = state
    ak.engine.MAX_GUESSES = 3
    resumed = MagicMock(game_over=True)
    ak.reject_guess.return_value = resumed
    cat = MagicMock()
    cat.load_data.return_value = {"db": [NARUTO, BLEACH]}
    with (
        container.core.akinetix_service.override(providers.Object(ak)),
        container.core.catalog_service.override(providers.Object(cat)),
    ):
        return api_client.post(reverse("api_akinetix_confirm"), payload, format="json")


@pytest.mark.django_db
def test_the_ai_found_it_returns_the_work_card_and_the_counts(api_client):
    resp = _confirm(api_client, _state(), {"correct": True})
    assert resp.status_code == 200
    body = resp.json()
    assert body["was_won"] is True
    assert body["found"] == {
        "id": 20,
        "title": "Naruto",
        "image": "https://img/naruto.jpg",
        "year": 2002,
        "format": "TV",
        "studios": ["Pierrot"],
        "media_type": "Anime",
        "detail_path": "/media/Anime/20/",
    }
    assert body["questions"] == 3
    assert body["rejected"] == 1


@pytest.mark.django_db
def test_the_player_won_returns_the_card_of_the_work_they_named(api_client):
    resp = _confirm(
        api_client,
        _state(ai_guess="Naruto"),
        {"correct": False, "give_up": True, "actual_target": "bleach"},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["user_won"] is True
    assert body["found"]["title"] == "Bleach"
    assert body["target"] == "bleach"


@pytest.mark.django_db
def test_a_target_outside_the_catalogue_still_ends_the_game_without_a_card(api_client):
    resp = _confirm(
        api_client,
        _state(ai_guess="Naruto"),
        {"correct": False, "give_up": True, "actual_target": "Une œuvre inconnue"},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["found"] is None
    assert body["target"] == "Une œuvre inconnue"


@pytest.mark.django_db
def test_the_detail_link_uses_the_mal_id_the_detail_page_resolves(api_client):
    """La fiche en base est indexée par l'id MyAnimeList (Frieren : 52991),
    le catalogue Akinetix par l'id AniList (154587)."""
    frieren = {"id": 154587, "idMal": 52991, "title": "Sousou no Frieren"}
    ak = MagicMock()
    ak.get_state.return_value = _state(ai_guess="Sousou no Frieren")
    cat = MagicMock()
    cat.load_data.return_value = {"db": [frieren]}
    with (
        container.core.akinetix_service.override(providers.Object(ak)),
        container.core.catalog_service.override(providers.Object(cat)),
    ):
        resp = api_client.post(
            reverse("api_akinetix_confirm"), {"correct": True}, format="json"
        )
    assert resp.json()["found"]["detail_path"] == "/media/Anime/52991/"
