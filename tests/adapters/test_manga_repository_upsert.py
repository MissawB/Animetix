"""`upsert_chapter` doit ACTUALISER, pas seulement créer.

Bug existant : `get_or_create` ignore les `defaults` sur une ligne déjà
présente, donc `external_id` ne bougeait jamais. Conséquence directe une fois la
bascule de source livrée : on lirait l'ANCIENNE source en croyant lire la
nouvelle.
"""

import pytest
from adapters.persistence.django_manga_repository_adapter import (
    DjangoMangaRepositoryAdapter,
)
from animetix.models import MangaChapter, MediaItem


@pytest.fixture
def manga(db):
    return MediaItem.objects.create(
        external_id="one-piece", media_type="Manga", title="One Piece"
    )


@pytest.mark.django_db
def test_un_chapitre_neuf_est_cree(manga):
    repo = DjangoMangaRepositoryAdapter()
    chapitre, created = repo.upsert_chapter(
        manga, 1.0, "Romance Dawn", external_id="a1"
    )
    assert created is True
    assert chapitre.external_id == "a1"


@pytest.mark.django_db
def test_un_chapitre_existant_change_de_source(manga):
    """Le test central. Sans lui, basculer de source laisse les chapitres
    pointer vers l'ancienne et personne ne le voit."""
    repo = DjangoMangaRepositoryAdapter()
    repo.upsert_chapter(manga, 1.0, "Romance Dawn", external_id="scanvf-1")

    chapitre, created = repo.upsert_chapter(
        manga, 1.0, "Chapitre 1", external_id="mangakawaii-1"
    )

    assert created is False
    assert chapitre.external_id == "mangakawaii-1"
    assert chapitre.title == "Chapitre 1"
    assert MangaChapter.objects.filter(manga=manga, number=1.0).count() == 1


@pytest.mark.django_db
def test_un_external_id_nul_n_efface_pas_l_existant(manga):
    """Une source qui ne rend pas d'identifiant ne doit pas effacer un
    identifiant valide — sinon le chapitre devient illisible."""
    repo = DjangoMangaRepositoryAdapter()
    repo.upsert_chapter(manga, 1.0, "Romance Dawn", external_id="scanvf-1")

    chapitre, _ = repo.upsert_chapter(manga, 1.0, "Romance Dawn", external_id=None)

    assert chapitre.external_id == "scanvf-1"
