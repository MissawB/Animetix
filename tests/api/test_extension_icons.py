"""Les logos d'extension, et la promesse qu'ils portent.

L'enjeu n'est pas l'image : c'est que la fiche ne réveille JAMAIS la VM pour
l'afficher. Le service capture pendant la découverte, la vue sert depuis la base.
"""

from unittest.mock import MagicMock

import pytest
from animetix.models import SuwayomiExtension
from core.domain.services.extension_icon_service import ExtensionIconService
from django.urls import reverse

PNG = b"\x89PNG\r\n\x1a\n-faux-mais-non-vide"


def _service(adapter):
    return ExtensionIconService(suwayomi_adapter=adapter)


@pytest.mark.django_db
def test_capture_les_icones_manquantes():
    adapter = MagicMock()
    adapter.get_extension_icon.return_value = {
        "content_type": "image/png",
        "data": PNG,
    }

    ajoutees = _service(adapter).ensure(["pkg.a", "pkg.b"])

    assert ajoutees == {"pkg.a", "pkg.b"}
    assert SuwayomiExtension.objects.exclude(icon=None).count() == 2
    assert bytes(SuwayomiExtension.objects.get(pkg="pkg.a").icon) == PNG


@pytest.mark.django_db
def test_ne_retelecharge_JAMAIS_une_icone_connue():
    """Re-télécharger 29 images à chaque découverte rallongerait un geste déjà
    lent, pour des logos qui ne bougent qu'à une mise à jour d'extension."""
    SuwayomiExtension.objects.create(pkg="pkg.a", icon=PNG)
    adapter = MagicMock()
    adapter.get_extension_icon.return_value = {"content_type": "image/png", "data": PNG}

    ajoutees = _service(adapter).ensure(["pkg.a"])

    assert ajoutees == set()
    adapter.get_extension_icon.assert_not_called()


@pytest.mark.django_db
def test_une_icone_qui_echoue_n_interrompt_pas_les_suivantes():
    adapter = MagicMock()
    adapter.get_extension_icon.side_effect = [
        RuntimeError("source injoignable"),
        {"content_type": "image/png", "data": PNG},
    ]

    ajoutees = _service(adapter).ensure(["pkg.a", "pkg.b"])

    # `ensure` trie les paquets : pkg.a échoue, pkg.b doit quand même passer.
    assert ajoutees == {"pkg.b"}


@pytest.mark.django_db
def test_une_reponse_vide_ne_cree_pas_de_ligne():
    """Enregistrer zéro octet graverait une image cassée jusqu'à la prochaine
    mise à jour d'extension."""
    adapter = MagicMock()
    adapter.get_extension_icon.return_value = {"content_type": "image/png", "data": b""}

    assert _service(adapter).ensure(["pkg.a"]) == set()
    assert SuwayomiExtension.objects.exclude(icon=None).count() == 0


@pytest.mark.django_db
def test_la_vue_sert_l_icone_sans_toucher_a_suwayomi(client):
    SuwayomiExtension.objects.create(
        pkg="pkg.a", icon_content_type="image/png", icon=PNG
    )

    reponse = client.get(reverse("api_manga_extension_icon", args=["pkg.a"]))

    assert reponse.status_code == 200
    assert reponse["Content-Type"] == "image/png"
    assert reponse.content == PNG
    assert "max-age=604800" in reponse["Cache-Control"]


@pytest.mark.django_db
def test_la_vue_est_publique_et_rend_404_sans_cache(client):
    """Un 404 mis en cache une semaine graverait l'absence chez tous les
    lecteurs, y compris après la capture du logo."""
    reponse = client.get(reverse("api_manga_extension_icon", args=["pkg.inconnu"]))

    assert reponse.status_code == 404
    assert not reponse.has_header("Cache-Control")
