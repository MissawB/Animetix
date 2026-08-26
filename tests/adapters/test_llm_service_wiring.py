"""Les appelants texte doivent composer animetix-llm, pas le brain.

Depuis l'extraction (2026-08-26) le brain n'embarque plus Ollama : un provider
resté sur BRAIN_API_URL composerait un port sans serveur et chaque génération
échouerait pendant que /health du brain répondrait toujours "online".

Piège de câblage propre à ce conteneur : `brain_guardrail_adapter` et
`brain_api_adapter` sont déclarés au corps de classe de `InferenceContainer`
avec `api_url=os.getenv("LLM_API_URL", "")`. Ce `os.getenv` est évalué à
l'IMPORT du module conteneur, pas à l'appel du provider -- un
`patch.dict(os.environ, ...)` posé après coup n'a donc aucun effet sur la
valeur déjà figée dans la config du Singleton. On patch l'environnement
AUTOUR d'un `importlib.reload` du module conteneur pour que le corps de
classe soit ré-évalué sous l'environnement patché, puis on restaure le module
réel en sortie de test pour ne pas polluer la suite (ce dépôt a un
historique documenté de fuites de `sys.modules` entre fichiers de test).
"""

import importlib
import os
import sys
from unittest.mock import patch

import pytest

CONTAINER_MODULE = "animetix.containers.inference"


def _reloaded_container(env: dict):
    """Reconstruit InferenceContainer depuis un module ré-importé SOUS l'env patché.

    C'est le reload -- pas l'appel au provider -- qui doit se produire pendant
    que `patch.dict` est actif, puisque c'est le corps de classe qui compose
    `os.getenv("LLM_API_URL", "")`.
    """
    with patch.dict(os.environ, env):
        existing = sys.modules.get(CONTAINER_MODULE)
        module = (
            importlib.reload(existing)
            if existing is not None
            else importlib.import_module(CONTAINER_MODULE)
        )
    return module.InferenceContainer()


@pytest.fixture(autouse=True)
def _restore_real_container_module():
    """Ré-importe le module conteneur sous l'environnement réel après chaque test.

    Sans ça, un module conteneur figé sur un environnement de test patché
    resterait dans `sys.modules` pour tous les fichiers de test suivants.
    """
    yield
    if CONTAINER_MODULE in sys.modules:
        importlib.reload(sys.modules[CONTAINER_MODULE])


def test_text_adapter_dials_the_llm_service_not_the_brain():
    container = _reloaded_container(
        {
            "LLM_API_URL": "https://animetix-llm.example/",
            "BRAIN_API_URL": "https://brain.example/",
        }
    )
    adapter = container.brain_api_adapter()
    assert "animetix-llm" in adapter.api_url
    assert "brain.example" not in adapter.api_url


def test_guardrail_adapter_moved_with_the_llm():
    """Le guardrail déménage AVEC le LLM : le laisser sur le brain réveillerait
    deux L4 par message de chat (modération puis génération)."""
    container = _reloaded_container(
        {
            "LLM_API_URL": "https://animetix-llm.example/",
            "BRAIN_API_URL": "https://brain.example/",
        }
    )
    adapter = container.brain_guardrail_adapter()
    assert "animetix-llm" in adapter.api_url


def test_guardrail_is_pinned_to_the_small_model():
    """La modération est une classification à sortie courte. La faire tourner sur
    le 27B mettrait deux appels au gros modèle sur le chemin critique du chat."""
    from core.utils.local_models import GUARDRAIL_OLLAMA_MODEL

    container = _reloaded_container({"LLM_API_URL": "https://animetix-llm.example/"})
    adapter = container.brain_guardrail_adapter()
    assert adapter.model == GUARDRAIL_OLLAMA_MODEL
    assert "1.5b" in adapter.model


# --- Correction 1 (revue) : le repli interne de l'adaptateur -----------------
#
# Le conteneur passe déjà `api_url=os.getenv("LLM_API_URL", "")` -- une chaîne
# VIDE si la variable manque. Avant ce correctif, le repli interne de
# `BrainAPIAdapter` (`api_url or os.getenv("BRAIN_API_URL")`) composait alors
# SILENCIEUSEMENT le brain : une chaîne vide est falsy, et `check_brain_config`
# valide une URL de brain bien formée sans rien lever. Exactement le mode de
# panne que les tâches 7/8 existent pour supprimer.


def test_adapter_env_fallback_never_composes_the_brain(monkeypatch):
    from adapters.inference.brain_api_adapter import BrainAPIAdapter
    from core.domain.exceptions import ConfigurationError

    monkeypatch.delenv("LLM_API_URL", raising=False)
    monkeypatch.setenv("BRAIN_API_URL", "https://brain.example/")

    # api_url="" reproduit exactement ce que le conteneur passe quand
    # LLM_API_URL est absente : sans repli sur le brain, ceci doit échouer
    # bruyamment plutôt que de composer silencieusement brain.example.
    with pytest.raises(ConfigurationError):
        BrainAPIAdapter(api_url="")


def test_adapter_env_fallback_targets_the_llm_key_not_the_brain_key(monkeypatch):
    from adapters.inference.brain_api_adapter import BrainAPIAdapter

    monkeypatch.setenv("LLM_API_URL", "https://animetix-llm.example/")
    monkeypatch.setenv("LLM_API_KEY", "llm-secret")
    monkeypatch.setenv("BRAIN_API_KEY", "brain-secret")

    adapter = BrainAPIAdapter(api_url="", api_key="")
    assert adapter.api_url == "https://animetix-llm.example/"
    assert adapter.api_key == "llm-secret"


def test_container_brain_api_adapter_splits_text_and_vision_urls():
    """`container.brain_api_adapter()` doit porter LLM_API_URL pour le texte
    ET BRAIN_API_URL pour la vision, sur la MÊME instance -- pas deux
    adaptateurs séparés."""
    container = _reloaded_container(
        {
            "LLM_API_URL": "https://animetix-llm.example/",
            "BRAIN_API_URL": "https://brain.example/",
        }
    )
    adapter = container.brain_api_adapter()
    assert adapter.api_url == "https://animetix-llm.example/"
    assert adapter.vision_api_url == "https://brain.example/"
