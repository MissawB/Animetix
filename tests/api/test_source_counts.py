"""Compter les chapitres d'une source sans la basculer.

Ce qui est sous test n'est pas l'arithmétique : c'est que compter ne change
rien d'autre, et qu'une source muette reste une INCONNUE — pas un zéro.
"""

from unittest.mock import MagicMock

import pytest
from animetix.models import MangaSourceBinding, MediaItem
from core.domain.services.source_count_service import (
    SourceCountService,
    TooManyBindingsError,
)


@pytest.fixture
def manga(db):
    return MediaItem.objects.create(
        external_id="chainsaw", media_type="Manga", title="Chainsaw Man"
    )


def _binding(manga, **over):
    defaults = dict(
        manga=manga,
        source_id="s1",
        suwayomi_manga_id="853",
        source_name="AnimeSama",
        extension_pkg="pkg.animesama",
        lang="fr",
        matched_title="Chainsaw Man",
        chapter_count=None,
        is_active=False,
    )
    defaults.update(over)
    return MangaSourceBinding.objects.create(**defaults)


def _service(retours):
    adapter = MagicMock()
    adapter.get_chapters.side_effect = lambda sid: retours.get(str(sid), [])
    return SourceCountService(suwayomi_adapter=adapter), adapter


@pytest.mark.django_db
def test_ecrit_le_nombre_de_chapitres(manga):
    b = _binding(manga, suwayomi_manga_id="510")
    service, _ = _service({"510": [{"id": i} for i in range(233)]})

    res = service.count("chainsaw", [b.pk])

    assert res["counts"] == {b.pk: 233}
    b.refresh_from_db()
    assert b.chapter_count == 233


@pytest.mark.django_db
def test_une_source_muette_reste_INCONNUE_et_pas_zero(manga):
    """`get_chapters` avale les erreurs et rend une liste vide : écrire 0
    graverait une panne passagère en « source la moins fournie »."""
    b = _binding(manga, suwayomi_manga_id="999")
    service, _ = _service({})

    res = service.count("chainsaw", [b.pk])

    assert res["counts"] == {}
    assert res["unreachable"] == [b.pk]
    b.refresh_from_db()
    assert b.chapter_count is None


@pytest.mark.django_db
def test_compter_ne_bascule_RIEN(manga):
    """Compter n'est pas activer : ni la source active, ni les chapitres de la
    fiche ne doivent bouger."""
    actif = _binding(manga, source_id="a", suwayomi_manga_id="1", is_active=True)
    autre = _binding(manga, source_id="b", suwayomi_manga_id="2")
    service, adapter = _service({"1": [{"id": 1}], "2": [{"id": 1}, {"id": 2}]})

    service.count("chainsaw", [autre.pk])

    actif.refresh_from_db()
    autre.refresh_from_db()
    assert actif.is_active is True
    assert autre.is_active is False
    # Une seule source sondée : celle qu'on a demandée.
    assert adapter.get_chapters.call_count == 1


@pytest.mark.django_db
def test_une_source_qui_leve_n_empeche_pas_les_autres(manga):
    a = _binding(manga, source_id="a", suwayomi_manga_id="1")
    b = _binding(manga, source_id="b", suwayomi_manga_id="2")
    adapter = MagicMock()
    adapter.get_chapters.side_effect = lambda sid: (
        (_ for _ in ()).throw(RuntimeError("source morte"))
        if str(sid) == "1"
        else [{"id": 1}, {"id": 2}, {"id": 3}]
    )
    service = SourceCountService(suwayomi_adapter=adapter)

    res = service.count("chainsaw", [a.pk, b.pk])

    assert res["counts"] == {b.pk: 3}
    assert res["unreachable"] == [a.pk]


@pytest.mark.django_db
def test_refuse_au_dela_du_plafond(manga):
    """Compter « toutes les sources » coûterait aussi cher qu'une découverte —
    exactement ce que ce geste sert à éviter."""
    service, _ = _service({})

    with pytest.raises(TooManyBindingsError):
        service.count("chainsaw", list(range(1, 22)))


@pytest.mark.django_db
def test_ignore_une_liaison_d_une_AUTRE_fiche(manga, db):
    """Le client envoie des identifiants : sans ce filtre, il pourrait faire
    compter — et réveiller la VM pour — les sources d'une autre œuvre."""
    autre_manga = MediaItem.objects.create(
        external_id="autre", media_type="Manga", title="Autre"
    )
    etranger = _binding(autre_manga, suwayomi_manga_id="1")
    service, adapter = _service({"1": [{"id": 1}]})

    res = service.count("chainsaw", [etranger.pk])

    assert res["counts"] == {}
    adapter.get_chapters.assert_not_called()


@pytest.mark.django_db
def test_la_vue_exige_un_compte(client, manga):
    """Compter réveille la VM : même règle de permission que la découverte."""
    from django.urls import reverse

    b = _binding(manga)
    reponse = client.post(
        reverse("api_manga_source_bindings_counts", args=["chainsaw"]),
        data={"binding_ids": [b.pk]},
        content_type="application/json",
    )

    assert reponse.status_code in (401, 403)


@pytest.mark.django_db
def test_la_vue_refuse_des_identifiants_qui_ne_sont_pas_des_entiers(
    admin_client, manga
):
    from django.urls import reverse

    reponse = admin_client.post(
        reverse("api_manga_source_bindings_counts", args=["chainsaw"]),
        data={"binding_ids": ["'; DROP TABLE"]},
        content_type="application/json",
    )

    assert reponse.status_code == 400
    assert reponse.json()["error"] == "invalid_binding_ids"
