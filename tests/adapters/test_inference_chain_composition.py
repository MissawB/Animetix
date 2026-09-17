"""The fallback chain must never route production traffic to a local-weight adapter.

Regression cover for the prod 503 of 2026-07-12: the web container (4 GiB) tried
Ollama on localhost, then loaded WeiboAI/VibeThinker-3B through `from_pretrained`
mid-request, exceeded the memory limit and was OOM-killed -- Cloud Run turned the
dead instance into a 503. The managed Brain API sat behind those adapters in the
chain and was never reached.
"""

import pytest
from animetix.containers.inference import build_inference_chain, pick_slm_engine
from core.utils.inference_config import local_inference_enabled

# Sentinels: the composition is about ORDER and MEMBERSHIP, not about the
# adapters themselves.
UNIFIED = "unified(ollama)"
COMPACT = "compact_reasoning(3B local)"
LOCAL_TEXT = "local_text(transformers)"
BRAIN = "brain_api(remote)"
GEMINI = "google_genai(remote)"
GUARDRAIL = "local_guardrail(ollama-backed)"

LOCAL_WEIGHT_ADAPTERS = {UNIFIED, COMPACT, LOCAL_TEXT, GUARDRAIL}


def _chain(local_enabled, gemini_enabled=True):
    return build_inference_chain(
        local_enabled=local_enabled,
        unified=UNIFIED,
        compact_reasoning=COMPACT,
        local_text=LOCAL_TEXT,
        brain_api=BRAIN,
        google_genai=GEMINI,
        local_guardrail=GUARDRAIL,
        gemini_enabled=gemini_enabled,
    )


# --- composition ---------------------------------------------------------


def test_production_chain_has_no_local_adapter():
    """THE regression: a local adapter in the web container = OOM = 503."""
    chain = _chain(local_enabled=False)

    assert not LOCAL_WEIGHT_ADAPTERS.intersection(chain), (
        "a local-weight adapter reached the production chain: it will OOM-kill "
        "the 4 GiB Cloud Run instance on the first generate()"
    )


def test_production_chain_reaches_the_managed_backends():
    chain = _chain(local_enabled=False)

    assert chain == [BRAIN, GEMINI]  # brain first, Gemini as last resort


def test_development_chain_keeps_local_adapters_first():
    """Locally, free local inference stays the preferred path."""
    chain = _chain(local_enabled=True)

    assert chain[0] == UNIFIED
    assert LOCAL_WEIGHT_ADAPTERS.issubset(chain)
    assert BRAIN in chain and GEMINI in chain


def test_production_slm_engine_is_the_remote_chain_not_the_local_3b():
    """Le meme OOM que la chaine, par une autre porte -- mesure le 2026-09-07.

    La chaine etait protegee, mais `LLMService` recevait `compact_reasoning`
    comme `slm_engine` en dur. `SemanticRouter.classify` (`use_slm=True`) le
    prenait donc a chaque requete RAG, hors garde : le job
    animetix-health-monitoring (2 Gio) a tente `from_pretrained` sur
    WeiboAI/VibeThinker-3B, manque de disque (2,1 Gio libres pour 4,9), puis
    est mort en OOM 29 s plus tard. Hors hote local, le SLM est le moteur
    principal -- c'est le repli que `LLMService.__init__` prevoit deja."""
    engine = pick_slm_engine(local_enabled=False, compact_reasoning=COMPACT, main=BRAIN)

    assert engine is BRAIN
    assert engine not in LOCAL_WEIGHT_ADAPTERS


def test_development_slm_engine_is_the_compact_local_model():
    """Localement, le 3B reste le SLM : c'est sa raison d'etre (latence)."""
    engine = pick_slm_engine(local_enabled=True, compact_reasoning=COMPACT, main=BRAIN)

    assert engine is COMPACT


def test_remote_backends_are_present_in_both_modes():
    for local_enabled in (True, False):
        chain = _chain(local_enabled, gemini_enabled=True)
        assert BRAIN in chain, "the managed API must always be reachable"
        assert GEMINI in chain, "with a key configured, Gemini stays the last resort"


def test_gemini_is_absent_from_the_chain_without_a_configured_key():
    """Decision du 2026-09-13 : la cle Gemini est retiree de la prod. Sans cle,
    `GoogleGenAIAdapter` bascule EN SILENCE sur Vertex AI avec les identifiants
    du projet (`use_vertexai = not bool(api_key)`) : retirer le secret seul
    remplacerait une cle morte par un Gemini vivant et facture. Sans cle, Gemini
    n'est simplement plus dans la chaine -- hors hote elle se reduit au brain."""
    for local_enabled in (True, False):
        chain = _chain(local_enabled, gemini_enabled=False)
        assert GEMINI not in chain
        assert BRAIN in chain
    assert _chain(local_enabled=False, gemini_enabled=False) == [BRAIN]


@pytest.mark.parametrize("value", [None, "", "   "])
def test_gemini_is_configured_only_by_a_non_blank_key(value):
    from core.utils.inference_config import gemini_configured

    assert gemini_configured(value) is False


def test_gemini_is_configured_by_a_real_key():
    from core.utils.inference_config import gemini_configured

    assert gemini_configured("AIza-something") is True


# --- policy --------------------------------------------------------------


def test_local_inference_is_off_in_production_by_default(monkeypatch):
    monkeypatch.delenv("ENABLE_LOCAL_INFERENCE", raising=False)

    assert local_inference_enabled(is_production=True) is False
    assert local_inference_enabled(is_production=False) is True


@pytest.mark.parametrize("value", ["1", "true", "TRUE", "yes", "on"])
def test_env_override_can_force_local_inference_on(monkeypatch, value):
    """A prod-like host WITH the RAM/GPU budget can opt back in."""
    monkeypatch.setenv("ENABLE_LOCAL_INFERENCE", value)

    assert local_inference_enabled(is_production=True) is True


@pytest.mark.parametrize("value", ["0", "false", "no", "off"])
def test_env_override_can_force_local_inference_off(monkeypatch, value):
    monkeypatch.setenv("ENABLE_LOCAL_INFERENCE", value)

    assert local_inference_enabled(is_production=False) is False


def test_blank_override_falls_back_to_the_environment_default(monkeypatch):
    monkeypatch.setenv("ENABLE_LOCAL_INFERENCE", "   ")

    assert local_inference_enabled(is_production=True) is False
