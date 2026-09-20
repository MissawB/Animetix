"""Le safety_engine du guardrail doit parler à un backend qui existe.

Il était câblé sur l'UnifiedInferenceAdapter, qui pointe sur localhost:11434 --
adresse où rien n'écoute dans le conteneur web (ni LLM_API_BASE ni LLM_MODEL_NAME
n'y sont définis). Chaque modération payait donc un appel voué à l'échec avant de
retomber sur le gros modèle.

Ces tests lisent le GRAPHE des providers (`provider.kwargs`), pas le texte
source : la première version cherchait des blocs `providers.Singleton(...)`
par expression régulière, et un reformatage ou un renommage de variable la
cassait sans que le câblage ait changé (suivi de la revue de l'étage SLM).
"""

from animetix.containers.agentic import AgenticContainer
from animetix.containers.inference import (
    GUARDRAIL_OLLAMA_MODEL,
    LOCAL_INFERENCE_ENABLED,
    InferenceContainer,
)


def test_local_guardrail_is_wired_to_the_brain_not_to_localhost():
    engine = InferenceContainer.local_guardrail_adapter.kwargs["inference_engine"]
    assert engine is InferenceContainer.brain_guardrail_adapter
    assert engine is not InferenceContainer.unified_inference_adapter


def test_brain_guardrail_adapter_is_pinned_to_the_guardrail_role():
    kwargs = InferenceContainer.brain_guardrail_adapter.kwargs
    assert kwargs["model"] == GUARDRAIL_OLLAMA_MODEL
    # Séparé de l'adaptateur de la chaîne : la modération n'occupe pas le 27B.
    assert (
        InferenceContainer.brain_guardrail_adapter
        is not InferenceContainer.brain_api_adapter
    )


# --- le SLM passe par le meme garde que la chaine ---------------------------


def test_slm_engine_is_chosen_by_the_local_inference_gate():
    """`pick_slm_engine` decide ; le conteneur doit l'appeler avec le vrai garde.

    Sans ca, la fonction pure est verte et la prod charge quand meme le 3B."""
    expected = (
        InferenceContainer.compact_reasoning_adapter
        if LOCAL_INFERENCE_ENABLED
        else InferenceContainer.inference_engine
    )
    assert InferenceContainer.slm_engine is expected


def test_llm_service_takes_its_slm_from_the_gate_not_from_the_local_adapter():
    """`agentic.py` passait `inference.compact_reasoning_adapter` en dur : le
    seul chemin vers un poids local que `local_inference_enabled()` ne
    couvrait pas, et celui qui a tue animetix-health-monitoring le
    2026-09-07."""
    slm = AgenticContainer.llm_service.kwargs["slm_engine"]
    assert slm.parent_name == "AgenticContainer.inference.slm_engine"
    for provider in AgenticContainer.llm_service.kwargs.values():
        assert "compact_reasoning" not in str(getattr(provider, "parent_name", ""))
