import logging
from unittest.mock import MagicMock

import pytest
from core.domain.entities.ai_schemas import InferenceResponse
from core.domain.exceptions import InferenceError, ParsingError
from core.domain.services.llm_service import LLMService
from pydantic import BaseModel


class MockSchema(BaseModel):
    name: str
    age: int


def test_generate_structured_success():
    inference_engine = MagicMock()
    prompt_manager = MagicMock()
    # Mocking a valid JSON response
    inference_engine.generate.return_value = InferenceResponse(
        text='{"name": "Alice", "age": 30}'
    )

    service = LLMService(inference_engine, prompt_manager)
    result = service.generate_structured("test prompt", MockSchema)

    assert result.name == "Alice"
    assert result.age == 30
    assert inference_engine.generate.call_count == 1


def test_generate_structured_retry_success():
    inference_engine = MagicMock()
    prompt_manager = MagicMock()

    # First call returns invalid JSON, second call returns valid JSON
    inference_engine.generate.side_effect = [
        InferenceResponse(text="Invalid JSON string"),
        InferenceResponse(text='{"name": "Bob", "age": 25}'),
    ]

    service = LLMService(inference_engine, prompt_manager)
    result = service.generate_structured("test prompt", MockSchema)

    assert result.name == "Bob"
    assert result.age == 25
    assert inference_engine.generate.call_count == 2


def test_generate_structured_retry_failure():
    inference_engine = MagicMock()
    prompt_manager = MagicMock()

    # Both calls return invalid JSON
    inference_engine.generate.side_effect = [
        InferenceResponse(text="Invalid JSON 1"),
        InferenceResponse(text="Invalid JSON 2"),
    ]

    service = LLMService(inference_engine, prompt_manager)
    with pytest.raises(ParsingError) as excinfo:
        service.generate_structured("test prompt", MockSchema)

    assert "JSON recovery failed after retry" in str(excinfo.value)
    assert inference_engine.generate.call_count == 2


def test_generate_inference_error_context():
    inference_engine = MagicMock()
    prompt_manager = MagicMock()
    inference_engine.generate.side_effect = Exception("Connection Timeout")

    service = LLMService(inference_engine, prompt_manager)
    with pytest.raises(InferenceError) as excinfo:
        service.generate("test prompt")

    assert "AI Generation failed: Connection Timeout" in str(excinfo.value)
    assert excinfo.value.context.get("original_error") == "Connection Timeout"


def test_generate_inference_error_logging(caplog):
    inference_engine = MagicMock()
    prompt_manager = MagicMock()
    inference_engine.generate.side_effect = Exception("Connection Timeout")

    # Ensure logger propagates and level is high enough
    logger = logging.getLogger("animetix")
    logger.propagate = True

    service = LLMService(inference_engine, prompt_manager)

    with caplog.at_level(logging.ERROR, logger="animetix"):
        with pytest.raises(InferenceError):
            service.generate("test prompt")

    # Check records instead of text for better reliability
    assert any(
        "AI Generation failed: Connection Timeout" in record.message
        for record in caplog.records
    )


def test_generate_raises_on_engine_soft_failure_instead_of_returning_the_message():
    """Vu en prod le 2026-09-12 sur /api/v1/graph/world-map/ : les 16 resumes de
    la carte du monde etaient « Echec critique : Tous les moteurs LLM ont
    echoue. Derniere erreur: GoogleGenAI ... API key not valid ... », le detail
    de l'erreur compris, servi a tout visiteur. Le moteur de repli rend un
    `InferenceResponse.failure(...)` (is_error=True) et `generate` en renvoyait
    le texte comme une generation reussie : chaque appelant qui fait confiance
    a la chaine publie la panne. Un echec doit etre une exception, comme une
    reponse vide l'est deja."""
    inference_engine = MagicMock()
    inference_engine.generate.return_value = InferenceResponse.failure(
        "Échec critique : Tous les moteurs LLM ont échoué. Dernière erreur: 400"
    )
    service = LLMService(inference_engine, MagicMock())

    with pytest.raises(InferenceError) as exc:
        service.generate("résume ce groupe d'œuvres")

    assert "Tous les moteurs LLM ont échoué" in str(exc.value)
