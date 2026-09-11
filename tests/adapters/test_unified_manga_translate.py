# tests/adapters/test_unified_manga_translate.py
"""Le serveur brain appelait `brain_engine.translate_manga_page`, qui n'existait
pas : 500 par construction sur /vision/manga/translate. Le moteur compose
désormais OCR -> LLM -> inpaint avec ses propres capacités."""

from types import SimpleNamespace
from unittest.mock import MagicMock

from adapters.inference.unified_inference_adapter import UnifiedInferenceAdapter


def _engine(monkeypatch):
    monkeypatch.setenv("LLM_API_URL", "http://localhost:11434/v1")
    e = UnifiedInferenceAdapter(api_base="http://localhost:11434/v1", model_name="x")
    e.process_manga_page = MagicMock(
        return_value={
            "layout": [
                {"text": "Hello", "bbox": [0, 0, 10, 10]},
                {"text": "", "bbox": [1, 1, 2, 2]},
            ],
            "text": "Hello",
        }
    )
    e.generate = MagicMock(return_value=SimpleNamespace(text="Bonjour"))
    e.inpaint_text_bubbles = MagicMock(return_value="QkFTRTY0")
    return e


def test_translates_each_bubble_and_inpaints_the_result(monkeypatch):
    e = _engine(monkeypatch)

    result = e.translate_manga_page(b"png", target_lang="French")

    assert result["image_url_or_b64"] == "QkFTRTY0"
    assert result["bubbles"] == [
        {"original": "Hello", "translated": "Bonjour", "bbox": [0, 0, 10, 10]}
    ]
    e.inpaint_text_bubbles.assert_called_once_with(
        b"png", [{"text": "Bonjour", "bbox": [0, 0, 10, 10]}]
    )
    assert e.generate.call_count == 1  # la bulle vide n'est pas traduite


def test_a_page_without_text_is_returned_untouched(monkeypatch):
    e = _engine(monkeypatch)
    e.process_manga_page.return_value = {"layout": [], "text": ""}

    result = e.translate_manga_page(b"png")

    assert result["bubbles"] == []
    e.generate.assert_not_called()
    e.inpaint_text_bubbles.assert_called_once_with(b"png", [])
