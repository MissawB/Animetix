# tests/adapters/test_unified_manga_translate.py
"""Le serveur brain appelait `brain_engine.translate_manga_page`, qui n'existait
pas : 500 par construction sur /vision/manga/translate. Le moteur compose
désormais OCR -> LLM -> inpaint avec ses propres capacités."""

from io import BytesIO
from types import SimpleNamespace
from unittest.mock import MagicMock

from adapters.inference.unified_inference_adapter import UnifiedInferenceAdapter
from PIL import Image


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


def test_a_page_with_text_but_no_layout_is_translated_as_one_full_page_bubble(
    monkeypatch,
):
    """Même composition que `MangaFlowService.translate_manga_page`
    (`backend/core/domain/services/creative/manga_flow.py:33-46`) : quand l'OCR
    ne détecte aucune bulle exploitable mais rend du texte, la page entière est
    traduite comme une seule bulle couvrant toute l'image."""
    e = _engine(monkeypatch)
    e.process_manga_page.return_value = {"layout": [], "text": "Full page text"}

    buf = BytesIO()
    Image.new("RGB", (20, 30)).save(buf, format="PNG")
    png_bytes = buf.getvalue()

    result = e.translate_manga_page(png_bytes)

    assert e.generate.call_count == 1
    e.inpaint_text_bubbles.assert_called_once_with(
        png_bytes, [{"text": "Bonjour", "bbox": [0, 0, 20, 30]}]
    )
    assert result["bubbles"] == [
        {"original": "Full page text", "translated": "Bonjour", "bbox": [0, 0, 20, 30]}
    ]


def test_default_target_lang_is_francais_in_the_generate_prompt(monkeypatch):
    e = _engine(monkeypatch)

    e.translate_manga_page(b"png")

    prompt = e.generate.call_args.args[0]
    assert "Français" in prompt
