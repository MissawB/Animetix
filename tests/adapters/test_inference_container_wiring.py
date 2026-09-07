"""Le safety_engine du guardrail doit parler à un backend qui existe.

Il était câblé sur l'UnifiedInferenceAdapter, qui pointe sur localhost:11434 --
adresse où rien n'écoute dans le conteneur web (ni LLM_API_BASE ni LLM_MODEL_NAME
n'y sont définis). Chaque modération payait donc un appel voué à l'échec avant de
retomber sur le gros modèle.
"""

import re
from pathlib import Path

CONTAINER = (
    Path(__file__).resolve().parents[2]
    / "backend"
    / "api"
    / "animetix"
    / "containers"
    / "inference.py"
)


def _provider_block(name: str) -> str:
    source = CONTAINER.read_text(encoding="utf-8")
    match = re.search(
        rf"^    {name} = providers\.Singleton\((.*?)^    \)", source, re.M | re.S
    )
    assert match, f"provider {name} not found in inference.py"
    return match.group(1)


def test_local_guardrail_is_wired_to_the_brain_not_to_localhost():
    block = _provider_block("local_guardrail_adapter")
    assert "brain_guardrail_adapter" in block
    assert "unified_inference_adapter" not in block


def test_brain_guardrail_adapter_is_pinned_to_the_guardrail_role():
    block = _provider_block("brain_guardrail_adapter")
    assert "GUARDRAIL_OLLAMA_MODEL" in block


# --- le SLM passe par le meme garde que la chaine ---------------------------

AGENTIC = CONTAINER.with_name("agentic.py")


def test_slm_engine_is_chosen_by_the_local_inference_gate():
    """`pick_slm_engine` decide ; le conteneur doit l'appeler avec le vrai garde.

    Sans ca, la fonction pure est verte et la prod charge quand meme le 3B."""
    source = CONTAINER.read_text(encoding="utf-8")
    match = re.search(
        r"^    slm_engine = pick_slm_engine\((.*?)\)", source, re.M | re.S
    )
    assert match, "inference.py n'expose pas de provider slm_engine via pick_slm_engine"
    assert "local_enabled=LOCAL_INFERENCE_ENABLED" in match.group(1)


def test_llm_service_takes_its_slm_from_the_gate_not_from_the_local_adapter():
    """`agentic.py` passait `inference.compact_reasoning_adapter` en dur : le
    seul chemin vers un poids local que `local_inference_enabled()` ne
    couvrait pas, et celui qui a tue animetix-health-monitoring le
    2026-09-07."""
    source = AGENTIC.read_text(encoding="utf-8")
    match = re.search(
        r"^    llm_service = providers\.Singleton\((.*?)^    \)", source, re.M | re.S
    )
    assert match, "provider llm_service introuvable dans agentic.py"
    block = match.group(1)
    assert "slm_engine=inference.slm_engine" in block
    assert "compact_reasoning_adapter" not in block
