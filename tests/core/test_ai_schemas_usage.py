"""Ollama 0.33 (format OpenAI recent) renvoie un `usage` avec un champ imbrique.

`InferenceMetadata.usage` etait type `Optional[Dict[str, int]]` : Pydantic
refusait `prompt_tokens_details` (un dict), APRES la generation -- 88 s perdues
par appel texte local, puis chute sur les moteurs suivants.
"""

from core.domain.entities.ai_schemas import InferenceMetadata


def test_usage_accepts_the_nested_token_details_ollama_sends():
    """Ollama 0.33 / OpenAI recent : prompt_tokens_details est un dict, pas un int.
    Refuser ce champ faisait echouer chaque appel texte local APRES la generation."""
    meta = InferenceMetadata(
        usage={
            "prompt_tokens": 12,
            "completion_tokens": 30,
            "prompt_tokens_details": {"cached_tokens": 0},
        }
    )
    assert meta.usage["prompt_tokens"] == 12
    assert meta.usage["prompt_tokens_details"] == {"cached_tokens": 0}
