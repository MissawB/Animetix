"""Cache des pages de manga.

Sans en-tête de cache, chaque relecture d'un chapitre refait transiter une
vingtaine d'images par Cloud Run : de l'egress facturé, et surtout des requêtes
qui réveillent ou maintiennent éveillée la VM. Une page de manga est immuable :
c'est ce qui décide si le modèle de réveil à la demande coûte trois dollars par
mois ou quinze.
"""

import base64
from unittest.mock import MagicMock, patch

import pytest
from django.urls import reverse
from rest_framework.test import APIClient

# Chemin relatif : le proxy le préfixe par SUWAYOMI_URL, ce qui le fait passer
# le contrôle anti-SSRF sans dépendre de la valeur configurée.
PAGE_PATH = b"/api/v1/manga/1/chapter/1/page/0"


def _encoded():
    return base64.b64encode(PAGE_PATH).decode()


def _upstream(status_code, content=b"", content_type=None):
    fake = MagicMock()
    fake.status_code = status_code
    fake.content = content
    fake.headers = {"Content-Type": content_type} if content_type else {}
    return fake


@pytest.mark.django_db
def test_les_pages_sont_mises_en_cache():
    with patch(
        "animetix.api.core.suwayomi.safe_http_request",
        return_value=_upstream(200, b"\xff\xd8\xff", "image/jpeg"),
    ):
        res = APIClient().get(
            reverse("api_suwayomi_image_proxy"), {"page_url": _encoded()}
        )

    assert res.status_code == 200
    assert "public" in res["Cache-Control"]
    assert "max-age=604800" in res["Cache-Control"]


@pytest.mark.django_db
def test_une_erreur_amont_n_est_jamais_mise_en_cache():
    """Mettre un 404 en cache une semaine graverait une page manquante pour
    tous les lecteurs, y compris après correction côté source."""
    with patch(
        "animetix.api.core.suwayomi.safe_http_request",
        return_value=_upstream(404),
    ):
        res = APIClient().get(
            reverse("api_suwayomi_image_proxy"), {"page_url": _encoded()}
        )

    assert res.status_code == 404
    assert not res.has_header("Cache-Control")
