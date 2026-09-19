"""Manga-voice, synchrone : un texte (ou une planche lue et traduite) dit par
une voix clonée. Prod, 2026-09-19 : la page envoyait `text` + `reference_audio`
et attendait `audio_data` ; la vue attendait une image et lançait un Cloud
Workflow jamais déployé. Ici : contrôle du solde avant, débit après l'audio,
503 typés sans débit, 422 quand la planche n'a rien à lire."""

from unittest.mock import MagicMock

import pytest
from animetix.containers import get_container
from animetix.models import Profile
from core.domain.entities.exceptions import EngineWarmingUpError, InferenceError
from core.domain.services.berrix_economy import FEATURE_BX_COSTS
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse
from rest_framework.test import APIClient

COUT = FEATURE_BX_COSTS["manga_voice"]
SOLDE = COUT * 2


@pytest.fixture
def client(django_user_model):
    user = django_user_model.objects.create_user("doubleur", password="x")
    Profile.objects.update_or_create(user=user, defaults={"wallet_balance": SOLDE})
    c = APIClient()
    c.force_authenticate(user=user)
    return c, user


@pytest.fixture
def services():
    container = get_container()
    voice, flow = MagicMock(), MagicMock()
    container.core.voice_cloning_service.override(voice)
    container.core.manga_flow_service.override(flow)
    yield voice, flow
    container.core.voice_cloning_service.reset_last_overriding()
    container.core.manga_flow_service.reset_last_overriding()


def _wav():
    return SimpleUploadedFile("v.wav", b"RIFF....", content_type="audio/wav")


def _solde(user):
    return Profile.objects.get(user=user).wallet_balance


@pytest.mark.django_db
def test_a_text_is_dubbed_and_charged_once(client, services):
    c, user = client
    voice, _ = services
    voice.clone.return_value = b"wav-bytes"
    r = c.post(
        reverse("manga-voice"),
        {"text": "Tue Shizu !", "character": "Guts", "reference_audio": _wav()},
        format="multipart",
    )
    assert r.status_code == 200, r.data
    assert r.data["audio_data"].startswith("data:audio/wav;base64,")
    assert r.data["translated_text"] == "Tue Shizu !"
    voice.clone.assert_called_once()
    assert voice.clone.call_args.kwargs["target_text"] == "Tue Shizu !"
    assert _solde(user) == SOLDE - COUT


@pytest.mark.django_db
def test_a_page_is_read_translated_then_dubbed(client, services):
    c, user = client
    voice, flow = services
    flow.read_page.return_value = "Toi…\nTue Shizu"
    voice.clone.return_value = b"wav"
    page = SimpleUploadedFile("p.png", b"png", content_type="image/png")
    r = c.post(
        reverse("manga-voice"),
        {"image": page, "reference_audio": _wav(), "target_lang": "French"},
        format="multipart",
    )
    assert r.status_code == 200, r.data
    flow.read_page.assert_called_once_with(b"png", "French")
    assert voice.clone.call_args.kwargs["target_text"] == "Toi…\nTue Shizu"
    assert _solde(user) == SOLDE - COUT


@pytest.mark.django_db
def test_a_page_without_readable_bubble_is_a_422_without_charge(client, services):
    c, user = client
    _, flow = services
    flow.read_page.return_value = None
    page = SimpleUploadedFile("p.png", b"png", content_type="image/png")
    r = c.post(
        reverse("manga-voice"),
        {"image": page, "reference_audio": _wav()},
        format="multipart",
    )
    assert r.status_code == 422
    assert r.data["error"] == "no_bubbles_detected"
    assert _solde(user) == SOLDE


@pytest.mark.django_db
def test_an_engine_failure_is_a_typed_503_without_charge(client, services):
    c, user = client
    voice, _ = services
    voice.clone.side_effect = InferenceError("aucun moteur")
    r = c.post(
        reverse("manga-voice"),
        {"text": "x", "reference_audio": _wav()},
        format="multipart",
    )
    assert r.status_code == 503
    assert r.data["error"] == "manga_voice_unavailable"
    assert _solde(user) == SOLDE


@pytest.mark.django_db
def test_a_loading_engine_says_warming_up(client, services):
    c, user = client
    voice, _ = services
    voice.clone.side_effect = EngineWarmingUpError("xtts")
    r = c.post(
        reverse("manga-voice"),
        {"text": "x", "reference_audio": _wav()},
        format="multipart",
    )
    assert r.status_code == 503 and r.data["error"] == "warming_up"
    assert _solde(user) == SOLDE


@pytest.mark.django_db
def test_missing_inputs_are_400(client, services):
    c, _ = client
    assert (
        c.post(reverse("manga-voice"), {"text": "x"}, format="multipart").status_code
        == 400
    )
    assert (
        c.post(
            reverse("manga-voice"), {"reference_audio": _wav()}, format="multipart"
        ).status_code
        == 400
    )
