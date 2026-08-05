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


def _file(works, version=1, fmt="animetix-manga-library"):
    return {
        "format": fmt,
        "version": version,
        "exported_at": "2026-08-05T12:00:00Z",
        "portable": True,
        "categories": [{"name": "À lire", "position": 0}],
        "works": works,
    }


NARUTO = {
    "external_id": EXTERNAL_ID,
    "source_id": "5104384223103778991",
    "url": "/catalogue/naruto/",
    "title": "Naruto",
    "favorite_status": "reading",
    "last_read_chapter": 1.0,
    "categories": ["À lire"],
    "chapters": [
        {"number": 1.0, "last_page_read": 12, "is_read": False, "is_bookmarked": True}
    ],
}


@pytest.mark.django_db
def test_import_requires_authentication():
    res = APIClient().post(
        reverse("api_library_import"), _file([NARUTO]), format="json"
    )
    assert res.status_code in (401, 403)


@pytest.mark.django_db
def test_import_restores_favourite_categories_and_progress(library):
    client, user, manga, chapter = library
    FavoriteManga.objects.all().delete()
    MangaCategory.objects.all().delete()
    MangaReadingProgress.objects.all().delete()

    res = client.post(reverse("api_library_import"), _file([NARUTO]), format="json")

    assert res.status_code == 200
    assert res.json()["applied"] == 1
    favorite = FavoriteManga.objects.get(user=user, manga=manga)
    assert favorite.status == "reading"
    assert [c.name for c in favorite.categories.all()] == ["À lire"]
    row = MangaReadingProgress.objects.get(user=user, chapter=chapter)
    assert (row.last_page_read, row.is_read, row.is_bookmarked) == (12, False, True)


# La règle la plus importante de l'import : il ne recule jamais. Sans elle,
# réimporter un vieux fichier effacerait la lecture faite depuis.
@pytest.mark.django_db
def test_import_never_moves_a_value_backwards(library):
    client, user, _manga, chapter = library
    MangaReadingProgress.objects.filter(user=user, chapter=chapter).update(
        last_page_read=40, is_read=True, is_bookmarked=True
    )

    older = dict(NARUTO)
    older["chapters"] = [
        {"number": 1.0, "last_page_read": 3, "is_read": False, "is_bookmarked": False}
    ]
    client.post(reverse("api_library_import"), _file([older]), format="json")

    row = MangaReadingProgress.objects.get(user=user, chapter=chapter)
    assert row.last_page_read == 40
    assert row.is_read is True
    assert row.is_bookmarked is True


@pytest.mark.django_db
def test_import_resolves_by_portable_identity_when_the_external_id_is_unknown(library):
    """Le cœur de la portabilité : l'id interne diffère d'une instance à l'autre,
    le couple (sourceId, url) non."""
    client, user, manga, chapter = library
    foreign = dict(NARUTO)
    foreign["external_id"] = "suwayomi:5104384223103778991:9999"  # id d'ailleurs

    with patch(
        "animetix.api.core.library_backup._suwayomi_identities",
        return_value={
            50: {
                "url": "/catalogue/naruto/",
                "sourceId": "5104384223103778991",
                "title": "Naruto",
            }
        },
    ):
        res = client.post(
            reverse("api_library_import"), _file([foreign]), format="json"
        )

    assert res.json()["applied"] == 1
    assert FavoriteManga.objects.filter(user=user, manga=manga).exists()


@pytest.mark.django_db
def test_import_lists_a_work_it_cannot_resolve_and_applies_the_others(library):
    client, user, manga, _chapter = library
    FavoriteManga.objects.all().delete()
    orphan = dict(NARUTO)
    orphan.update(
        external_id="suwayomi:1:404",
        source_id="1",
        url="/nulle-part/",
        title="Introuvable",
    )

    with patch(
        "animetix.api.core.library_backup._suwayomi_identities", return_value={}
    ):
        res = client.post(
            reverse("api_library_import"), _file([NARUTO, orphan]), format="json"
        )

    body = res.json()
    assert body["applied"] == 1
    assert [s["title"] for s in body["skipped"]] == ["Introuvable"]
    assert FavoriteManga.objects.filter(user=user, manga=manga).exists()


@pytest.mark.django_db
def test_import_never_resolves_by_title(library):
    """Un titre identique ne doit JAMAIS suffire : rattacher une progression à la
    mauvaise œuvre est pire que ne rien restaurer."""
    client, *_ = library
    FavoriteManga.objects.all().delete()
    impostor = dict(NARUTO)
    impostor.update(external_id="suwayomi:999:1", source_id="999", url="/ailleurs/")

    with patch(
        "animetix.api.core.library_backup._suwayomi_identities", return_value={}
    ):
        body = client.post(
            reverse("api_library_import"), _file([impostor]), format="json"
        ).json()

    assert body["applied"] == 0
    assert [s["title"] for s in body["skipped"]] == ["Naruto"]


@pytest.mark.django_db
def test_import_creates_missing_categories_and_reuses_existing_ones(library):
    client, user, *_ = library
    work = dict(NARUTO)
    work["categories"] = ["À lire", "Favoris absolus"]

    client.post(reverse("api_library_import"), _file([work]), format="json")

    names = set(MangaCategory.objects.filter(user=user).values_list("name", flat=True))
    assert names == {"À lire", "Favoris absolus"}


@pytest.mark.django_db
def test_import_rejects_an_unknown_format(library):
    client, user, *_ = library
    FavoriteManga.objects.all().delete()

    res = client.post(
        reverse("api_library_import"), _file([NARUTO], fmt="autre-chose"), format="json"
    )

    assert res.status_code == 400
    assert not FavoriteManga.objects.filter(user=user).exists()


@pytest.mark.django_db
def test_import_rejects_a_future_version(library):
    client, user, *_ = library
    FavoriteManga.objects.all().delete()

    res = client.post(
        reverse("api_library_import"), _file([NARUTO], version=99), format="json"
    )

    assert res.status_code == 400
    assert not FavoriteManga.objects.filter(user=user).exists()
