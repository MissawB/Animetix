from unittest.mock import MagicMock

import pytest
from adapters.inference.fallback_adapter import FallbackInferenceAdapter
from core.domain.entities.ai_schemas import InferenceResponse
from core.domain.exceptions import InferenceError
from core.ports.inference_port import InferencePort


@pytest.fixture
def mock_adapter_1():
    adapter = MagicMock(spec=InferencePort)
    adapter.health_check.return_value = {"status": "online"}
    return adapter


@pytest.fixture
def mock_adapter_2():
    # Les deux moteurs sont SAINS : ces tests portent sur le repli entre
    # moteurs qui servent, pas sur le routage online/offline. Un `mock_adapter_2`
    # offline empêchait `_route` (exclusion stricte, tâche 3) de jamais le
    # consulter, quel que soit le sort de `mock_adapter_1` -- les tests
    # passaient, mais pas pour la raison qu'ils prétendaient vérifier. Le
    # comportement offline a sa propre couverture dédiée plus bas.
    adapter = MagicMock(spec=InferencePort)
    adapter.health_check.return_value = {"status": "online"}
    return adapter


@pytest.fixture
def fallback_adapter(mock_adapter_1, mock_adapter_2):
    return FallbackInferenceAdapter(adapters=[mock_adapter_1, mock_adapter_2])


def test_generate_success_first(fallback_adapter, mock_adapter_1, mock_adapter_2):
    mock_adapter_1.generate.return_value = InferenceResponse(text="Result 1")
    response = fallback_adapter.generate("prompt")
    assert response.text == "Result 1"
    mock_adapter_1.generate.assert_called_once()
    mock_adapter_2.generate.assert_not_called()


def test_generate_fallback_success(fallback_adapter, mock_adapter_1, mock_adapter_2):
    mock_adapter_1.generate.side_effect = Exception("Fail 1")
    mock_adapter_2.generate.return_value = InferenceResponse(text="Result 2")
    response = fallback_adapter.generate("prompt")
    assert response.text == "Result 2"
    mock_adapter_1.generate.assert_called_once()
    mock_adapter_2.generate.assert_called_once()


def test_generate_all_fail(fallback_adapter, mock_adapter_1, mock_adapter_2):
    mock_adapter_1.generate.side_effect = Exception("Fail 1")
    mock_adapter_2.generate.side_effect = Exception("Fail 2")
    res = fallback_adapter.generate("prompt")
    assert "Tous les moteurs LLM ont échoué" in res.text
    assert "Fail 2" in res.text


def test_health_check(fallback_adapter):
    res = fallback_adapter.health_check()
    assert res["status"] == "online"
    assert len(res["adapters"]) == 2


def test_get_image_embedding_fallback(fallback_adapter, mock_adapter_1, mock_adapter_2):
    mock_adapter_1.get_image_embedding.side_effect = Exception()
    mock_adapter_2.get_image_embedding.return_value = [0.1, 0.2]
    assert fallback_adapter.get_image_embedding(b"data") == [0.1, 0.2]


def test_clone_voice_fallback(fallback_adapter, mock_adapter_1, mock_adapter_2):
    mock_adapter_1.clone_voice.return_value = None
    mock_adapter_2.clone_voice.return_value = b"audio"
    assert fallback_adapter.clone_voice("text", b"ref") == b"audio"


def test_rerank_documents_fallback(fallback_adapter, mock_adapter_1, mock_adapter_2):
    mock_adapter_1.rerank_documents.return_value = [0.9, 0.8]
    assert fallback_adapter.rerank_documents("query", ["doc1", "doc2"]) == [0.9, 0.8]


def test_rerank_documents_fallback_failure(
    fallback_adapter, mock_adapter_1, mock_adapter_2
):
    mock_adapter_1.rerank_documents.side_effect = Exception("Fail")
    assert fallback_adapter.rerank_documents("query", ["doc1", "doc2"]) == [0.0, 0.0]


def test_offline_adapter_is_never_tried_even_when_the_online_one_fails_at_call_time():
    """Exclusion stricte (tâche 3, docstring de `_route`) : un adaptateur qui
    s'est déclaré `offline` à la dernière sonde de santé ne reprend pas de
    trafic tant qu'un autre s'est déclaré `online` -- même quand CET APPEL
    précis, sur le moteur online, échoue. C'est un choix assumé, pas un oubli,
    et il a un prix : une fenêtre d'aveuglement bornée par
    `FALLBACK_HEALTH_TTL_SECONDS` (10s par défaut). `_report_failure`
    raccourcit cette fenêtre en invalidant le cache de santé dès qu'un moteur
    « online » se contredit à l'appel, donc le PROCHAIN `_route` resondera
    immédiatement -- mais l'appel EN COURS, lui, échoue bel et bien sans
    jamais consulter le moteur dégradé qui aurait pu servir."""
    online = MagicMock(spec=InferencePort)
    online.health_check.return_value = {"status": "online"}
    online.clone_voice.side_effect = RuntimeError("online engine crashed")

    offline = MagicMock(spec=InferencePort)
    offline.health_check.return_value = {"status": "offline"}
    offline.clone_voice.return_value = b"would have worked"

    fb = FallbackInferenceAdapter(adapters=[online, offline])

    with pytest.raises(InferenceError):
        fb.clone_voice("text", b"ref")

    online.clone_voice.assert_called_once()
    offline.clone_voice.assert_not_called()
