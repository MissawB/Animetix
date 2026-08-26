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


@pytest.mark.django_db
def test_les_PAGES_suivent_la_liaison_active_et_non_le_prefixe(service):
    """Le lecteur d'une fiche AniList liee doit lire la SOURCE, pas la branche
    mock : `"12345".startswith("suwayomi:")` est faux, et la fiche affichait
    cinq images picsum.photos sous 308 vrais chapitres."""
    svc, adapter = service
    adapter.get_pages.return_value = ["http://src/p1.jpg", "http://src/p2.jpg"]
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
    chapitre = MagicMock()
    chapitre.manga = manga
    chapitre.external_id = "ch-900"
    chapitre.number = 900.0
    svc.repo.upsert_page.side_effect = lambda ch, idx, url: (MagicMock(), True)

    svc._sync_pages_from_external(chapitre)

    adapter.get_pages.assert_called_once_with("ch-900")
    urls = [appel.args[2] for appel in svc.repo.upsert_page.call_args_list]
    assert urls and all("picsum.photos" not in u for u in urls)


@pytest.mark.django_db
def test_sans_AUCUNE_source_la_branche_mock_reste_atteignable(service):
    """Le repli doit rester joignable : une fiche sans liaison ni prefixe n'a
    aucune source, et le mock est ce qu'elle a de mieux."""
    svc, adapter = service
    manga = MediaItem.objects.create(
        external_id="12345", media_type="Manga", title="One Piece"
    )
    chapitre = MagicMock()
    chapitre.manga = manga
    chapitre.external_id = "ch-900"
    chapitre.number = 900.0
    svc.repo.upsert_page.side_effect = lambda ch, idx, url: (MagicMock(), True)

    svc._sync_pages_from_external(chapitre)

    adapter.get_pages.assert_not_called()
    urls = [appel.args[2] for appel in svc.repo.upsert_page.call_args_list]
    assert urls and all("picsum.photos" in u for u in urls)
