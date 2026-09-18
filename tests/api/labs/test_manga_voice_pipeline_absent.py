"""Manga Voice en prod le 2026-09-18 : 500 « Failed to start workflow » parce
que l'API Workflow Executions n'a jamais été activée et le workflow jamais
déployé. Ce n'est pas une panne passagère : la vue le dit en 503 typé, et
l'API de disponibilité ne déclare plus le lab « disponible » sur la seule foi
des capacités du brain."""

from unittest.mock import MagicMock, patch

import pytest
from animetix.containers import get_container
from animetix.models import Profile
from django.core.cache import cache
from django.urls import reverse
from google.api_core import exceptions as gexc
from rest_framework.test import APIClient


@pytest.fixture
def joueur(django_user_model):
    user = django_user_model.objects.create_user("doubleuse2", password="x")
    Profile.objects.update_or_create(user=user, defaults={"wallet_balance": 600})
    return user


def _poster(joueur):
    c = APIClient()
    c.force_authenticate(user=joueur)
    return c.post(
        reverse("manga-voice"),
        {"image": "b64", "reference_audio": "b64", "target_lang": "French"},
        format="json",
    )


@pytest.mark.django_db
def test_a_disabled_workflows_api_is_a_typed_503_not_a_500(joueur, settings):
    settings.IS_PRODUCTION = True
    with patch("animetix.api.labs.manga.GCPWorkflowsClient") as classe:
        classe.return_value.trigger_pipeline.side_effect = gexc.PermissionDenied(
            "Workflow Executions API has not been used in project animetix"
        )
        r = _poster(joueur)

    assert r.status_code == 503
    assert r.data["error"] == "manga_voice_unavailable"
    assert "débité" in r.data["message"]
    assert Profile.objects.get(user=joueur).wallet_balance == 600


@pytest.mark.django_db
def test_a_missing_workflow_is_the_same_typed_503(joueur, settings):
    settings.IS_PRODUCTION = True
    with patch("animetix.api.labs.manga.GCPWorkflowsClient") as classe:
        classe.return_value.trigger_pipeline.side_effect = gexc.NotFound("no workflow")
        r = _poster(joueur)
    assert r.status_code == 503
    assert r.data["error"] == "manga_voice_unavailable"


@pytest.mark.django_db
def test_any_other_trigger_failure_stays_a_500(joueur, settings):
    settings.IS_PRODUCTION = True
    with patch("animetix.api.labs.manga.GCPWorkflowsClient") as classe:
        classe.return_value.trigger_pipeline.side_effect = RuntimeError("GCP refuse")
        r = _poster(joueur)
    assert r.status_code == 500


# --- disponibilité -----------------------------------------------------------


@pytest.fixture
def engine():
    cache.delete("labs:availability:v1")
    m = MagicMock()
    m.capable_of.return_value = True
    container = get_container()
    container.inference.inference_engine.override(m)
    yield m
    container.inference.inference_engine.reset_last_overriding()
    cache.delete("labs:availability:v1")


@pytest.mark.django_db
def test_availability_says_the_pipeline_is_missing_in_prod(
    engine, settings, monkeypatch
):
    settings.IS_PRODUCTION = True
    monkeypatch.delenv("MANGA_VOICE_PIPELINE_DEPLOYED", raising=False)
    r = APIClient().get(reverse("api_labs_availability"))
    assert r.data["manga-voice"]["available"] is False
    assert "Workflow" in r.data["manga-voice"]["reason"]
    assert r.data["manga"]["available"] is True  # le brain suffit aux autres


@pytest.mark.django_db
def test_availability_follows_the_engine_once_the_pipeline_is_deployed(
    engine, settings, monkeypatch
):
    settings.IS_PRODUCTION = True
    monkeypatch.setenv("MANGA_VOICE_PIPELINE_DEPLOYED", "1")
    r = APIClient().get(reverse("api_labs_availability"))
    assert r.data["manga-voice"] == {"available": True, "reason": None}
