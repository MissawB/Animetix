"""Détection des œuvres dont la source ne répond plus, et migration."""

from unittest.mock import MagicMock, patch

import pytest
from adapters.persistence.suwayomi_adapter import (
    SuwayomiQueryFailed,
    SuwayomiUnavailableError,
)
from animetix.containers import Container
from animetix.models import FavoriteManga, MediaItem
from django.contrib.auth.models import User
from django.urls import reverse
from rest_framework.test import APIClient

LIVE = "suwayomi:111:50"
DEAD = "suwayomi:999:70"


@pytest.fixture
def library(db):
    client = APIClient()
    user = User.objects.create_user(username="reader", password="pw")
    client.force_authenticate(user=user)
    live = MediaItem.objects.create(
        external_id=LIVE, media_type="Manga", title="Naruto"
    )
    dead = MediaItem.objects.create(
        external_id=DEAD, media_type="Manga", title="Berserk"
    )
    local = MediaItem.objects.create(
        external_id="tmdb:1234", media_type="Manga", title="Local"
    )
    for item in (live, dead, local):
        FavoriteManga.objects.create(user=user, manga=item, status="reading")
    return client, user, live, dead


SOURCES = [{"id": "111", "name": "MangaDex", "lang": "en"}]


@pytest.mark.django_db
def test_orphans_requires_authentication():
    assert APIClient().get(reverse("api_library_orphans")).status_code in (401, 403)


@pytest.mark.django_db
def test_orphans_lists_a_work_whose_source_is_gone(library):
    client, *_ = library
    with patch("animetix.api.core.library_migration._sources", return_value=SOURCES):
        payload = client.get(reverse("api_library_orphans")).json()

    assert payload["status"] == "ok"
    assert [o["external_id"] for o in payload["orphans"]] == [DEAD]
    assert payload["orphans"][0]["title"] == "Berserk"
    assert payload["orphans"][0]["source_id"] == "999"


@pytest.mark.django_db
def test_orphans_says_unknown_rather_than_declaring_everything_dead(library):
    """LE test de cette tâche. Suwayomi éteint rend une liste de sources vide :
    sans cette branche, TOUTE la bibliothèque serait annoncée orpheline et
    l'utilisateur migrerait des œuvres qui vont parfaitement bien."""
    client, *_ = library
    with patch(
        "animetix.api.core.library_migration._sources",
        side_effect=SuwayomiUnavailableError("down"),
    ):
        payload = client.get(reverse("api_library_orphans")).json()

    assert payload["status"] == "unknown"
    assert payload["orphans"] == []


@pytest.mark.django_db
def test_orphans_says_unknown_when_the_query_itself_fails(library):
    """Suwayomi JOIGNABLE mais EN ERREUR (mot de passe tourné, 502 pendant un
    démarrage, schéma dérivé) rend `SuwayomiQueryFailed`, pas
    `SuwayomiUnavailableError`. Sans cette branche, `get_sources` avalerait
    l'échec en liste vide et toute la bibliothèque serait déclarée orpheline
    sous un `status: "ok"` qui se prétend fiable."""
    client, *_ = library
    with patch(
        "animetix.api.core.library_migration._sources",
        side_effect=SuwayomiQueryFailed("boom"),
    ):
        payload = client.get(reverse("api_library_orphans")).json()

    assert payload["status"] == "unknown"
    assert payload["orphans"] == []


@pytest.mark.django_db
def test_orphans_ignores_works_that_have_no_source_to_leave(library):
    """Une œuvre non-Suwayomi n'a pas de source : elle ne peut pas être
    orpheline, et l'annoncer enverrait migrer ce qui n'a nulle part où aller."""
    client, *_ = library
    with patch("animetix.api.core.library_migration._sources", return_value=SOURCES):
        payload = client.get(reverse("api_library_orphans")).json()

    external_ids = [o["external_id"] for o in payload["orphans"]]
    # Non vide : sans cette ligne, une route qui ne renverrait jamais rien
    # passerait le test ci-dessous par vacuité — il faut de vrais orphelins
    # (DEAD) pour que l'absence de l'œuvre locale prouve quelque chose.
    assert external_ids
    assert "tmdb:1234" not in external_ids


@pytest.mark.django_db
def test_source_health_requires_authentication():
    res = APIClient().get(reverse("api_library_source_health"), {"external_id": LIVE})
    assert res.status_code in (401, 403)


@pytest.mark.django_db
def test_source_health_reports_a_work_the_source_no_longer_serves(library):
    """Vérifie le passe-plat vue -> `_probe` (l'état rendu par `_probe`
    devient tel quel le `state` de la réponse). La sémantique réelle de
    "alive"/"empty" — ce que `probe_manga_chapters` fait VRAIMENT côté
    GraphQL — est couverte par `tests/adapters/test_suwayomi_adapter.py`,
    pas ici."""
    client, *_ = library
    with patch("animetix.api.core.library_migration._probe", return_value="empty"):
        res = client.get(reverse("api_library_source_health"), {"external_id": LIVE})

    assert res.json()["state"] == "empty"


@pytest.mark.django_db
def test_source_health_does_not_read_a_failed_query_as_an_empty_work(library):
    """Une requête en échec n'est pas une œuvre vide : dire « empty » ici
    enverrait migrer une œuvre à cause d'un hoquet réseau."""
    client, *_ = library
    with patch(
        "animetix.api.core.library_migration._probe",
        side_effect=SuwayomiQueryFailed("boom"),
    ):
        res = client.get(reverse("api_library_source_health"), {"external_id": LIVE})

    assert res.json()["state"] == "unknown"


@pytest.mark.django_db
def test_sources_calls_the_raising_variant_not_the_swallowing_one():
    """Vérifie le CÂBLAGE de `_sources` elle-même, pas seulement la vue qui la
    mocke dans les autres tests : elle doit appeler `get_sources_or_raise`,
    pas `get_sources`. `get_sources` avale `SuwayomiQueryFailed` en liste
    vide — l'emprunter par erreur ferait redisparaître l'échec AVANT même
    d'atteindre la vue, rouvrant C1 sans qu'aucun test mocké au niveau de la
    vue ne puisse jamais le voir (ils remplacent `_sources` en entier)."""
    from animetix.api.core.library_migration import _sources

    mock_adapter = MagicMock()
    mock_adapter.get_sources_or_raise.side_effect = SuwayomiQueryFailed("boom")
    mock_adapter.get_sources.return_value = []  # le contrat qui avale

    # `library_migration.py` résout via `Container.persistence...` au niveau
    # CLASSE (même précédent que `library_backup.py`/`suwayomi_downloads.py`,
    # point consigné hors scope de cette tâche) : c'est donc bien LÀ, pas sur
    # l'instance `get_container()`, qu'il faut overrider pour atteindre le
    # même provider que le code de production consulte.
    Container.persistence.suwayomi_adapter.override(mock_adapter)
    try:
        with pytest.raises(SuwayomiQueryFailed):
            _sources()
    finally:
        Container.persistence.suwayomi_adapter.reset_last_overriding()


@pytest.mark.django_db
def test_source_health_rejects_a_manga_id_outside_the_library(library):
    """La sonde force un aller-retour réel vers la source, jamais en
    balayage selon son propre docstring : hors de la bibliothèque de
    l'utilisateur, rien ne justifie de la déclencher — sans ce garde,
    n'importe quel id Suwayomi arbitraire pourrait être sondé en boucle."""
    client, *_ = library
    res = client.get(
        reverse("api_library_source_health"), {"external_id": "suwayomi:1:99999"}
    )
    assert res.status_code == 404
