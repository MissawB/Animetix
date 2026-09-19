from unittest.mock import MagicMock

import pytest
from core.domain.services.creative import (
    MangaFlowService,
    SoundscapeGenerationService,
    StudioTransformService,
    VideoQuestService,
)


@pytest.fixture
def video_service(mock_engine, mock_prompt_manager):
    return VideoQuestService(
        inference_engine=mock_engine, prompt_manager=mock_prompt_manager
    )


@pytest.fixture
def studio_service(mock_engine, mock_prompt_manager):
    return StudioTransformService(
        inference_engine=mock_engine, prompt_manager=mock_prompt_manager
    )


@pytest.fixture
def soundscape_service(mock_engine, video_service, mock_prompt_manager):
    return SoundscapeGenerationService(
        inference_engine=mock_engine,
        video_service=video_service,
        prompt_manager=mock_prompt_manager,
    )


@pytest.fixture
def manga_service(mock_engine, mock_prompt_manager):
    return MangaFlowService(
        inference_engine=mock_engine,
        llm_service=MagicMock(),
        prompt_manager=mock_prompt_manager,
    )


def test_index_video_clips(video_service, mock_engine):
    mock_engine.get_video_temporal_embeddings.return_value = [{"start": 0, "end": 10}]
    assert video_service.index_video_clips(b"data") == [{"start": 0, "end": 10}]


def test_find_action_boundaries(video_service, mock_engine):
    mock_engine.localize_video_actions.return_value = [
        {"action": "jump", "start": 5, "end": 6}
    ]
    res = video_service.find_action_boundaries(b"data", ["jump"])
    assert res[0]["action"] == "jump"


def test_identify_episode_from_clip(video_service, mock_engine):
    mock_engine.localize_video_actions.return_value = [
        {"answer": "Episode 5: The First Duel", "confidence": 0.95}
    ]
    result = video_service.identify_episode_from_clip(b"video_data", "Naruto")
    assert result == "Episode 5: The First Duel"
    mock_engine.localize_video_actions.assert_called_once()


def test_extract_combat_lore(video_service, mock_engine, mock_prompt_manager):
    # Mock VLM response with JSON-like answer
    mock_engine.localize_video_actions.return_value = [
        {
            "answer": 'Here is the extraction: {"combats": [{"character": "Goku", "technique": "Kamehameha"}]}'
        }
    ]

    result = video_service.extract_combat_lore(b"video_data")

    assert len(result) == 1
    assert result[0]["character"] == "Goku"
    assert result[0]["technique"] == "Kamehameha"
    mock_prompt_manager.get_prompt.assert_called_with("video_combat_extraction")
    mock_engine.localize_video_actions.assert_called_once()


def test_studio_transform(studio_service, mock_engine):
    mock_engine.transform_image_to_anime.return_value = "img_url"
    assert studio_service.transform_user_to_anime(b"data", "Ghibli") == "img_url"


def test_studio_transform_video(studio_service, mock_engine):
    mock_engine.transform_video_to_anime.return_value = "vid_url"
    assert (
        studio_service.transform_video_to_anime_sota(b"data", "Ufotable") == "vid_url"
    )


def test_soundscape_generation(soundscape_service, mock_engine, monkeypatch):
    # le service décode désormais la première image ; ce test ne teste que le retour
    monkeypatch.setattr(
        "core.domain.services.creative.soundscape.first_frame_png",
        lambda _b: b"png",
    )

    mock_engine.generate_soundscape.return_value = "audio_url"
    assert soundscape_service.generate_soundscape_for_video(b"data") == "audio_url"


def test_translate_manga_page(manga_service, mock_engine):
    from io import BytesIO  # noqa: E402

    from PIL import Image  # noqa: E402

    # Create valid image bytes
    img = Image.new("RGB", (100, 100))
    buf = BytesIO()
    img.save(buf, format="PNG")
    valid_image_data = buf.getvalue()

    mock_engine.detect_objects.return_value = [
        {"label": "speech bubble", "score": 0.3, "box": [10, 10, 60, 60]}
    ]
    # manga-ocr rend les caractères espacés (tokenizer par caractère) :
    # recollés avant la traduction, comme la bibliothèque d'origine le fait.
    mock_engine.process_manga_page.return_value = {"text": "お 前 …", "layout": []}
    manga_service.llm_service.generate.return_value = "Toi…"

    out = manga_service.translate_manga_page(valid_image_data)
    prompt_call = manga_service.prompt_manager.get_prompt.call_args
    assert prompt_call.kwargs["original_text"] == "お前…"
    assert isinstance(out, bytes) and out.startswith(bytes([0x89]) + b"PNG")
    mock_engine.inpaint_text_bubbles.assert_not_called()  # réécrit, pas repeint


def test_translate_reports_a_failed_ocr_as_an_engine_failure(
    manga_service, mock_engine
):
    """Prod, 2026-09-19 : l'OCR du brain rendait `{"text": "", "status": "error"}`
    (modèle absent du bucket) et la traduction disait « aucune bulle »."""
    from io import BytesIO

    import pytest
    from core.domain.entities.exceptions import InferenceError
    from PIL import Image

    buf = BytesIO()
    Image.new("RGB", (100, 100), "white").save(buf, format="PNG")
    mock_engine.detect_objects.return_value = [
        {"label": "speech bubble", "score": 0.3, "box": [10, 10, 60, 60]}
    ]
    mock_engine.process_manga_page.return_value = {
        "text": "",
        "layout": [],
        "status": "error",
        "message": "Unrecognized model in /mnt/models/manga-ocr",
    }
    with pytest.raises(InferenceError):
        manga_service.translate_manga_page(buf.getvalue())
