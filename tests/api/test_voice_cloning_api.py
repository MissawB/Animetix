import io
from unittest.mock import MagicMock

import pytest
from animetix.containers import get_container
from animetix.models import Profile, WalletTransaction
from core.domain.exceptions import InferenceError
from core.domain.services.berrix_economy import FEATURE_BX_COSTS
from django.contrib.auth.models import User
from django.urls import reverse
from rest_framework.test import APIClient


def _wav_bytes(size_bytes: int = 100) -> bytes:
    """Un en-tête WAV réel : `validate_file_mime_type` renifle les octets."""
    return (
        b"RIFF"
        + (size_bytes + 36).to_bytes(4, "little")
        + b"WAVEfmt \x10\x00\x00\x00\x01\x00\x01\x00\x22\x56\x00\x00\x44\xac\x00\x00\x02\x00\x10\x00data"
        + size_bytes.to_bytes(4, "little")
        + b"\x00" * size_bytes
    )


@pytest.fixture
def mock_engine():
    """Ne remplace QUE le moteur d'inférence, jamais le service lui-même.

    Les tests qui font `container.core.voice_cloning_service.override(MagicMock())`
    ne peuvent rien prouver sur le câblage : un MagicMock répond à `.clone`
    comme à n'importe quel autre nom. C'est exactement pour ça que le conteneur
    a pu pointer pendant des mois sur une classe sans méthode `clone` avec une
    suite verte. En n'écartant que le moteur, la VRAIE classe fournie par le
    conteneur est instanciée et appelée.
    """
    engine = MagicMock()
    container = get_container()
    with container.inference.inference_engine.override(engine):
        # Le service est un Singleton : purger le cache pour qu'il soit
        # reconstruit avec le moteur mocké, et le repurger après.
        container.core.voice_cloning_service.reset()
        yield engine
    container.core.voice_cloning_service.reset()


def test_the_wired_service_supports_the_clone_call_its_callers_make(mock_engine):
    """LE test de cette tâche.

    `VoiceCloningLabView` et le consumer `speech_to_speech_live` appellent tous
    deux `.clone(...)` sur ce provider. Ce test instancie ce que le conteneur
    sert réellement et fait cet appel-là — avec les 5 paramètres positionnels
    que le consumer passe.
    """
    mock_engine.clone_voice.return_value = b"cloned_wav"
    service = get_container().core.voice_cloning_service()

    assert service.clone(b"reference", "Bonjour", 0, "rvc_v2", 0.75) == b"cloned_wav"
    mock_engine.clone_voice.assert_called_once()


@pytest.mark.django_db
def test_voice_cloning_endpoint_reaches_the_inference_engine(mock_engine):
    """Le chemin HTTP complet sans mocker le service : c'est la seule façon de
    prouver que la vue et le conteneur s'accordent sur le nom de la méthode."""
    mock_engine.clone_voice.return_value = b"cloned_wav"
    client = APIClient()
    client.force_authenticate(
        user=User.objects.create_user(username="cloner", password="pw")
    )

    audio_file = io.BytesIO(_wav_bytes())
    audio_file.name = "ref.wav"
    response = client.post(
        reverse("api_voice_cloning"),
        {"target_text": "Bonjour", "reference_audio": audio_file, "pitch": 0},
        format="multipart",
    )

    assert response.status_code == 200, response.data
    mock_engine.clone_voice.assert_called_once()


# --- Les Berrix du clonage vocal : contrôle avant, débit après ---------------
#
# Même invariant que `SoundscapeGenerationView`. Non observable jusqu'ici : la
# vue levait un `AttributeError` avant d'atteindre l'inférence, donc elle
# débitait 100 Bx *systématiquement* pour rendre 500.


@pytest.fixture
def rich_client(db):
    client = APIClient()
    user = User.objects.create_user(username="cloner_rich", password="pw")
    Profile.objects.filter(user=user).update(wallet_balance=500)
    client.force_authenticate(user=user)
    return client, user


def _post_clone(client):
    audio_file = io.BytesIO(_wav_bytes())
    audio_file.name = "ref.wav"
    return client.post(
        reverse("api_voice_cloning"),
        {"target_text": "Bonjour", "reference_audio": audio_file, "pitch": 0},
        format="multipart",
    )


@pytest.mark.django_db
def test_a_failed_voice_clone_costs_nothing(rich_client, mock_engine):
    client, user = rich_client
    mock_engine.clone_voice.side_effect = InferenceError(
        "Aucun moteur d'inférence n'a servi clone_voice"
    )

    res = _post_clone(client)

    # 503 typé, plus un 500 muet (prod, 2026-09-18 : la page disait « erreur
    # interne » pour un moteur qui se réveillait ou manquait).
    assert res.status_code == 503
    assert res.data["error"] == "voice_clone_unavailable"
    assert Profile.objects.get(user=user).wallet_balance == 500
    assert WalletTransaction.objects.filter(user=user).count() == 0


@pytest.mark.django_db
def test_a_successful_voice_clone_is_charged_once(rich_client, mock_engine):
    client, user = rich_client
    mock_engine.clone_voice.return_value = b"cloned_wav"

    res = _post_clone(client)

    assert res.status_code == 200
    # Le prix suit la grille (10 Bx depuis 1dafd586), pas une constante du test.
    cout = FEATURE_BX_COSTS["voice_clone"]
    assert Profile.objects.get(user=user).wallet_balance == 500 - cout
    assert WalletTransaction.objects.filter(user=user).count() == 1


@pytest.mark.django_db
def test_a_zero_balance_never_reaches_the_cloning_engine(rich_client, mock_engine):
    client, user = rich_client
    Profile.objects.filter(user=user).update(wallet_balance=0)

    res = _post_clone(client)

    assert res.status_code == 402
    mock_engine.clone_voice.assert_not_called()


@pytest.mark.django_db
def test_voice_cloning_api_endpoint():
    user = User.objects.create_user(username="testuser", password="password")
    client = APIClient()
    client.force_authenticate(user=user)

    url = reverse("api_voice_cloning")

    # Override the real provider so the injected view receives the mock.
    mock_service = MagicMock()
    mock_service.clone.return_value = b"fake_audio_content"

    container = get_container()
    container.core.voice_cloning_service.override(mock_service)
    try:
        # Create a dummy audio file
        size_bytes = 100
        header = (
            b"RIFF"
            + (size_bytes + 36).to_bytes(4, "little")
            + b"WAVEfmt \x10\x00\x00\x00\x01\x00\x01\x00\x22\x56\x00\x00\x44\xac\x00\x00\x02\x00\x10\x00data"
            + size_bytes.to_bytes(4, "little")
        )
        audio_file = io.BytesIO(header + b"\x00" * size_bytes)
        audio_file.name = "test.wav"

        # Sending as multipart to include the file
        response = client.post(
            url,
            {"target_text": "Hello world", "reference_audio": audio_file, "pitch": 0},
            format="multipart",
        )
    finally:
        container.core.voice_cloning_service.reset_last_overriding()

    if response.status_code != 200:
        print(f"Response error: {response.data}")

    assert response.status_code == 200
    assert response.data["status"] == "success"
    assert "audio_data" in response.data
    assert response.data["audio_data"].startswith("data:audio/wav;base64,")


@pytest.mark.django_db
def test_voice_cloning_api_invalid_pitch():
    user = User.objects.create_user(username="testuser2", password="password")
    client = APIClient()
    client.force_authenticate(user=user)
    url = reverse("api_voice_cloning")

    audio_file = io.BytesIO(b"fake_audio")
    audio_file.name = "test.wav"

    response = client.post(
        url,
        {"target_text": "Hello", "reference_audio": audio_file, "pitch": "invalid"},
        format="multipart",
    )

    assert response.status_code == 400
    assert "error" in response.data


@pytest.mark.django_db
def test_voice_cloning_api_file_too_large():
    user = User.objects.create_user(username="testuser3", password="password")
    client = APIClient()
    client.force_authenticate(user=user)
    url = reverse("api_voice_cloning")

    # Create a 6MB "audio" file
    large_file = io.BytesIO(b"0" * (6 * 1024 * 1024))
    large_file.name = "large.wav"

    response = client.post(
        url,
        {"target_text": "Hello", "reference_audio": large_file, "pitch": 0},
        format="multipart",
    )

    assert response.status_code == 400
    assert "too large" in response.data.get("error", "").lower()


@pytest.mark.django_db
def test_voice_cloning_api_invalid_file_type():
    user = User.objects.create_user(username="testuser4", password="password")
    client = APIClient()
    client.force_authenticate(user=user)
    url = reverse("api_voice_cloning")

    txt_file = io.BytesIO(b"this is a text file")
    txt_file.name = "test.txt"

    response = client.post(
        url,
        {"target_text": "Hello", "reference_audio": txt_file, "pitch": 0},
        format="multipart",
    )

    assert response.status_code == 400
    assert "invalid file type" in response.data.get("error", "").lower()
