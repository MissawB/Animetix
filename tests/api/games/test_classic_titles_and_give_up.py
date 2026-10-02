"""Mode classique : la recherche dans les deux langues, et l'abandon.

Demande du 2026-10-02 : les suggestions doivent montrer les titres original
et anglais avec l'affiche, et le joueur doit pouvoir abandonner (rien ne le
permettait : start / guess / reveal / state seulement).
"""

from unittest.mock import MagicMock

import pytest
from animetix.containers import container
from dependency_injector import providers
from django.urls import reverse

NARUTO = {
    "id": 1,
    "title": "Naruto",
    "title_english": "Naruto",
    "image": "https://img/naruto.jpg",
    "description": "Ninja.",
}
FRIEREN = {
    "id": 2,
    "title": "Sousou no Frieren",
    "title_english": "Frieren: Beyond Journey's End",
    "image": "https://img/frieren.jpg",
    "description": "Elf.",
}
CATALOG = {
    "title_to_full_data": {"Naruto": NARUTO, "Sousou no Frieren": FRIEREN},
    "titles": ["Naruto", "Sousou no Frieren"],
    "title_to_index": {"Naruto": 0, "Sousou no Frieren": 1},
    "lookup": [{"id": 1, "title": "Naruto"}, {"id": 2, "title": "Sousou no Frieren"}],
    "db": [NARUTO, FRIEREN],
}


def _services(secret="Sousou no Frieren"):
    cat = MagicMock()
    cat.get_catalog.return_value = CATALOG
    cat.load_data.return_value = CATALOG
    game = MagicMock()
    game.select_secret.return_value = secret
    game.check_title_match.return_value = False
    return (
        container.core.catalog_service.override(providers.Object(cat)),
        container.core.game_service.override(providers.Object(game)),
    )


@pytest.mark.django_db
def test_the_titles_carry_both_languages_and_the_poster(api_client):
    c, g = _services()
    with c, g:
        resp = api_client.get(reverse("api_classic_titles"))
    assert resp.status_code == 200
    items = {i["title"]: i for i in resp.json()["items"]}
    assert items["Sousou no Frieren"] == {
        "title": "Sousou no Frieren",
        "title_english": "Frieren: Beyond Journey's End",
        "image": "https://img/frieren.jpg",
    }
    # L'ancienne forme reste servie (clients en cache).
    assert "Naruto" in resp.json()["titles"]


@pytest.mark.django_db
def test_giving_up_ends_the_game_and_reveals_the_work(api_client):
    from animetix.models import GameplaySession

    c, g = _services()
    with c, g:
        api_client.post(
            reverse("api_classic_start"), {"media_type": "Anime"}, format="json"
        )
        resp = api_client.post(reverse("api_classic_give_up"), {}, format="json")
        state = api_client.get(reverse("api_classic_state"))
        again = api_client.post(reverse("api_classic_give_up"), {}, format="json")

    assert resp.status_code == 200
    body = resp.json()
    assert body["game_over"] is True and body["gave_up"] is True
    assert body["secret_title"] == "Sousou no Frieren"
    assert body["secret_data"]["image"] == "https://img/frieren.jpg"
    session = GameplaySession.objects.get(game_mode="classic")
    assert session.was_won is False and session.target_item == "Sousou no Frieren"

    # L'abandon survit à un rechargement de la page.
    assert state.json()["gave_up"] is True
    assert state.json()["secret_title"] == "Sousou no Frieren"
    # Et ne se rejoue pas.
    assert again.status_code == 400


@pytest.mark.django_db
def test_giving_up_without_a_game_is_refused(api_client):
    c, g = _services()
    with c, g:
        resp = api_client.post(reverse("api_classic_give_up"), {}, format="json")
    assert resp.status_code == 400
