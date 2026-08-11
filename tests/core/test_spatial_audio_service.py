import pytest
from core.domain.services.spatial_audio_service import NativeSpeechLLMService

# Les tests de l'homonyme `VoiceCloningService` de ce module ont disparu avec la
# classe (2026-08-10). Ils étaient le seul appelant qui lui restait, et c'est
# précisément ce qui rendait son abandon invisible : la suite restait verte sur
# une classe que plus rien ne servait. Le clonage vocal réellement servi est
# couvert par `tests/core/services/test_voice_cloning_service.py` et
# `tests/api/test_voice_cloning_api.py`.


@pytest.fixture
def native_s2s_service(mock_engine):
    return NativeSpeechLLMService(inference_engine=mock_engine)


def test_process_voice_interaction_success(native_s2s_service, mock_engine):
    mock_engine.speech_to_speech.return_value = b"response_audio"
    res = native_s2s_service.process_voice_interaction(b"input")
    assert res["status"] == "success"
    assert res["audio_data"] == b"response_audio"


def test_process_voice_interaction_failure(native_s2s_service, mock_engine):
    mock_engine.speech_to_speech.return_value = b""
    res = native_s2s_service.process_voice_interaction(b"input")
    assert res["status"] == "error"
