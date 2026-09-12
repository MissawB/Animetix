"""`video_frames.py` lit reellement des images depuis des octets video (recette
imageio 2.37 + imageio-ffmpeg validee sur ce poste), au lieu de laisser des
appelants tenter d'ouvrir du MP4 brut avec PIL ou `imageio.get_reader` sur un
`BytesIO` (les deux plantent, mesure sur la sonde locale)."""

import io

from core.utils.video_frames import first_frame_png, read_frames, read_video
from PIL import Image

from scripts.probe.labs_fixtures import tiny_mp4


def _mp4() -> bytes:
    """`imageio-ffmpeg` est desormais une dependance declaree (requirements*.in) :
    son absence doit faire echouer le test, pas le sauter en silence."""
    data = tiny_mp4()
    assert data is not None, "imageio-ffmpeg manque (voir requirements*.in)"
    return data


def test_first_frame_png_is_a_decodable_64x64_png():
    video_bytes = _mp4()

    png_bytes = first_frame_png(video_bytes)

    img = Image.open(io.BytesIO(png_bytes))
    assert img.format == "PNG"
    assert img.size == (64, 64)


def test_read_frames_returns_eight_frames():
    video_bytes = _mp4()

    frames = read_frames(video_bytes)

    assert len(frames) == 8
    assert frames[0].shape == (64, 64, 3)


def test_read_video_returns_the_real_fps():
    video_bytes = _mp4()

    frames, fps = read_video(video_bytes)

    assert len(frames) == 8
    # tiny_mp4() encode a 8 fps (scripts/probe/labs_fixtures.py) : le fps
    # doit venir du conteneur, pas d'une valeur par defaut fixe.
    assert fps == 8.0


def test_read_video_respects_max_frames():
    """`transform_video_to_anime` n'a besoin que de 8 images : `read_video`
    doit s'arreter la au lieu de decoder toute la video (I3 de la revue
    finale)."""
    video_bytes = _mp4()

    frames, _fps = read_video(video_bytes, max_frames=3)

    assert len(frames) == 3


def test_first_frame_png_does_not_load_the_whole_video(monkeypatch):
    """Un upload 1080p d'une minute decode integralement par `read_frames`
    pese ~9 Go en RAM sur une instance web a 4 Gio : `first_frame_png` ne
    doit lire qu'une seule image (I3 de la revue finale)."""
    import core.utils.video_frames as video_frames

    video_bytes = _mp4()

    def _boom(*_args, **_kwargs):
        raise AssertionError("first_frame_png ne doit pas appeler read_frames")

    monkeypatch.setattr(video_frames, "read_frames", _boom)

    png_bytes = video_frames.first_frame_png(video_bytes)

    img = Image.open(io.BytesIO(png_bytes))
    assert img.format == "PNG"
    assert img.size == (64, 64)
