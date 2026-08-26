"""Le service ne peut servir qu'un tag que sa propre image a registré.

Ollama 404 sur un tag inconnu, et ce 404 est invisible : `health_check` sonde
`/api/tags` pour la JOIGNABILITÉ et ne vérifie jamais que `model_name` figure
dans la liste. La prod a tourné comme ça -- révision pinnée sur `qwen3.5:9b`,
image bakant `otaku-qwen:7b`.

Ce fichier lit les DÉFAUTS COMMITÉS via regex, sans importer : un
`LLM_MODEL_NAME` posé par un développeur ne doit pas décider si le garde passe.
Complémentaire de test_llm_image_serves_a_model.py, qui teste la valeur
EFFECTIVE en important la constante. Ne pas fusionner : modes de panne différents.
"""

import pathlib
import re

import yaml

ROOT = pathlib.Path(__file__).resolve().parents[2]
DOCKERFILE = ROOT / "deploy" / "Dockerfile.llm"
DEPLOYMENTS = ROOT / "deploy" / "deployments.yaml"
LOCAL_MODELS = ROOT / "backend" / "core" / "utils" / "local_models.py"

BAKED_ARGS = ("OLLAMA_MODEL", "GUARDRAIL_MODEL")


def _baked_tags() -> set[str]:
    text = DOCKERFILE.read_text(encoding="utf-8")
    tags = set()
    for arg in BAKED_ARGS:
        match = re.search(rf"^ARG {arg}=(?P<tag>\S+)", text, re.MULTILINE)
        assert match, f"ARG {arg} a disparu de Dockerfile.llm"
        tags.add(match.group("tag"))
    return tags


def test_llm_manifest_does_not_pin_an_unbaked_tag():
    llm_env = yaml.safe_load(DEPLOYMENTS.read_text(encoding="utf-8"))["gcp_services"][
        "llm"
    ]["env_vars"]
    pinned = llm_env.get("LLM_MODEL_NAME")
    if pinned is None:
        return  # Pas d'override : la constante de rôle décide, couvert ci-dessous.
    assert pinned in _baked_tags(), (
        f"deployments.yaml pinne LLM_MODEL_NAME={pinned!r}, que Dockerfile.llm ne "
        f"registre jamais (bakés : {sorted(_baked_tags())})."
    )


def test_local_models_default_tag_is_baked():
    match = re.search(
        r'LLM_OLLAMA_MODEL = os\.getenv\(\s*"LLM_MODEL_NAME",\s*"(?P<tag>[^"]+)"',
        LOCAL_MODELS.read_text(encoding="utf-8"),
    )
    assert match, "le défaut de LLM_OLLAMA_MODEL ne correspond plus à la forme attendue"
    assert match.group("tag") in _baked_tags()


def test_guardrail_role_default_tag_is_baked():
    match = re.search(
        r'GUARDRAIL_OLLAMA_MODEL = os\.getenv\(\s*"GUARDRAIL_MODEL_NAME",\s*"(?P<tag>[^"]+)"',
        LOCAL_MODELS.read_text(encoding="utf-8"),
    )
    assert match, "GUARDRAIL_OLLAMA_MODEL n'est plus déclaré dans local_models.py"
    assert match.group("tag") in _baked_tags()
