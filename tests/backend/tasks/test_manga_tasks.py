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
    """Le double d'adaptateur, ET la remise à zéro des services qui le TIENNENT.

    `source_activation_service` est un Singleton : construit une première fois
    avec le vrai adaptateur, il le garde. Sans ce `reset()`, la tâche partait
    interroger un vrai Suwayomi — mesuré : le test rendait « 5 nouveaux
    chapitres », soit les 6 chapitres réels de l'œuvre 853 moins celui déjà en
    base. Une suite verte sur une machine sans Suwayomi, une suite fausse sur
    une machine qui en fait tourner un.
    """
    mock = MagicMock()
    container = get_container()
    container.persistence.suwayomi_adapter.override(mock)
    container.core.source_activation_service.reset()

    # L'identité, pas `hasattr` : c'est le CÂBLAGE qui est sous test.
    assert container.core.source_activation_service().suwayomi_adapter is mock

    yield mock

    container.persistence.suwayomi_adapter.reset_last_overriding()
    container.core.source_activation_service.reset()


def _binding(manga, **over):
    from animetix.models import MangaSourceBinding

    defaults = dict(
        manga=manga,
        source_id="src-1",
        suwayomi_manga_id="853",
        source_name="AnimeSama",
        extension_pkg="pkg.animesama",
        lang="fr",
        matched_title=manga.title,
        chapter_count=None,
        is_active=True,
    )
    defaults.update(over)
    return MangaSourceBinding.objects.create(**defaults)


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
def test_suit_la_SOURCE_ACTIVE_d_une_fiche_sans_schema_suwayomi(
    test_user, mock_suwayomi_adapter
):
    """Le cas que l'ancienne tâche ne voyait pas.

    Une fiche AniList lue à travers une liaison n'a pas d'`external_id`
    `suwayomi:` : elle tombait dans la branche qui inventait des chapitres.
    """
    manga = MediaItem.objects.create(
        external_id="116778", media_type="Manga", title="Chainsaw Man"
    )
    FavoriteManga.objects.create(user=test_user, manga=manga)
    _binding(manga)
    MangaChapter.objects.create(
        manga=manga, number=1.0, title="Chapitre 1", external_id="c1"
    )
    mock_suwayomi_adapter.get_chapters.return_value = [
        {"id": "c1", "chapterNumber": 1.0, "name": "Chapitre 1"},
        {"id": "c2", "chapterNumber": 2.0, "name": "Chapitre 2"},
    ]

    result = check_manga_updates_task()

    assert "Synced 1 new chapters." in result
    assert MangaChapter.objects.get(manga=manga, number=2.0).title == "Chapitre 2"
    # La source consultée est celle de la LIAISON, pas l'external_id.
    mock_suwayomi_adapter.get_chapters.assert_called_with("853")
    notif = Notification.objects.get(user=test_user)
    assert "Chainsaw Man" in notif.message
    assert notif.link == "/media/manga/116778/2.0/"


@pytest.mark.django_db
def test_marque_indisponible_ce_que_la_source_active_ne_rend_plus(
    test_user, mock_suwayomi_adapter
):
    """Déléguer à l'activation, c'est hériter de sa rigueur : un chapitre retiré
    par la source est marqué, jamais supprimé — la progression est en cascade."""
    manga = MediaItem.objects.create(
        external_id="116778", media_type="Manga", title="Chainsaw Man"
    )
    FavoriteManga.objects.create(user=test_user, manga=manga)
    _binding(manga)
    MangaChapter.objects.create(
        manga=manga, number=1.0, title="Chapitre 1", external_id="c1"
    )
    MangaChapter.objects.create(
        manga=manga, number=9.0, title="Chapitre 9", external_id="c9"
    )
    mock_suwayomi_adapter.get_chapters.return_value = [
        {"id": "c1", "chapterNumber": 1.0, "name": "Chapitre 1"},
    ]

    check_manga_updates_task()

    assert MangaChapter.objects.get(manga=manga, number=9.0).is_available is False
    assert MangaChapter.objects.get(manga=manga, number=1.0).is_available is True


@pytest.mark.django_db
def test_une_source_MUETTE_ne_vide_pas_la_fiche(test_user, mock_suwayomi_adapter):
    """`get_chapters` avale les erreurs et rend une liste vide : traiter ça comme
    « plus aucun chapitre » viderait une bibliothèque sur une panne passagère."""
    manga = MediaItem.objects.create(
        external_id="116778", media_type="Manga", title="Chainsaw Man"
    )
    FavoriteManga.objects.create(user=test_user, manga=manga)
    _binding(manga)
    MangaChapter.objects.create(
        manga=manga, number=1.0, title="Chapitre 1", external_id="c1"
    )
    mock_suwayomi_adapter.get_chapters.return_value = []

    result = check_manga_updates_task()

    assert "Synced 0 new chapters." in result
    assert MangaChapter.objects.get(manga=manga, number=1.0).is_available is True
    assert not Notification.objects.filter(user=test_user).exists()


@pytest.mark.django_db
def test_suwayomi_manga_updates(test_user, mock_suwayomi_adapter):
    """L'ancien schéma `suwayomi:<source>:<id>`, SANS liaison : les fiches
    ajoutées par l'ancien parcours doivent continuer d'être suivies."""
    manga = MediaItem.objects.create(
        external_id="suwayomi:1:123",
        media_type="Manga",
        title="One Piece",
        metadata={"source_id": "1", "suwayomi_id": "123"},
    )
    FavoriteManga.objects.create(user=test_user, manga=manga)

    mock_suwayomi_adapter.get_chapters.return_value = [
        {"id": "ch1_ext", "chapterNumber": 1.0, "name": "Romance Dawn"}
    ]

    result = check_manga_updates_task()
    assert "Synced 1 new chapters." in result
    mock_suwayomi_adapter.get_chapters.assert_called_with("123")

    chapter = MangaChapter.objects.get(manga=manga, number=1.0)
    assert chapter.title == "Romance Dawn"
    assert chapter.external_id == "ch1_ext"

    notif = Notification.objects.get(user=test_user)
    assert "One Piece" in notif.message
    assert "1.0" in notif.message
    assert notif.link == "/media/manga/suwayomi:1:123/1.0/"

    # Deuxième passage : rien de neuf, donc rien de synchronisé.
    mock_suwayomi_adapter.get_chapters.return_value = [
        {"id": "ch1_ext", "chapterNumber": 1.0, "name": "Romance Dawn"}
    ]
    result = check_manga_updates_task()
    assert "Synced 0 new chapters." in result
