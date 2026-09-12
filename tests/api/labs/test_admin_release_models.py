"""Décharger les modèles à la demande : réservé aux admins, rend ce qui a été libéré."""

from unittest.mock import MagicMock

import pytest
from animetix.containers import get_container
from django.contrib.auth.models import User
from django.urls import reverse
from rest_framework.test import APIClient


@pytest.fixture
def engine():
    mock = MagicMock()
    mock.release_models.return_value = {"UnifiedInferenceAdapter": ["_tts_model"]}
    container = get_container()
    container.inference.inference_engine.override(mock)
    yield mock
    container.inference.inference_engine.reset_last_overriding()


@pytest.mark.django_db
def test_a_regular_user_is_refused(engine):
    client = APIClient()
    client.force_authenticate(User.objects.create_user("u", password="pw"))
    assert client.post(reverse("api_labs_admin_release_models")).status_code == 403
    engine.release_models.assert_not_called()


@pytest.mark.django_db
def test_an_admin_releases_and_sees_what_was_freed(engine):
    client = APIClient()
    client.force_authenticate(User.objects.create_superuser("root", "r@x", "pw"))
    response = client.post(reverse("api_labs_admin_release_models"))
    assert response.status_code == 200
    assert response.data["released"] == {"UnifiedInferenceAdapter": ["_tts_model"]}
    assert "vram_free_mb" in response.data
