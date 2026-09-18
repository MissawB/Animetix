"""Ce que la séance en prod du 2026-09-18 a mesuré sur « Nettoyer les bulles ».

Avant : la vue appelait l'inpainting avec une liste VIDE (masque noir), FLUX
repeignait « rien », rendait l'image ré-encodée en pire, et 20 Bx partaient.
Maintenant : OCR d'abord, inpainting des boîtes reconnues (texte vide), et
« aucune bulle reconnue » = 422 sans débit. Et quand le brain charge encore
son modèle, la vue le dit (« réessayez ») au lieu d'« indisponible ».
"""

import base64
from unittest.mock import MagicMock, patch

import pytest
from animetix.api.labs import MangaCleanLabView
from animetix.containers import get_container
from core.domain.entities.exceptions import EngineWarmingUpError, InfrastructureError
from core.domain.services.creative.manga_flow import MangaFlowService
from django.contrib.auth.models import User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import RequestFactory
from rest_framework.test import force_authenticate


@pytest.fixture
def image():
    return SimpleUploadedFile("page.png", b"file_content", content_type="image/png")


def _post(image, username, service):
    factory = RequestFactory()
    user = User.objects.create_user(username=username)
    request = factory.post("/api/v1/labs/manga-lab/clean/", {"image": image})
    force_authenticate(request, user=user)
    container = get_container()
    container.core.manga_flow_service.override(service)
    try:
        with patch("animetix.api.labs.manga.deduct_berrix") as debit:
            response = MangaCleanLabView.as_view()(request)
    finally:
        container.core.manga_flow_service.reset_last_overriding()
    return response, debit


# --- le service : OCR puis inpainting des boîtes, texte vide ----------------


def test_clean_runs_ocr_then_inpaints_only_the_detected_boxes():
    engine = MagicMock()
    engine.process_manga_page.return_value = {
        "layout": [
            {"text": "やあ", "bbox": [10, 10, 80, 40]},
            {"text": "", "bbox": None},  # sans boîte : ignorée
            {"text": "…", "bbox": [100, 120, 200, 160]},
        ],
        "text": "やあ …",
    }
    engine.inpaint_text_bubbles.return_value = b"cleaned"
    svc = MangaFlowService(
        inference_engine=engine, llm_service=MagicMock(), prompt_manager=MagicMock()
    )

    assert svc.clean_manga_page(b"page") == b"cleaned"
    engine.process_manga_page.assert_called_once_with(b"page")
    engine.inpaint_text_bubbles.assert_called_once_with(
        b"page",
        [
            {"text": "", "bbox": [10, 10, 80, 40]},
            {"text": "", "bbox": [100, 120, 200, 160]},
        ],
    )


def test_clean_returns_none_and_never_calls_the_gpu_when_no_bubble_is_found():
    engine = MagicMock()
    engine.process_manga_page.return_value = {"layout": [], "text": ""}
    svc = MangaFlowService(
        inference_engine=engine, llm_service=MagicMock(), prompt_manager=MagicMock()
    )

    assert svc.clean_manga_page(b"page") is None
    engine.inpaint_text_bubbles.assert_not_called()


# --- la vue ------------------------------------------------------------------


@pytest.mark.django_db
def test_view_returns_the_cleaned_image_and_charges_once(image):
    service = MagicMock()
    service.clean_manga_page.return_value = b"cleaned"
    response, debit = _post(image, "cleaner_ok", service)

    assert response.status_code == 200
    assert response.data["image"] == base64.b64encode(b"cleaned").decode()
    service.clean_manga_page.assert_called_once_with(b"file_content")
    debit.assert_called_once()


@pytest.mark.django_db
def test_view_says_no_bubbles_and_does_not_charge(image):
    service = MagicMock()
    service.clean_manga_page.return_value = None
    response, debit = _post(image, "cleaner_none", service)

    assert response.status_code == 422
    assert response.data["error"] == "no_bubbles_detected"
    debit.assert_not_called()


@pytest.mark.django_db
def test_view_says_warming_up_not_unavailable_while_the_brain_loads(image):
    service = MagicMock()
    service.clean_manga_page.side_effect = EngineWarmingUpError(
        "flux : attente du GPU dépassée"
    )
    response, debit = _post(image, "cleaner_warm", service)

    assert response.status_code == 503
    assert response.data["error"] == "warming_up"
    assert "quelques minutes" in response.data["message"]
    debit.assert_not_called()


@pytest.mark.django_db
def test_view_still_says_unavailable_when_no_engine_serves_at_all(image):
    service = MagicMock()
    service.clean_manga_page.side_effect = InfrastructureError("aucun moteur")
    response, debit = _post(image, "cleaner_down", service)

    assert response.status_code == 503
    assert response.data["error"] == "cleaning_unavailable"
    debit.assert_not_called()
