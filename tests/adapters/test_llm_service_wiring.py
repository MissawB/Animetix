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
