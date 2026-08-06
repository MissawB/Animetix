"""Détection des œuvres dont la source ne répond plus, et migration."""

from unittest.mock import patch

import pytest
from adapters.persistence.suwayomi_adapter import (
    SuwayomiQueryFailed,
    SuwayomiUnavailableError,
)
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
def test_orphans_ignores_works_that_have_no_source_to_leave(library):
    """Une œuvre non-Suwayomi n'a pas de source : elle ne peut pas être
    orpheline, et l'annoncer enverrait migrer ce qui n'a nulle part où aller."""
    client, *_ = library
    with patch("animetix.api.core.library_migration._sources", return_value=SOURCES):
        payload = client.get(reverse("api_library_orphans")).json()

    assert all(o["external_id"].startswith("suwayomi:") for o in payload["orphans"])


@pytest.mark.django_db
def test_source_health_reports_a_work_the_source_no_longer_serves(library):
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
