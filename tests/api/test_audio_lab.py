import base64
from unittest.mock import MagicMock, patch

import pytest
from animetix.api.labs import (
    AudioLabDataView,
    SoundscapeGenerationView,
    SpeechToSpeechLabView,
)
from animetix.containers import get_container
from animetix.models import Profile, WalletTransaction
from core.domain.exceptions import InferenceError
from core.domain.services.berrix_economy import FEATURE_BX_COSTS
from django.contrib.auth.models import User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import RequestFactory
from django.urls import reverse
from rest_framework.test import APIClient


@pytest.fixture
def dummy_video():
    return SimpleUploadedFile("clip.mp4", b"video_content", content_type="video/mp4")


@pytest.fixture
def dummy_audio():
    return SimpleUploadedFile("input.wav", b"audio_content", content_type="audio/wav")


def test_audio_lab_data_view():
    factory = RequestFactory()
    request = factory.get("/api/v1/labs/audio/")
    view = AudioLabDataView.as_view()
    response = view(request)
    assert response.status_code == 200
    assert any(tool["id"] == "soundscape" for tool in response.data["tools"])
    assert any(tool["id"] == "s2s" for tool in response.data["tools"])


def test_soundscape_generation_view(dummy_video):
    factory = RequestFactory()
    request = factory.post("/api/v1/labs/audio/soundscape/", {"video": dummy_video})

    mock_service = MagicMock()
    mock_service.generate_soundscape_for_video.return_value = (
        "http://storage.com/ambient.wav"
    )
    container = get_container()
    container.core.soundscape_service.override(mock_service)
    try:
        with (
            patch("animetix.api.labs.audio.deduct_berrix"),
            patch("animetix.api.labs.audio.ensure_berrix"),
        ):
            # Bypass permissions for testing
            view = SoundscapeGenerationView.as_view(permission_classes=[])
            response = view(request)
    finally:
        container.core.soundscape_service.reset_last_overriding()
    assert response.status_code == 200
    assert response.data["audio_url"] == "http://storage.com/ambient.wav"


def test_speech_to_speech_lab_view(dummy_audio):
    factory = RequestFactory()
    request = factory.post(
        "/api/v1/labs/audio/s2s/", {"audio": dummy_audio, "persona": "Saber"}
    )

    mock_service = MagicMock()
    mock_service.process_voice_interaction.return_value = {
        "status": "success",
        "audio_data": b"voice_output_bytes",
    }
    container = get_container()
    container.core.native_speech_llm_service.override(mock_service)
    try:
        with (
            patch("animetix.api.labs.audio.deduct_berrix"),
            patch("animetix.api.labs.audio.ensure_berrix"),
        ):
            # Bypass permissions for testing
            view = SpeechToSpeechLabView.as_view(permission_classes=[])
            response = view(request)
    finally:
        container.core.native_speech_llm_service.reset_last_overriding()
    assert response.status_code == 200
    assert response.data["audio_data"] == base64.b64encode(
        b"voice_output_bytes"
    ).decode("utf-8")


def test_speech_to_speech_forwards_the_persona_to_the_engine(dummy_audio):
    """`test_speech_to_speech_lab_view` ci-dessus écarte le service entier
    derrière un MagicMock, qui avale n'importe quel nom de paramètre : la vue
    passait `persona=` à une méthode dont l'argument s'appelle `persona_prompt`,
    TypeError garanti en production, suite verte. Ici on ne mocke que le moteur,
    donc le vrai `NativeSpeechLLMService` est appelé et la persona doit
    effectivement atteindre le moteur.
    """
    factory = RequestFactory()
    request = factory.post(
        "/api/v1/labs/audio/s2s/", {"audio": dummy_audio, "persona": "Saber"}
    )

    engine = MagicMock()
    engine.speech_to_speech.return_value = b"voice_output_bytes"
    container = get_container()
    with container.inference.inference_engine.override(engine):
        container.core.native_speech_llm_service.reset()
        try:
            with (
                patch("animetix.api.labs.audio.deduct_berrix"),
                patch("animetix.api.labs.audio.ensure_berrix"),
            ):
                view = SpeechToSpeechLabView.as_view(permission_classes=[])
                response = view(request)
        finally:
            container.core.native_speech_llm_service.reset()

    assert response.status_code == 200, response.data
    assert engine.speech_to_speech.call_args.kwargs["system_prompt"] == "Saber"


# --- Les Berrix du soundscape : contrôle avant, débit après ------------------
#
# `SoundscapeGenerationService.generate_soundscape_for_video` appelle
# `generate_image_description` puis `generate_soundscape`, toutes deux dans
# `EMPTY_IS_FAILURE` depuis ce cycle : une panne totale du moteur ne rend plus
# 200 avec `audio_url: ""`, elle lève. Ces trois tests traversent le vrai
# chemin HTTP avec un vrai `Profile` en base, sinon rien ne prouve qu'aucune
# ligne de portefeuille n'est écrite.


@pytest.fixture
def rich_client(db):
    client = APIClient()
    user = User.objects.create_user(username="listener", password="pw")
    Profile.objects.filter(user=user).update(wallet_balance=500)
    client.force_authenticate(user=user)
    return client, user


@pytest.fixture
def mock_soundscape():
    mock = MagicMock()
    container = get_container()
    container.core.soundscape_service.override(mock)
    yield mock
    container.core.soundscape_service.reset_last_overriding()


@pytest.mark.django_db
def test_a_failed_soundscape_costs_nothing(rich_client, mock_soundscape, dummy_video):
    """LE test de cette tâche. Le débit passait AVANT le travail : une panne du
    moteur d'inférence débitait 50 Bx puis rendait 500. Avec `ensure_berrix`
    avant / `deduct_berrix` après, aucune écriture n'a lieu — donc aucun
    remboursement compensatoire à inventer, et aucune ligne fantôme dans
    l'historique de l'utilisateur."""
    client, user = rich_client
    mock_soundscape.generate_soundscape_for_video.side_effect = InferenceError(
        "Aucun moteur d'inférence n'a servi generate_image_description"
    )

    res = client.post(
        reverse("api_audio_soundscape"), {"video": dummy_video}, format="multipart"
    )

    # 503 typé, plus un 500 muet (prod, 2026-09-18 : la page disait « erreur
    # interne » pour un moteur qui se réveillait ou manquait).
    assert res.status_code == 503
    assert res.data["error"] == "soundscape_unavailable"
    assert "débité" in res.data["message"]
    assert Profile.objects.get(user=user).wallet_balance == 500
    assert WalletTransaction.objects.filter(user=user).count() == 0


@pytest.mark.django_db
def test_a_successful_soundscape_is_charged_once(
    rich_client, mock_soundscape, dummy_video
):
    client, user = rich_client
    mock_soundscape.generate_soundscape_for_video.return_value = (
        "http://storage.com/ambient.wav"
    )

    res = client.post(
        reverse("api_audio_soundscape"), {"video": dummy_video}, format="multipart"
    )

    assert res.status_code == 200
    assert res.json()["audio_url"] == "http://storage.com/ambient.wav"
    # Le prix vient de la grille mesurée (60 Bx depuis le 2026-09-24), pas d'un
    # chiffre recopié qui rougit à chaque révision de la grille.
    assert (
        Profile.objects.get(user=user).wallet_balance
        == 500 - FEATURE_BX_COSTS["soundscape"]
    )
    assert WalletTransaction.objects.filter(user=user).count() == 1


# --- Les Berrix du speech-to-speech : même invariant que le soundscape --------
#
# Ces trois tests ne discriminaient rien tant que la vue levait un `TypeError`
# avant d'atteindre l'inférence : elle débitait *systématiquement* pour rendre
# 500. Le câblage corrigé, l'ordre contrôle/débit devient enfin observable.


@pytest.fixture
def mock_s2s_engine():
    """Ne mocke que le moteur : le vrai `NativeSpeechLLMService` est exercé."""
    engine = MagicMock()
    container = get_container()
    with container.inference.inference_engine.override(engine):
        container.core.native_speech_llm_service.reset()
        yield engine
    container.core.native_speech_llm_service.reset()


@pytest.mark.django_db
def test_a_failed_s2s_costs_nothing(rich_client, mock_s2s_engine, dummy_audio):
    client, user = rich_client
    mock_s2s_engine.speech_to_speech.side_effect = InferenceError(
        "Aucun moteur d'inférence n'a servi speech_to_speech"
    )

    res = client.post(
        reverse("api_audio_s2s"), {"audio": dummy_audio}, format="multipart"
    )

    # 503 typé, plus un 500 muet (prod, 2026-09-18 : la page disait « erreur
    # interne » pour un moteur qui se réveillait ou manquait).
    assert res.status_code == 503
    assert res.data["error"] == "s2s_unavailable"
    assert Profile.objects.get(user=user).wallet_balance == 500
    assert WalletTransaction.objects.filter(user=user).count() == 0


@pytest.mark.django_db
def test_a_successful_s2s_is_charged_once(rich_client, mock_s2s_engine, dummy_audio):
    client, user = rich_client
    mock_s2s_engine.speech_to_speech.return_value = b"voice_output_bytes"

    res = client.post(
        reverse("api_audio_s2s"), {"audio": dummy_audio}, format="multipart"
    )

    assert res.status_code == 200
    assert (
        Profile.objects.get(user=user).wallet_balance
        == 500 - FEATURE_BX_COSTS["speech_to_speech"]
    )
    assert WalletTransaction.objects.filter(user=user).count() == 1


@pytest.mark.django_db
def test_a_zero_balance_never_reaches_the_s2s_engine(
    rich_client, mock_s2s_engine, dummy_audio
):
    client, user = rich_client
    Profile.objects.filter(user=user).update(wallet_balance=0)

    res = client.post(
        reverse("api_audio_s2s"), {"audio": dummy_audio}, format="multipart"
    )

    assert res.status_code == 402
    mock_s2s_engine.speech_to_speech.assert_not_called()


@pytest.mark.django_db
def test_a_zero_balance_never_reaches_the_soundscape_service(
    rich_client, mock_soundscape, dummy_video
):
    """Ne discrimine PAS l'ordre contrôle/débit : `deduct_berrix` refusait déjà
    un solde nul avant d'écrire. Documente l'invariant « aucun appel moteur
    sans solde », qui doit survivre à toute réorganisation future."""
    client, user = rich_client
    Profile.objects.filter(user=user).update(wallet_balance=0)

    res = client.post(
        reverse("api_audio_soundscape"), {"video": dummy_video}, format="multipart"
    )

    assert res.status_code == 402
    mock_soundscape.generate_soundscape_for_video.assert_not_called()
