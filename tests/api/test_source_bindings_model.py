"""Contraintes de la table de liaison fiche <-> sources Suwayomi.

Les deux règles verrouillées ici sont dans la BASE et pas dans du code
applicatif : une seconde vue qui oublierait de les respecter ne pourrait pas
corrompre les données.
"""

import pytest
from animetix.models import MangaSourceBinding, MediaItem
from django.db import IntegrityError, transaction


@pytest.fixture
def manga(db):
    return MediaItem.objects.create(
        external_id="one-piece", media_type="Manga", title="One Piece"
    )


def _binding(manga, **kwargs):
    defaults = dict(
        source_id="111",
        suwayomi_manga_id="42",
        source_name="Scan VF",
        extension_pkg="eu.kanade.tachiyomi.extension.fr.scanvf",
        lang="fr",
        matched_title="One Piece",
    )
    defaults.update(kwargs)
    return MangaSourceBinding.objects.create(manga=manga, **defaults)


@pytest.mark.django_db
def test_une_meme_source_ne_peut_etre_liee_deux_fois(manga):
    _binding(manga)
    with pytest.raises(IntegrityError), transaction.atomic():
        _binding(manga)


@pytest.mark.django_db
def test_deux_sources_differentes_cohabitent(manga):
    _binding(manga, source_id="111")
    _binding(manga, source_id="222", source_name="Mangakawaii")
    assert manga.source_bindings.count() == 2


@pytest.mark.django_db
def test_une_seule_source_active_par_fiche(manga):
    """La contrainte partielle rend l'incoherence IMPOSSIBLE en base. Sans elle,
    deux vues concurrentes pourraient activer chacune la leur, et la
    ChapterList servirait des chapitres de deux sources melangees."""
    _binding(manga, source_id="111", is_active=True)
    with pytest.raises(IntegrityError), transaction.atomic():
        _binding(manga, source_id="222", is_active=True)


@pytest.mark.django_db
def test_plusieurs_liaisons_inactives_cohabitent(manga):
    _binding(manga, source_id="111", is_active=False)
    _binding(manga, source_id="222", is_active=False)
    assert manga.source_bindings.filter(is_active=False).count() == 2


@pytest.mark.django_db
def test_deux_fiches_ont_chacune_leur_source_active(manga):
    """La contrainte porte sur (manga, is_active=True), pas sur is_active seul :
    ce test rougit si quelqu'un l'ecrit sans le champ `fields`."""
    autre = MediaItem.objects.create(
        external_id="naruto", media_type="Manga", title="Naruto"
    )
    _binding(manga, is_active=True)
    _binding(autre, is_active=True)
    assert MangaSourceBinding.objects.filter(is_active=True).count() == 2


@pytest.mark.django_db
def test_un_chapitre_est_disponible_par_defaut(manga):
    """`is_available` n'existe que pour marquer une ABSENCE : un chapitre
    ordinaire ne doit rien avoir a declarer."""
    from animetix.models import MangaChapter

    chapitre = MangaChapter.objects.create(manga=manga, number=1.0, title="Ch.1")
    assert chapitre.is_available is True
