from unittest.mock import MagicMock

import pytest
from core.domain.services.creative.fusion_service import FusionDomainService
from core.domain.services.creative.manga_flow import MangaFlowService
from core.domain.services.creative.soundscape import SoundscapeGenerationService


@pytest.fixture
def mock_llm_service():
    return MagicMock()


@pytest.fixture
def mock_video_service():
    return MagicMock()


def test_fusion_service_uses_prompt_manager(mock_engine, mock_prompt_manager):
    service = FusionDomainService(
        inference_engine=mock_engine, prompt_manager=mock_prompt_manager
    )

    item_a = {"title": "Naruto"}
    item_b = {"title": "One Piece"}

    service.generate_fusion_image(item_a, item_b, art_style="Ukiyo-e")

    mock_prompt_manager.get_prompt.assert_called_once_with(
        "fusion_image", title_a="Naruto", title_b="One Piece", art_style="Ukiyo-e"
    )


def test_manga_flow_uses_prompt_manager(
    mock_engine, mock_llm_service, mock_prompt_manager
):
    service = MangaFlowService(
        inference_engine=mock_engine,
        llm_service=mock_llm_service,
        prompt_manager=mock_prompt_manager,
    )

    # Depuis le 2026-09-19 : OwlV2 trouve la bulle, manga-ocr lit la bulle.
    from io import BytesIO

    from PIL import Image

    buf = BytesIO()
    Image.new("RGB", (100, 100), "white").save(buf, format="PNG")
    mock_engine.detect_objects.return_value = [
        {"label": "speech bubble", "score": 0.3, "box": [10, 10, 60, 60]}
    ]
    mock_engine.process_manga_page.return_value = {
        "text": "Original text",
        "layout": [],
    }
    mock_llm_service.generate.return_value = "Texte original"

    service.translate_manga_page(buf.getvalue(), target_lang="English")

    mock_prompt_manager.get_prompt.assert_called_once_with(
        "manga_translation", target_lang="English", original_text="Original text"
    )


def test_soundscape_uses_prompt_manager(
    mock_engine, mock_video_service, mock_prompt_manager, monkeypatch
):
    # le service décode désormais la première image ; ce test ne teste que le prompt
    monkeypatch.setattr(
        "core.domain.services.creative.soundscape.first_frame_png",
        lambda _b: b"png",
    )

    service = SoundscapeGenerationService(
        inference_engine=mock_engine,
        video_service=mock_video_service,
        prompt_manager=mock_prompt_manager,
    )

    mock_engine.localize_video_actions.return_value = ["action1"]
    mock_engine.generate_image_description.return_value = "Scene description"

    service.generate_soundscape_for_video(b"fake_video_data")

    mock_prompt_manager.get_prompt.assert_called_once_with(
        "soundscape_generation", scene="Scene description", actions="['action1']"
    )
