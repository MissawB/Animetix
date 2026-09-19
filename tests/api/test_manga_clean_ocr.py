"""Ce que les séances en prod des 18 et 19 septembre 2026 ont mesuré sur
« Nettoyer les bulles ».

Avant : la vue appelait l'inpainting avec une liste VIDE (masque noir), FLUX
repeignait « rien », rendait l'image ré-encodée en pire, et 20 Bx partaient.
Puis : OCR d'abord — mais l'OCR du brain ne rend AUCUNE mise en page, donc
« aucune bulle » sur toute planche. Maintenant : OwlV2 (« speech bubble »)
détecte les bulles, inpainting des boîtes, et « aucune bulle » = 422 sans débit. Et quand le brain charge encore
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

PNG_SIGNATURE = bytes([0x89]) + b"PNG" + bytes([0x0D, 0x0A, 0x1A, 0x0A])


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


# --- le service : détection des bulles (OwlV2), puis inpainting ---------------


def _page(w=483, h=744) -> bytes:
    from io import BytesIO

    from PIL import Image

    buf = BytesIO()
    Image.new("RGB", (w, h), "white").save(buf, format="PNG")
    return buf.getvalue()


def _service(engine):
    return MangaFlowService(
        inference_engine=engine, llm_service=MagicMock(), prompt_manager=MagicMock()
    )


def test_clean_detects_bubbles_then_whitens_them_without_the_gpu():
    """Les boîtes mesurées en prod le 2026-09-19 sur une planche 483×744 :
    deux bulles, « text balloon » redonne la première sous un autre score."""
    engine = MagicMock()
    engine.detect_objects.return_value = [
        {"label": "speech bubble", "score": 0.193, "box": [398, 218, 453, 296]},
        {"label": "speech bubble", "score": 0.162, "box": [240, 45, 294, 130]},
        {"label": "text balloon", "score": 0.069, "box": [398, 218, 453, 296]},
    ]
    page = _page()
    svc = _service(engine)

    assert svc.detect_speech_bubbles(page) == [
        [398, 218, 453, 296],
        [240, 45, 294, 130],
    ]
    cleaned = svc.clean_manga_page(page)
    assert isinstance(cleaned, bytes) and cleaned.startswith(PNG_SIGNATURE)
    # deux appels : `detect_speech_bubbles` ci-dessus, puis `clean_manga_page`
    assert engine.detect_objects.call_args_list == [
        ((page, ["speech bubble"]),),
        ((page, ["speech bubble"]),),
    ]
    engine.process_manga_page.assert_not_called()  # l'OCR ne rend aucune mise en page
    engine.inpaint_text_bubbles.assert_not_called()  # on blanchit, on ne repeint pas


def test_clean_drops_page_sized_dotty_and_low_score_boxes():
    engine = MagicMock()
    engine.detect_objects.return_value = [
        {"label": "speech bubble", "score": 0.050, "box": [2, -7, 554, 506]},  # la page
        {
            "label": "speech bubble",
            "score": 0.080,
            "box": [349, 639, 356, 649],
        },  # un point
        {
            "label": "speech bubble",
            "score": 0.040,
            "box": [67, 498, 205, 768],
        },  # sous le seuil
    ]
    svc = _service(engine)
    assert svc.detect_speech_bubbles(_page(557, 779)) == []
    assert svc.clean_manga_page(_page(557, 779)) is None
    engine.inpaint_text_bubbles.assert_not_called()


def test_clean_returns_none_and_never_calls_the_gpu_when_no_bubble_is_found():
    engine = MagicMock()
    engine.detect_objects.return_value = []
    assert _service(engine).clean_manga_page(_page()) is None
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
