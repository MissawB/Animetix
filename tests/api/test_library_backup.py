"""Export et import de la bibliothèque manga d'un utilisateur."""

from unittest.mock import patch

import pytest
from animetix.models import (
    FavoriteManga,
    MangaCategory,
    MangaChapter,
    MangaReadingProgress,
    MediaItem,
)
from django.contrib.auth.models import User
from django.urls import reverse
from rest_framework.test import APIClient

EXTERNAL_ID = "suwayomi:5104384223103778991:50"
IDENTITIES = {
    50: {
        "url": "/catalogue/naruto/",
        "sourceId": "5104384223103778991",
        "title": "Naruto",
    }
}


@pytest.fixture
def library(db):
    client = APIClient()
    user = User.objects.create_user(username="collector", password="pw")
    client.force_authenticate(user=user)
    manga = MediaItem.objects.create(
        external_id=EXTERNAL_ID, media_type="Manga", title="Naruto"
    )
    chapter = MangaChapter.objects.create(manga=manga, number=1.0, external_id="1")
    favorite = FavoriteManga.objects.create(user=user, manga=manga, status="reading")
    category = MangaCategory.objects.create(user=user, name="À lire", position=0)
    category.favorites.add(favorite)
    MangaReadingProgress.objects.create(
        user=user, chapter=chapter, last_page_read=12, is_read=False, is_bookmarked=True
    )
    return client, user, manga, chapter


@pytest.mark.django_db
def test_export_requires_authentication():
    assert APIClient().get(reverse("api_library_export")).status_code in (401, 403)


@pytest.mark.django_db
def test_export_carries_the_portable_identity(library):
    client, *_ = library
    with patch(
        "animetix.api.core.library_backup._suwayomi_identities", return_value=IDENTITIES
    ):
        payload = client.get(reverse("api_library_export")).json()

    work = payload["works"][0]
    assert work["external_id"] == EXTERNAL_ID
    assert work["source_id"] == "5104384223103778991"
    assert work["url"] == "/catalogue/naruto/"
    assert payload["portable"] is True


@pytest.mark.django_db
def test_export_carries_favourite_categories_and_progress(library):
    client, *_ = library
    with patch(
        "animetix.api.core.library_backup._suwayomi_identities", return_value=IDENTITIES
    ):
        payload = client.get(reverse("api_library_export")).json()

    work = payload["works"][0]
    assert work["favorite_status"] == "reading"
    assert work["categories"] == ["À lire"]
    assert work["chapters"] == [
        {"number": 1.0, "last_page_read": 12, "is_read": False, "is_bookmarked": True}
    ]
    assert payload["categories"] == [{"name": "À lire", "position": 0}]


@pytest.mark.django_db
def test_export_skips_a_work_with_nothing_to_say(library):
    """Le fichier décrit une bibliothèque, pas un catalogue : une œuvre ni
    favorite, ni catégorisée, ni entamée n'y figure pas."""
    client, user, *_ = library
    MediaItem.objects.create(
        external_id="suwayomi:1:999", media_type="Manga", title="Jamais touché"
    )
    with patch(
        "animetix.api.core.library_backup._suwayomi_identities", return_value=IDENTITIES
    ):
        payload = client.get(reverse("api_library_export")).json()

    assert [w["title"] for w in payload["works"]] == ["Naruto"]


@pytest.mark.django_db
def test_export_marks_non_portable_when_identity_is_missing(library):
    """Suwayomi répond (pas d'exception), mais ne rend pas l'identité de CETTE
    œuvre précise — retirée côté source, par exemple. Distinct du cas
    injoignable : ici `_suwayomi_identities` réussit, elle rend juste un
    dictionnaire qui ne contient pas l'œuvre exportée."""
    client, *_ = library
    with patch(
        "animetix.api.core.library_backup._suwayomi_identities", return_value={}
    ):
        payload = client.get(reverse("api_library_export")).json()

    assert payload["portable"] is False
    assert payload["works"][0]["url"] is None


@pytest.mark.django_db
def test_export_survives_an_unreachable_suwayomi(library):
    """Le fichier reste utilisable pour restaurer LA MÊME instance : c'est le cas
    d'usage principal. Il s'annonce simplement non portable."""
    from adapters.persistence.suwayomi_adapter import SuwayomiUnavailableError

    client, *_ = library
    with patch(
        "animetix.api.core.library_backup._suwayomi_identities",
        side_effect=SuwayomiUnavailableError("down"),
    ):
        res = client.get(reverse("api_library_export"))

    assert res.status_code == 200
    payload = res.json()
    assert payload["portable"] is False
    assert payload["works"][0]["url"] is None
    # L'external_id reste là : la restauration sur la même instance marche.
    assert payload["works"][0]["external_id"] == EXTERNAL_ID
