import io
import wave

from PIL import Image

from scripts.probe.labs_fixtures import ensure_fixtures, manga_page_png, voice_like_wav


def test_manga_page_is_a_deterministic_png():
    a, b = manga_page_png(), manga_page_png()
    assert a == b
    img = Image.open(io.BytesIO(a))
    assert img.size == (512, 768) and img.mode == "RGB"


def test_voice_wav_is_three_seconds_of_16khz_mono():
    with wave.open(io.BytesIO(voice_like_wav()), "rb") as w:
        assert w.getframerate() == 16000 and w.getnchannels() == 1
        assert abs(w.getnframes() / 16000 - 3.0) < 0.01


def test_ensure_fixtures_writes_files(tmp_path):
    paths = ensure_fixtures(tmp_path)
    assert paths["manga_page.png"].exists() and paths["voice.wav"].exists()
    assert "clip.mp4" in paths  # Path ou None selon imageio_ffmpeg
