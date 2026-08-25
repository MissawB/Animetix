"""Écriture réservée au propriétaire.

Suwayomi est MONO-utilisateur : une file de téléchargement, un jeu
d'extensions, pour tout le site. En ligne, laisser ces routes ouvertes signifie
qu'un visiteur remplit la file de tout le monde, ou désinstalle une extension
pour tout le monde. La régression correspondante est totalement silencieuse —
d'où ce fichier.
"""

import pytest
from django.contrib.auth import get_user_model
from django.urls import reverse
from rest_framework.test import APIClient

WRITE_ROUTES = [
    ("api_suwayomi_downloads", {"media_id": 1, "chapter_numbers": [1]}),
    ("api_suwayomi_downloads_stop", {}),
    ("api_suwayomi_extensions_action", {"ids": ["x"], "action": "install"}),
]


@pytest.fixture
def plain_user(db):
    return get_user_model().objects.create_user(username="visiteur", password="x")


@pytest.fixture
def staff_user(db):
    return get_user_model().objects.create_user(
        username="proprio", password="x", is_staff=True
    )


@pytest.mark.django_db
@pytest.mark.parametrize("route,payload", WRITE_ROUTES)
def test_un_anonyme_ne_peut_pas_ecrire(route, payload):
    res = APIClient().post(reverse(route), payload, format="json")
    assert res.status_code in (401, 403)


@pytest.mark.django_db
@pytest.mark.parametrize("route,payload", WRITE_ROUTES)
def test_un_compte_ordinaire_ne_peut_pas_ecrire(route, payload, plain_user):
    """Être connecté ne suffit pas : l'état modifié est celui du serveur, pas
    celui de l'utilisateur."""
    client = APIClient()
    client.force_authenticate(user=plain_user)

    res = client.post(reverse(route), payload, format="json")

    assert res.status_code == 403


@pytest.mark.django_db
@pytest.mark.parametrize("route,payload", WRITE_ROUTES)
def test_le_staff_passe_la_barriere_de_permission(route, payload, staff_user):
    """On n'affirme pas un 200 : sans Suwayomi joignable la vue rend 503. Ce
    qui compte est que la permission ne soit PAS la cause du refus."""
    client = APIClient()
    client.force_authenticate(user=staff_user)

    res = client.post(reverse(route), payload, format="json")

    assert res.status_code not in (401, 403)


@pytest.mark.django_db
def test_la_lecture_reste_publique():
    """La décision produit est « lecture pour tous » : ce test rougit si un
    resserrement zélé emporte aussi les routes de lecture."""
    for route in ("api_suwayomi_sources", "api_suwayomi_downloads"):
        res = APIClient().get(reverse(route))
        assert res.status_code not in (401, 403), route
