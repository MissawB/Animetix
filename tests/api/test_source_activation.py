"""Bascule d'une fiche vers une autre source.

Le principe verrouille ici : on GARDE ce qui reste vrai d'une source a l'autre,
on JETTE ce qui devient un mensonge.
"""

from unittest.mock import MagicMock

import pytest
from animetix.models import (
    MangaChapter,
    MangaPage,
    MangaReadingProgress,
    MangaSourceBinding,
    MediaItem,
)
from core.domain.services.source_activation_service import SourceActivationService
from django.contrib.auth import get_user_model


@pytest.fixture
def manga(db):
    return MediaItem.objects.create(
        external_id="one-piece", media_type="Manga", title="One Piece"
    )


@pytest.fixture
def bindings(manga):
    ancienne = MangaSourceBinding.objects.create(
        manga=manga,
        source_id="111",
        suwayomi_manga_id="42",
        source_name="Scan VF",
        extension_pkg="pkg.scanvf",
        lang="fr",
        matched_title="One Piece",
        is_active=True,
    )
    nouvelle = MangaSourceBinding.objects.create(
        manga=manga,
        source_id="222",
        suwayomi_manga_id="777",
        source_name="Mangakawaii",
        extension_pkg="pkg.mangakawaii",
        lang="fr",
        matched_title="One Piece",
        is_active=False,
    )
    return ancienne, nouvelle


def _service(chapters):
    from adapters.persistence.django_manga_repository_adapter import (
        DjangoMangaRepositoryAdapter,
    )

    adapter = MagicMock()
    adapter.get_chapters.return_value = chapters
    return SourceActivationService(
        suwayomi_adapter=adapter, manga_repository=DjangoMangaRepositoryAdapter()
    )


@pytest.mark.django_db
def test_activer_desactive_la_precedente(manga, bindings):
    ancienne, nouvelle = bindings
    _service([{"id": "n1", "chapterNumber": 1.0, "name": "Ch.1"}]).activate(nouvelle.id)

    ancienne.refresh_from_db()
    nouvelle.refresh_from_db()
    assert ancienne.is_active is False
    assert nouvelle.is_active is True


@pytest.mark.django_db
def test_les_chapitres_pointent_vers_la_nouvelle_source(manga, bindings):
    _, nouvelle = bindings
    MangaChapter.objects.create(manga=manga, number=1.0, title="Ch.1", external_id="v1")

    _service([{"id": "n1", "chapterNumber": 1.0, "name": "Chapitre 1"}]).activate(
        nouvelle.id
    )

    chapitre = MangaChapter.objects.get(manga=manga, number=1.0)
    assert chapitre.external_id == "n1"


@pytest.mark.django_db
def test_is_read_et_les_signets_SURVIVENT(manga, bindings):
    """« J'en suis au chapitre 500 » reste vrai quelle que soit la source."""
    _, nouvelle = bindings
    user = get_user_model().objects.create_user(username="lecteur", password="x")
    chapitre = MangaChapter.objects.create(manga=manga, number=1.0, external_id="v1")
    MangaReadingProgress.objects.create(
        user=user, chapter=chapitre, is_read=True, is_bookmarked=True, last_page_read=14
    )

    _service([{"id": "n1", "chapterNumber": 1.0, "name": "Ch.1"}]).activate(nouvelle.id)

    progression = MangaReadingProgress.objects.get(user=user, chapter=chapitre)
    assert progression.is_read is True
    assert progression.is_bookmarked is True


@pytest.mark.django_db
def test_last_page_read_est_REMIS_A_ZERO(manga, bindings):
    """La page 14 d'une source n'est pas la page 14 d'une autre : la conserver
    rouvrirait le chapitre au mauvais endroit EN PRETENDANT que c'est le bon."""
    _, nouvelle = bindings
    user = get_user_model().objects.create_user(username="lecteur", password="x")
    chapitre = MangaChapter.objects.create(manga=manga, number=1.0, external_id="v1")
    MangaReadingProgress.objects.create(
        user=user, chapter=chapitre, is_read=True, last_page_read=14
    )

    _service([{"id": "n1", "chapterNumber": 1.0, "name": "Ch.1"}]).activate(nouvelle.id)

    assert (
        MangaReadingProgress.objects.get(user=user, chapter=chapitre).last_page_read
        == 0
    )


@pytest.mark.django_db
def test_un_chapitre_absent_devient_indisponible_sans_perdre_sa_progression(
    manga, bindings
):
    """Le supprimer emporterait la progression par CASCADE. On le marque."""
    _, nouvelle = bindings
    user = get_user_model().objects.create_user(username="lecteur", password="x")
    orphelin = MangaChapter.objects.create(manga=manga, number=99.0, external_id="v99")
    MangaReadingProgress.objects.create(user=user, chapter=orphelin, is_read=True)

    _service([{"id": "n1", "chapterNumber": 1.0, "name": "Ch.1"}]).activate(nouvelle.id)

    orphelin.refresh_from_db()
    assert orphelin.is_available is False
    assert MangaReadingProgress.objects.get(user=user, chapter=orphelin).is_read is True


@pytest.mark.django_db
def test_un_chapitre_revu_redevient_disponible(manga, bindings):
    _, nouvelle = bindings
    chapitre = MangaChapter.objects.create(
        manga=manga, number=1.0, external_id="v1", is_available=False
    )

    _service([{"id": "n1", "chapterNumber": 1.0, "name": "Ch.1"}]).activate(nouvelle.id)

    chapitre.refresh_from_db()
    assert chapitre.is_available is True


@pytest.mark.django_db
def test_les_pages_de_l_ancienne_source_sont_purgees(manga, bindings):
    """Elles appartiennent a l'ancienne source, et rien n'a de progression
    accrochee a elles."""
    _, nouvelle = bindings
    chapitre = MangaChapter.objects.create(manga=manga, number=1.0, external_id="v1")
    MangaPage.objects.create(chapter=chapitre, number=0, image_url="http://vieux/0.jpg")

    _service([{"id": "n1", "chapterNumber": 1.0, "name": "Ch.1"}]).activate(nouvelle.id)

    assert MangaPage.objects.filter(chapter=chapitre).count() == 0


@pytest.mark.django_db
def test_les_pages_d_un_chapitre_INCHANGE_sont_conservees(manga, bindings):
    """Reactiver la meme source ne doit pas jeter le cache : seuls les chapitres
    dont l'external_id CHANGE sont purges."""
    _, nouvelle = bindings
    chapitre = MangaChapter.objects.create(manga=manga, number=1.0, external_id="n1")
    MangaPage.objects.create(chapter=chapitre, number=0, image_url="http://ok/0.jpg")

    _service([{"id": "n1", "chapterNumber": 1.0, "name": "Ch.1"}]).activate(nouvelle.id)

    assert MangaPage.objects.filter(chapter=chapitre).count() == 1


@pytest.mark.django_db
def test_une_source_muette_ne_vide_PAS_la_fiche(manga, bindings):
    """`get_chapters` avale les erreurs et rend `{}` : une liste vide ne
    distingue pas « plus de chapitres » de « la requete a echoue ». Marquer
    toute la fiche indisponible sur ce signal viderait une bibliotheque sur une
    panne passagere."""
    from core.domain.services.source_activation_service import EmptySourceError

    ancienne, nouvelle = bindings
    chapitre = MangaChapter.objects.create(manga=manga, number=1.0, external_id="v1")

    with pytest.raises(EmptySourceError):
        _service([]).activate(nouvelle.id)

    chapitre.refresh_from_db()
    assert chapitre.is_available is True


@pytest.mark.django_db
def test_une_source_muette_laisse_la_liaison_precedente_active(manga, bindings):
    """La transaction annule tout : l'etat d'avant est integralement preserve."""
    from core.domain.services.source_activation_service import EmptySourceError

    ancienne, nouvelle = bindings

    with pytest.raises(EmptySourceError):
        _service([]).activate(nouvelle.id)

    ancienne.refresh_from_db()
    nouvelle.refresh_from_db()
    assert ancienne.is_active is True
    assert nouvelle.is_active is False


@pytest.mark.django_db
def test_l_activation_renseigne_le_decompte_de_chapitres(manga, bindings):
    """Aucun autre chemin de production ne l'ecrit : la decouverte ne l'a pas
    sans un appel de plus. Sans cette ligne la fiche affiche « — ch » a vie."""
    _, nouvelle = bindings
    chapitres = [
        {"id": f"n{i}", "chapterNumber": float(i), "name": f"Ch.{i}"}
        for i in range(1, 309)
    ]

    resultat = _service(chapitres).activate(nouvelle.id)

    nouvelle.refresh_from_db()
    assert nouvelle.chapter_count == 308
    assert resultat["synced"] == 308


@pytest.mark.django_db
def test_le_decompte_suit_la_source_a_la_BAISSE(manga, bindings):
    """Rebasculer sur une source plus pauvre doit corriger le chiffre affiche,
    pas garder l'ancien maximum."""
    ancienne, nouvelle = bindings
    nouvelle.chapter_count = 1196
    nouvelle.save(update_fields=["chapter_count"])

    _service([{"id": "n1", "chapterNumber": 1.0, "name": "Ch.1"}]).activate(nouvelle.id)

    nouvelle.refresh_from_db()
    assert nouvelle.chapter_count == 1


@pytest.mark.django_db
def test_is_available_atteint_la_charge_utile_du_serialiseur(manga, bindings):
    """Ecrit par le service et lu par PERSONNE : sans ce champ expose, la liste
    proposait des liens normaux vers les chapitres absents de la nouvelle
    source, et on lisait les pages en cache de l'ancienne."""
    from animetix.serializers import MangaChapterSerializer

    _, nouvelle = bindings
    MangaChapter.objects.create(manga=manga, number=1.0, title="Ch.1", external_id="v1")
    MangaChapter.objects.create(
        manga=manga, number=900.0, title="Ch.900", external_id="v900"
    )

    _service([{"id": "n1", "chapterNumber": 1.0, "name": "Ch.1"}]).activate(nouvelle.id)

    charge = MangaChapterSerializer(
        MangaChapter.objects.filter(manga=manga).order_by("number"), many=True
    ).data
    assert {c["number"]: c["is_available"] for c in charge} == {1.0: True, 900.0: False}
