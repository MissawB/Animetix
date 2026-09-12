"""L'ingestion vocale ne met pas tout sur le dos de YouTube.

`VoiceIngestionService.ingest_voice` enveloppait téléchargement, découpage
ET sauvegarde dans un seul `except Exception` traduit en
« Erreur lors de l'ingestion YouTube » : un échec d'écriture en base était
annoncé au visiteur comme un refus de YouTube (503 « réessayez plus tard »),
alors que c'est un défaut à nous (500). Ici : seul le téléchargement porte ce
message ; le reste remonte tel quel.
"""

from __future__ import annotations

import io
import os
import struct
import sys
import types
import wave
from unittest.mock import MagicMock

import pytest
from core.domain.exceptions import InferenceError
from core.domain.services.voice_ingestion_service import VoiceIngestionService


def _wav_bytes(seconds: float = 0.5, rate: int = 16000) -> bytes:
    out = io.BytesIO()
    with wave.open(out, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(
            b"".join(struct.pack("<h", 3000) for _ in range(int(seconds * rate)))
        )
    return out.getvalue()


class _FakeYoutubeDL:
    """`yt_dlp.YoutubeDL` factice : écrit le WAV là où le service l'attend."""

    behaviour: str = "ok"

    def __init__(self, opts):
        self.opts = opts

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def extract_info(self, url, download=True):
        if self.behaviour == "refused":
            raise RuntimeError("HTTP Error 403: Forbidden")
        temp_dir = os.path.dirname(self.opts["outtmpl"])
        with open(os.path.join(temp_dir, "vid42.wav"), "wb") as f:
            f.write(_wav_bytes())
        return {"id": "vid42", "webpage_url": "https://www.youtube.com/watch?v=vid42"}


@pytest.fixture
def fake_yt_dlp(monkeypatch):
    module = types.ModuleType("yt_dlp")
    module.YoutubeDL = _FakeYoutubeDL  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "yt_dlp", module)
    _FakeYoutubeDL.behaviour = "ok"
    return _FakeYoutubeDL


def _service(repository):
    return VoiceIngestionService(voice_profile_repository=repository)


def test_a_refused_download_is_a_youtube_error(fake_yt_dlp):
    fake_yt_dlp.behaviour = "refused"
    repository = MagicMock()

    with pytest.raises(InferenceError) as exc:
        _service(repository).ingest_voice(
            name="n", language="japanese", youtube_url_or_query="chanson"
        )

    assert "YouTube" in str(exc.value) and "403" in str(exc.value)
    repository.save_voice_sample.assert_not_called()


def test_a_failed_save_is_not_blamed_on_youtube(fake_yt_dlp):
    pytest.importorskip("pydub")
    repository = MagicMock()
    repository.save_voice_sample.side_effect = RuntimeError("disque plein")

    with pytest.raises(RuntimeError, match="disque plein"):
        _service(repository).ingest_voice(
            name="n", language="japanese", youtube_url_or_query="chanson"
        )


def test_a_successful_ingestion_returns_the_saved_profile(fake_yt_dlp):
    pytest.importorskip("pydub")
    repository = MagicMock()
    repository.save_voice_sample.return_value = "profil"

    assert (
        _service(repository).ingest_voice(
            name="n", language="japanese", youtube_url_or_query="chanson"
        )
        == "profil"
    )
    kwargs = repository.save_voice_sample.call_args.kwargs
    assert kwargs["origin_detail"] == "https://www.youtube.com/watch?v=vid42"
    assert kwargs["audio_bytes"][:4] == b"RIFF"
