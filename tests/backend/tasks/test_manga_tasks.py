from unittest.mock import MagicMock

import pytest
from animetix.containers import get_container
from animetix.models import FavoriteManga, MangaChapter, MediaItem, Notification
from animetix.tasks.manga_tasks import check_manga_updates_task
from django.contrib.auth.models import User


@pytest.fixture
def test_user(db):
    return User.objects.create_user(username="testuser", password="password")


@pytest.fixture
def mock_suwayomi_adapter():
    mock = MagicMock()
    container = get_container()
    container.persistence.suwayomi_adapter.override(mock)
    yield mock
    container.persistence.suwayomi_adapter.reset_last_overriding()


@pytest.mark.django_db
def test_une_fiche_sans_source_n_INVENTE_pas_de_chapitre(test_user):
    """La tâche fabriquait un chapitre pour toute œuvre hors schéma `suwayomi:`.

    Le commentaire disait « for local testing/CI », mais rien ne gardait la
    branche : en production, toute fiche AniList mise en favori recevait un
    « Chapitre N (Mock) » et une VRAIE notification, toutes les six heures.
    """
    manga = MediaItem.objects.create(
        external_id="128594", media_type="Manga", title="ONE PIECE episode A"
    )
    FavoriteManga.objects.create(user=test_user, manga=manga)
    MangaChapter.objects.create(manga=manga, number=1.0, title="Chapitre 1")

    result = check_manga_updates_task()

    assert "Synced 0 new chapters." in result
    assert not MangaChapter.objects.filter(manga=manga, number=2.0).exists()
    assert not Notification.objects.filter(user=test_user).exists()


@pytest.mark.django_db
def test_suwayomi_manga_updates(test_user, mock_suwayomi_adapter):
    # 1. Create a suwayomi manga and link user
    manga = MediaItem.objects.create(
        external_id="suwayomi:1:123",
        media_type="Manga",
        title="One Piece",
        metadata={"source_id": "1", "suwayomi_id": "123"},
    )
    FavoriteManga.objects.create(user=test_user, manga=manga)

    # 2. Mock Suwayomi get_chapters response
    mock_suwayomi_adapter.get_chapters.return_value = [
        {"id": "ch1_ext", "chapterNumber": 1.0, "name": "Romance Dawn"}
    ]

    # 3. Run task
    result = check_manga_updates_task()
    assert "Synced 1 new chapters." in result

    # 4. Verify chapter 1 was saved in DB
    chapter = MangaChapter.objects.get(manga=manga, number=1.0)
    assert chapter.title == "Romance Dawn"
    assert chapter.external_id == "ch1_ext"

    # 5. Verify notification
    notif = Notification.objects.get(user=test_user)
    assert "One Piece" in notif.message
    assert "1.0" in notif.message
    assert notif.link == "/media/manga/suwayomi:1:123/1.0/"

    # 6. Run again - should not sync any new chapters
    mock_suwayomi_adapter.get_chapters.return_value = [
        {"id": "ch1_ext", "chapterNumber": 1.0, "name": "Romance Dawn"}
    ]
    result = check_manga_updates_task()
    assert "Synced 0 new chapters." in result
