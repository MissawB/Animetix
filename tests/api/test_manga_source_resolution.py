"""Quelle source alimente la ChapterList d'une fiche.

`_sync_chapters_from_external` extrayait la source de l'identifiant
(`suwayomi:<source>:<id>`). Une fiche AniList n'a rien a extraire — c'est
precisement le cas que cette fonctionnalite ouvre.
"""

from unittest.mock import MagicMock

import pytest
from animetix.models import MangaSourceBinding, MediaItem
from core.domain.services.manga_service import MangaService


@pytest.fixture
def service():
    adapter = MagicMock()
    adapter.get_chapters.return_value = []
    repository = MagicMock()
    return MangaService(manga_repository=repository, suwayomi_adapter=adapter), adapter


@pytest.mark.django_db
def test_la_liaison_active_prime_sur_l_identifiant(service):
    """Une oeuvre importee peut etre rebasculee sur une autre source sans que
    son identifiant historique la ramene en arriere au rafraichissement."""
    svc, adapter = service
    manga = MediaItem.objects.create(
        external_id="suwayomi:111:42", media_type="Manga", title="One Piece"
    )
    MangaSourceBinding.objects.create(
        manga=manga,
        source_id="222",
        suwayomi_manga_id="777",
        source_name="Mangakawaii",
        extension_pkg="pkg.mangakawaii",
        lang="fr",
        matched_title="One Piece",
        is_active=True,
    )

    assert svc._resolve_suwayomi_manga_id("suwayomi:111:42", manga) == "777"


@pytest.mark.django_db
def test_sans_liaison_l_identifiant_sert_de_repli(service):
    """Ce repli garde en marche TOUTES les oeuvres deja importees, sans
    migration de donnees ni retro-remplissage."""
    svc, _ = service
    manga = MediaItem.objects.create(
        external_id="suwayomi:111:42", media_type="Manga", title="One Piece"
    )

    assert svc._resolve_suwayomi_manga_id("suwayomi:111:42", manga) == "42"


@pytest.mark.django_db
def test_une_liaison_INACTIVE_ne_sert_pas(service):
    svc, _ = service
    manga = MediaItem.objects.create(
        external_id="suwayomi:111:42", media_type="Manga", title="One Piece"
    )
    MangaSourceBinding.objects.create(
        manga=manga,
        source_id="222",
        suwayomi_manga_id="777",
        source_name="Mangakawaii",
        extension_pkg="pkg.mangakawaii",
        lang="fr",
        matched_title="One Piece",
        is_active=False,
    )

    assert svc._resolve_suwayomi_manga_id("suwayomi:111:42", manga) == "42"


@pytest.mark.django_db
def test_une_fiche_anilist_sans_liaison_n_a_aucune_source(service):
    svc, _ = service
    manga = MediaItem.objects.create(
        external_id="12345", media_type="Manga", title="One Piece"
    )

    assert svc._resolve_suwayomi_manga_id("12345", manga) is None


@pytest.mark.django_db
def test_une_fiche_anilist_AVEC_liaison_est_lisible(service):
    """Le cas que toute la fonctionnalite existe pour servir."""
    svc, _ = service
    manga = MediaItem.objects.create(
        external_id="12345", media_type="Manga", title="One Piece"
    )
    MangaSourceBinding.objects.create(
        manga=manga,
        source_id="222",
        suwayomi_manga_id="777",
        source_name="Mangakawaii",
        extension_pkg="pkg.mangakawaii",
        lang="fr",
        matched_title="One Piece",
        is_active=True,
    )

    assert svc._resolve_suwayomi_manga_id("12345", manga) == "777"
