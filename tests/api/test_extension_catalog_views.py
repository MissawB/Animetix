"""Les routes servies par le miroir.

La promesse tient en une phrase : ouvrir l'explorateur ne doit plus rien
demander à Suwayomi. Ces tests la mesurent au seul endroit où elle peut se
briser — le câblage des vues.
"""

from unittest.mock import MagicMock

import pytest
from animetix.containers import get_container
from animetix.models import SuwayomiExtension, SuwayomiSource
from django.urls import reverse

SOURCES = [
    {"id": "1", "name": "MangaDex", "lang": "fr", "pkg": "pkg.mangadex"},
    {"id": "2", "name": "AnimeSama", "lang": "fr", "pkg": "pkg.animesama"},
]

EXTENSIONS = [
    {"pkgName": "pkg.mangadex", "name": "MangaDex", "isInstalled": True},
    {"pkgName": "pkg.animesama", "name": "AnimeSama", "isInstalled": True},
]


@pytest.fixture
def adaptateur():
    """Double d'adaptateur, ET remise à zéro du service qui le TIENT.

    `extension_catalog_service` est un Singleton : sans ce `reset()`, il garde
    le premier adaptateur vu et les tests partent vers un vrai Suwayomi.
    """
    mock = MagicMock()
    mock.get_sources.return_value = SOURCES
    mock.get_extensions.return_value = EXTENSIONS
    container = get_container()
    container.persistence.suwayomi_adapter.override(mock)
    container.core.extension_catalog_service.reset()

    assert container.core.extension_catalog_service().suwayomi_adapter is mock

    yield mock

    container.persistence.suwayomi_adapter.reset_last_overriding()
    container.core.extension_catalog_service.reset()


def _miroir():
    extension = SuwayomiExtension.objects.create(pkg="pkg.mangadex", name="MangaDex")
    SuwayomiSource.objects.create(
        source_id="1", extension=extension, name="MangaDex", lang="fr"
    )


@pytest.mark.django_db
def test_la_liste_des_sources_ne_TOUCHE_PAS_suwayomi_quand_le_miroir_est_plein(
    client, adaptateur
):
    """Le cœur du sujet : quatre écrans demandent cette liste, et chacun
    réveillait la VM pour une liste qui ne bouge qu'à une installation."""
    _miroir()

    reponse = client.get(reverse("api_suwayomi_sources"))

    assert reponse.status_code == 200
    assert reponse.json() == [
        {"id": "1", "name": "MangaDex", "lang": "fr", "pkg": "pkg.mangadex"}
    ]
    adaptateur.get_sources.assert_not_called()
    adaptateur.get_extensions.assert_not_called()


@pytest.mark.django_db
def test_un_miroir_VIDE_s_amorce_au_lieu_de_mentir(client, adaptateur):
    """Rendre une liste vide ferait croire à un Suwayomi sans extension, et
    l'explorateur s'afficherait désert. On paie donc UN réveil, une fois."""
    assert SuwayomiSource.objects.count() == 0

    reponse = client.get(reverse("api_suwayomi_sources"))

    assert reponse.status_code == 200
    assert len(reponse.json()) == 2
    adaptateur.get_sources.assert_called_once()
    # Et le miroir est désormais plein : l'appel suivant ne coûtera rien.
    assert SuwayomiSource.objects.count() == 2


@pytest.mark.django_db
def test_le_rafraichissement_exige_un_compte(client, adaptateur):
    """Il réveille la machine : même règle que la découverte."""
    reponse = client.post(reverse("api_suwayomi_catalog_refresh"))

    assert reponse.status_code in (401, 403)
    adaptateur.get_sources.assert_not_called()


@pytest.mark.django_db
def test_le_rafraichissement_rejoue_le_miroir(admin_client, adaptateur):
    reponse = admin_client.post(reverse("api_suwayomi_catalog_refresh"))

    assert reponse.status_code == 200
    corps = reponse.json()
    assert corps["extensions"] == 2
    assert corps["sources"] == 2
    assert corps["synced_at"] is not None


@pytest.mark.django_db
def test_un_suwayomi_muet_rend_409_et_LAISSE_le_miroir(admin_client, adaptateur):
    """La demande était valide, c'est l'état de l'amont qui l'empêche — et
    surtout le miroir précédent doit survivre."""
    _miroir()
    adaptateur.get_sources.return_value = []

    reponse = admin_client.post(reverse("api_suwayomi_catalog_refresh"))

    assert reponse.status_code == 409
    assert reponse.json()["error"] == "catalogue_vide"
    assert SuwayomiSource.objects.count() == 1
