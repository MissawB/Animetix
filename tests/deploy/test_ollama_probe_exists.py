"""Le gate censé protéger un build de 19 GB doit avoir un instrument.

Le dépinnage d'Ollama est le seul changement de l'extraction dont l'échec est
SILENCIEUX : une version qui refuse le GPU retombe sur CPU sans erreur, avec
pour seul symptôme de la lenteur (~4 tok/s au lieu de ~40). Le plan (Task 1)
mesure ça sur une image de ~10 Mo AVANT de construire les ~19 Go.

Le fichier manquait au dépôt : le report des opérations Google Cloud portait
sur leur EXÉCUTION, pas sur l'écriture du fichier. Sans lui, il n'y a
littéralement rien à lancer au prochain dépinnage.
"""

import pathlib

import pytest

PROBE = (
    pathlib.Path(__file__).resolve().parents[2]
    / "deploy"
    / "probe"
    / "Dockerfile.ollama-probe"
)


@pytest.fixture(scope="module")
def probe() -> str:
    assert PROBE.exists(), f"{PROBE} manque : le gate n'a aucun instrument"
    return PROBE.read_text(encoding="utf-8")


def test_the_version_under_test_is_a_build_arg(probe):
    """Le probe existe pour ITÉRER sur des versions (~4 min par tour) : une
    version en dur imposerait d'éditer le fichier à chaque essai."""
    assert "ARG OLLAMA_VERSION" in probe
    assert "OLLAMA_VERSION=${OLLAMA_VERSION}" in probe


def test_it_loads_the_model_it_is_meant_to_validate(probe):
    """Démarrer Ollama ne prouve rien : ce qu'on valide, c'est qu'il CHARGE
    l'architecture qwen3_5. Un `ollama serve` seul passerait sur une version
    qui 404 sur ce modèle."""
    from core.utils.local_models import LLM_OLLAMA_MODEL

    assert LLM_OLLAMA_MODEL in probe
    assert "ollama pull" in probe
    assert "ollama run" in probe


def test_it_reports_a_measurable_throughput(probe):
    """`--verbose` est ce qui rend le verdict lisible : un `eval rate` sous
    15 tok/s est un repli CPU déguisé, invisible autrement."""
    assert "--verbose" in probe


def test_it_stays_a_tiny_image(probe):
    """Le point entier est de ne PAS payer 19 GB : aucun modèle baké, aucune
    source du dépôt copiée."""
    assert "COPY" not in probe
    assert "requirements" not in probe
