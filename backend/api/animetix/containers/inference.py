import os
import sys

from core.utils.gemini_models import GEMINI_FLASH
from core.utils.inference_config import (
    gemini_configured,
    local_inference_enabled,
    validate_inference_config,
)
from core.utils.local_models import (
    COMPACT_REASONING_MODEL,
    GUARDRAIL_OLLAMA_MODEL,
    LLM_OLLAMA_MODEL,
    LOCAL_DIFFUSION_MODEL_ID,
    LOCAL_TEXT_MODEL,
)
from dependency_injector import containers, providers
from django.conf import settings
from django.core.exceptions import ImproperlyConfigured

from .lazy import LazyClass

try:
    is_testing = (
        settings.configured
        and settings.SETTINGS_MODULE == "animetix_project.test_settings"
    )
except ImproperlyConfigured:
    is_testing = False

# `collectstatic` runs at image-build time, where no inference backend is
# configured and none is needed; the startup guardrail must not fail the build.
is_collectstatic = "collectstatic" in sys.argv

if not is_testing and not is_collectstatic:
    validate_inference_config()

LOCAL_INFERENCE_ENABLED = local_inference_enabled(
    getattr(settings, "IS_PRODUCTION", False)
)


def build_inference_chain(
    *,
    local_enabled: bool,
    unified,
    compact_reasoning,
    local_text,
    brain_api,
    google_genai,
    local_guardrail,
    gemini_enabled: bool = True,
):
    """Order the fallback chain for the host we are actually running on.

    `gemini_enabled` (2026-09-13) : sans clé Gemini configurée, l'adaptateur
    Google est absent de la chaîne — voir `gemini_configured`. Hors hôte la
    chaîne se réduit alors au brain.

    In the web container the three local adapters cannot work -- there is no
    Ollama on localhost, and loading transformers weights OOM-kills the 4 GiB
    instance -- yet they sit AHEAD of the managed Brain API, so the process died
    before ever reaching a backend that works. Off-host, the chain is remote-only.
    """
    last_resort = [google_genai] if gemini_enabled else []
    if not local_enabled:
        return [brain_api, *last_resort]
    return [
        unified,  # 1. Local Ollama (FREE)
        compact_reasoning,  # 2. Compact Reasoning Core (3B optimized)
        local_text,  # 3. Local Transformers (FREE fallback)
        brain_api,  # 4. Central Brain API (MANAGED)
        *last_resort,  # 5. External Gemini (LAST RESORT, only with a key)
        local_guardrail,
    ]


def pick_slm_engine(*, local_enabled: bool, compact_reasoning, main):
    """The engine behind ``use_slm=True``, chosen by the SAME gate as the chain.

    The chain above was gated on 2026-07-12, but ``LLMService`` kept receiving
    ``compact_reasoning`` as ``slm_engine`` unconditionally -- the one road to
    local weights that ``local_inference_enabled()`` did not cover. Every RAG
    query goes down it: ``SemanticRouter.classify`` calls ``generate_structured
    (use_slm=True)`` right after the guardrail. Measured on 2026-09-07: the
    2 GiB animetix-health-monitoring job ran ``from_pretrained`` on
    WeiboAI/VibeThinker-3B, ran out of disk (2.1 GiB free for 4.9), then was
    OOM-killed 29 s later. Off-host the SLM is the main engine -- the remote
    chain -- which is exactly the fallback ``LLMService.__init__`` already has
    for a missing ``slm_engine``.
    """
    return compact_reasoning if local_enabled else main


class InferenceContainer(containers.DeclarativeContainer):
    infrastructure = providers.DependenciesContainer()

    unified_inference_adapter = providers.Singleton(
        LazyClass(
            "adapters.inference.unified_inference_adapter", "UnifiedInferenceAdapter"
        ),
        api_base=os.getenv("LLM_API_BASE", "http://localhost:11434/v1"),
        model_name=LLM_OLLAMA_MODEL,
    )

    local_text_adapter = providers.Singleton(
        LazyClass("adapters.inference.local_text_adapter", "LocalTextAdapter"),
        model_id=LOCAL_TEXT_MODEL,
        use_4bit=True,
        usage_port=infrastructure.usage_port,
    )

    google_genai_adapter = providers.Singleton(
        LazyClass("adapters.inference.google_genai_adapter", "GoogleGenAIAdapter"),
        api_key=os.getenv("GEMINI_API_KEY"),
        project=os.getenv("GOOGLE_CLOUD_PROJECT", "animetix"),
        location=os.getenv("GOOGLE_CLOUD_LOCATION", "europe-west9"),
        model_name=GEMINI_FLASH,
        usage_port=infrastructure.usage_port,
    )

    # Le même adaptateur que celui de la chaîne, épinglé sur le modérateur.
    # Séparé de `brain_api_adapter` pour que la modération n'occupe pas le 27B.
    # Depuis l'extraction du LLM, les deux composent animetix-llm : le guardrail
    # a déménagé avec Qwen3.8 pour que le chemin de chat complet (modération puis
    # génération) tienne sur UNE carte au lieu d'en réveiller deux.
    brain_guardrail_adapter = providers.Singleton(
        LazyClass("adapters.inference.brain_api_adapter", "BrainAPIAdapter"),
        api_url=os.getenv("LLM_API_URL", ""),
        api_key=settings.LLM_API_KEY,
        model=GUARDRAIL_OLLAMA_MODEL,
    )

    local_guardrail_adapter = providers.Singleton(
        LazyClass(
            "adapters.inference.local_guardrail_adapter", "LocalGuardrailAdapter"
        ),
        inference_engine=brain_guardrail_adapter,
    )

    # Revue 1 (2026-08-26) : `BrainAPICapabilitiesMixin` (vision/audio/3D/manga)
    # n'a pas déménagé -- ces routes restent servies par le brain. Repointer
    # cet adaptateur en bloc sur LLM_API_URL aurait envoyé toute la vision vers
    # un service qui ne sert aucune de ces routes. `vision_api_url` porte donc
    # BRAIN_API_URL séparément ; `api_url` (texte) porte LLM_API_URL.
    brain_api_adapter = providers.Singleton(
        LazyClass("adapters.inference.brain_api_adapter", "BrainAPIAdapter"),
        api_url=os.getenv("LLM_API_URL", ""),
        api_key=settings.LLM_API_KEY,
        vision_api_url=os.getenv("BRAIN_API_URL", ""),
        # La CLÉ suit la destination (revue finale, 2026-08-26). Les deux
        # images ne montent pas le même secret : l'image LLM valide contre
        # LLM_API_KEY, l'image vision contre BRAIN_API_KEY. Envoyer la clé du
        # LLM au brain, c'est un 401 sur les 28 routes vision.
        vision_api_key=settings.BRAIN_API_KEY,
    )

    compact_reasoning_adapter = providers.Singleton(
        LazyClass(
            "adapters.inference.compact_reasoning_adapter", "CompactReasoningAdapter"
        ),
        model_id=COMPACT_REASONING_MODEL,
        use_4bit=True,
        usage_port=infrastructure.usage_port,
    )

    diffusers_adapter = providers.Singleton(
        LazyClass("adapters.inference.diffusers_adapter", "DiffusersAdapter"),
        model_id=LOCAL_DIFFUSION_MODEL_ID,
        use_fp16=True,
        usage_port=infrastructure.usage_port,
    )

    # Etage CPU de pre-filtrage du garde-fou (design 2026-08-07). Singleton :
    # l'artefact se charge une fois, paresseusement, a la premiere requete —
    # un artefact absent ne doit pas empecher le conteneur de booter.
    #
    # `artifact_path` vient EXCLUSIVEMENT du reglage Django (contrainte globale
    # 11) : `joblib.load` execute du code arbitraire, donc ce chemin ne doit
    # jamais deriver d'une entree utilisateur. La chaine de confiance complete
    # est ecrite au-dessus de `GUARDRAIL_CPU_ARTIFACT` dans `settings.py`.
    prompt_classifier = providers.Singleton(
        LazyClass(
            "adapters.inference.char_ngram_prompt_classifier",
            "CharNgramPromptClassifier",
        ),
        artifact_path=settings.GUARDRAIL_CPU_ARTIFACT,
    )

    inference_engine = providers.Singleton(
        LazyClass("adapters.inference.fallback_adapter", "FallbackInferenceAdapter"),
        adapters=providers.List(
            *build_inference_chain(
                local_enabled=LOCAL_INFERENCE_ENABLED,
                unified=unified_inference_adapter,
                compact_reasoning=compact_reasoning_adapter,
                local_text=local_text_adapter,
                brain_api=brain_api_adapter,
                google_genai=google_genai_adapter,
                local_guardrail=local_guardrail_adapter,
                gemini_enabled=gemini_configured(os.getenv("GEMINI_API_KEY")),
            )
        ),
        obs_service=infrastructure.obs_service,
    )

    # Alias, not a new Singleton: the SLM must be the very same instance as the
    # adapter (or chain) it resolves to, so nothing gets loaded twice.
    slm_engine = pick_slm_engine(
        local_enabled=LOCAL_INFERENCE_ENABLED,
        compact_reasoning=compact_reasoning_adapter,
        main=inference_engine,
    )
