"""EXPECTED_API_KEY doit démarrer depuis LLM_API_KEY OU BRAIN_API_KEY.

`brain_service.py` est un seul module applicatif servi par DEUX images
(`Dockerfile.llm` et `Dockerfile.brain`), chacune ne montant qu'un seul
secret (`deploy/deployments.yaml`). Avant ce correctif, seul BRAIN_API_KEY
était lu à l'import : le service animetix-llm, qui ne reçoit que
LLM_API_KEY, se serait arrêté au démarrage (`sys.exit(1)`) avant la première
requête.

Deux stratégies, pour deux natures de test :

- La logique de PRIORITÉ (`_pick_api_key`) est une fonction pure, testée en
  process, sans toucher au module. `brain_service` définit des routes
  FastAPI dont le corps regarde les globals du module AU MOMENT DE L'APPEL
  (pas à la définition) ; un `importlib.reload()` depuis ce fichier
  réassignerait `app`/`brain_engine` en place et casserait silencieusement
  tout autre fichier de test qui a capturé ces objets à la collecte (constaté
  : 2 échecs distants dans test_brain_service_routes.py /
  test_brain_json_mode_contract.py la première fois que ce fichier a essayé
  le reload -- voir task-8-report.md, ronde de correction 1).
- Le chemin FATAL (`sys.exit(1)` quand aucune clé n'est configurée) est un
  effet de bord à l'IMPORT : testé dans un SOUS-PROCESSUS propre, qui ne
  touche jamais le module partagé par le reste de la suite.
"""

import os
import subprocess
import sys

import pytest
from adapters.inference.brain_service import _pick_api_key

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def test_llm_api_key_alone_is_picked():
    """L'image animetix-llm (Dockerfile.llm) ne monte que LLM_API_KEY."""
    assert _pick_api_key("llm-only-secret", None) == "llm-only-secret"


def test_brain_api_key_alone_is_still_picked():
    """L'image animetix-brain (Dockerfile.brain, vision) ne monte que
    BRAIN_API_KEY -- ce chemin ne doit pas régresser."""
    assert _pick_api_key(None, "brain-only-secret") == "brain-only-secret"


def test_llm_api_key_takes_priority_when_both_are_set():
    assert _pick_api_key("llm-secret", "brain-secret") == "llm-secret"


def test_neither_key_is_picked():
    assert _pick_api_key(None, None) is None


# --- import-time fatal exit : sous-processus, jamais le process de test ------


def _run_import_in_subprocess(env_overrides: dict) -> subprocess.CompletedProcess:
    env = dict(os.environ)
    env.pop("LLM_API_KEY", None)
    env.pop("BRAIN_API_KEY", None)
    env.update(env_overrides)
    env["PYTHONPATH"] = os.pathsep.join(
        [os.path.join(REPO_ROOT, "backend"), os.path.join(REPO_ROOT, "backend", "api")]
    )
    return subprocess.run(
        [sys.executable, "-c", "import adapters.inference.brain_service"],
        env=env,
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        timeout=60,
    )


@pytest.mark.integration
def test_neither_key_configured_exits_fatally_at_import():
    result = _run_import_in_subprocess({})
    assert result.returncode == 1
    # Le message doit nommer LES DEUX variables, pas seulement BRAIN_API_KEY --
    # sinon il ment à qui déploie animetix-llm.
    assert "LLM_API_KEY" in result.stderr
    assert "BRAIN_API_KEY" in result.stderr


@pytest.mark.integration
def test_llm_api_key_alone_starts_the_service_end_to_end():
    result = _run_import_in_subprocess({"LLM_API_KEY": "llm-only-secret-e2e"})
    assert result.returncode == 0, result.stderr


@pytest.mark.integration
def test_brain_api_key_alone_starts_the_service_end_to_end():
    result = _run_import_in_subprocess({"BRAIN_API_KEY": "brain-only-secret-e2e"})
    assert result.returncode == 0, result.stderr
