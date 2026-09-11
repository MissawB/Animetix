"""`VoiceProfileIngestView` rendait 500 quand YouTube refuse le telechargement
(mesure : `yt_dlp ... HTTP Error 403: Forbidden`) -- une source externe
indisponible, pas un bug. `VoiceIngestionService.ingest_voice` leve deja
`InferenceError("Erreur lors de l'ingestion YouTube : ...")` : il suffit de
l'intercepter avant le `except Exception` generique.
"""

import pytest
from animetix.containers import get_container
from animetix.models import Profile
from core.domain.exceptions import InferenceError
from core.domain.services.berrix_economy import FEATURE_BX_COSTS
from django.urls import reverse

COUT = FEATURE_BX_COSTS["voice_ingest"]
SOLDE_INITIAL = COUT * 3


@pytest.fixture
def rich_client(api_client, django_user_model):
    user = django_user_model.objects.create_user("doubleuse-vocale", password="x")
    Profile.objects.filter(user=user).update(wallet_balance=SOLDE_INITIAL)
    api_client.force_authenticate(user=user)
    return api_client, user


@pytest.fixture
def service():
    from unittest.mock import MagicMock

    mock = MagicMock()
    container = get_container()
    container.core.voice_ingestion_service.override(mock)
    yield mock
    container.core.voice_ingestion_service.reset_last_overriding()


def _solde(user):
    return Profile.objects.get(user=user).wallet_balance


def _poster(client):
    return client.post(
        reverse("api_audio_seiyuu_ingest"),
        {
            "name": "Test Seiyuu",
            "youtube_url": "https://youtube.com/watch?v=x",
        },
        format="json",
    )


@pytest.mark.django_db
def test_a_refused_youtube_source_is_a_503_and_does_not_bill(rich_client, service):
    client, user = rich_client
    service.ingest_voice.side_effect = InferenceError(
        "Erreur lors de l'ingestion YouTube : 403"
    )

    response = _poster(client)

    assert response.status_code == 503
    assert response.data["message"]
    assert _solde(user) == SOLDE_INITIAL
