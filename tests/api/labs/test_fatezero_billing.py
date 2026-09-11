"""Le transfert de style (FateZero) avalait l'echec du moteur, rendait "",
`VideoFateZeroLabView` n'y voyait aucune exception, debitait, et rendait 200
`{"video_url": ""}` -- une video vide, facturee 500 Bx (le tarif le plus eleve
du catalogue).

`transform_video_to_anime_sota` (`StudioTransformService`) delegue directement
a `inference_engine.transform_video_to_anime` -- mais `StudioTransformService`
est un Singleton du conteneur qui capture son `inference.diffusers_adapter` a
la CONSTRUCTION (mesure : overrider `diffusers_adapter` echoue des le 2e test,
le service garde le mock du 1er). Overrider directement
`container.core.studio_transform_service` (aussi un Singleton, mais celui que
la vue demande) evite le probleme : chaque test y installe son propre mock.
"""

from unittest.mock import MagicMock

import pytest
from animetix.containers import get_container
from animetix.models import Profile
from core.domain.exceptions import InferenceError
from core.domain.services.berrix_economy import FEATURE_BX_COSTS
from django.urls import reverse

COUT = FEATURE_BX_COSTS["style_transfer"]
SOLDE_INITIAL = COUT * 2


@pytest.fixture
def rich_client(api_client, django_user_model):
    user = django_user_model.objects.create_user("styliste", password="x")
    Profile.objects.filter(user=user).update(wallet_balance=SOLDE_INITIAL)
    api_client.force_authenticate(user=user)
    return api_client, user


@pytest.fixture
def service():
    mock = MagicMock()
    container = get_container()
    container.core.studio_transform_service.override(mock)
    yield mock
    container.core.studio_transform_service.reset_last_overriding()


def _solde(user):
    return Profile.objects.get(user=user).wallet_balance


def _poster(client):
    video = b"fake mp4 bytes"
    from django.core.files.uploadedfile import SimpleUploadedFile

    return client.post(
        reverse("api_video_fatezero_lab"),
        {
            "video": SimpleUploadedFile("clip.mp4", video, content_type="video/mp4"),
            "studio_style": "Ufotable",
        },
        format="multipart",
    )


@pytest.mark.django_db
def test_a_failed_style_transfer_is_a_503_and_does_not_bill(rich_client, service):
    client, user = rich_client
    service.transform_video_to_anime_sota.side_effect = InferenceError("x")

    response = _poster(client)

    assert response.status_code == 503
    assert response.data["message"]
    assert _solde(user) == SOLDE_INITIAL


@pytest.mark.django_db
def test_a_rendered_video_is_200_and_bills_the_tariff(rich_client, service):
    client, user = rich_client
    service.transform_video_to_anime_sota.return_value = "data:video/mp4;base64,AAAA"

    response = _poster(client)

    assert response.status_code == 200
    assert response.data["video_url"]
    assert _solde(user) == SOLDE_INITIAL - COUT
