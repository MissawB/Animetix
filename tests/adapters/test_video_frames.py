"""`video_frames.py` lit reellement des images depuis des octets video (recette
imageio 2.37 + imageio-ffmpeg validee sur ce poste), au lieu de laisser des
appelants tenter d'ouvrir du MP4 brut avec PIL ou `imageio.get_reader` sur un
`BytesIO` (les deux plantent, mesure sur la sonde locale)."""

import io

from adapters.inference.video_frames import first_frame_png, read_frames
from PIL import Image

from scripts.probe.labs_fixtures import tiny_mp4


def _mp4_or_skip() -> bytes:
    data = tiny_mp4()
    if data is None:
        import pytest

        pytest.skip("imageio-ffmpeg indisponible sur ce poste")
    return data


def test_first_frame_png_is_a_decodable_64x64_png():
    video_bytes = _mp4_or_skip()

    png_bytes = first_frame_png(video_bytes)

    img = Image.open(io.BytesIO(png_bytes))
    assert img.format == "PNG"
    assert img.size == (64, 64)


def test_read_frames_returns_eight_frames():
    video_bytes = _mp4_or_skip()

    frames = read_frames(video_bytes)

    assert len(frames) == 8
    assert frames[0].shape == (64, 64, 3)
