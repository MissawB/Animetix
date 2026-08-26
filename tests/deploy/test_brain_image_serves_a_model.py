"""The brain image no longer runs a text model server -- it serves vision only.

Text generation moved to `animetix-llm` on 2026-08-26 (Dockerfile.llm). Keeping
Ollama in the brain image would mean shipping ~12 GB of weights and waking a
second GPU for a role nothing calls anymore. `brain_engine` (a
`UnifiedInferenceAdapter`) stays: its vision mixins (CLIP, CCIP, video
analysis, SmolVLM) never dialed Ollama, they load lazily via transformers.

Correction 1 (2026-08-26): `/generate` and `/moderate` themselves did NOT move
out of `adapters/inference/brain_service.py` -- that module is served by BOTH
`Dockerfile.brain` and `Dockerfile.llm` (`uvicorn adapters.inference.brain_service:app`
in both). Deleting the routes from the shared module would have shipped the
next `animetix-llm` image with no way to generate text at all, CI green the
whole time. Instead the brain image simply never sets `SERVES_TEXT=1`, so
those two routes 503 on it (`_require_text_serving`) while staying alive on
`animetix-llm`. The tests below check the IMAGE's declared capability, not the
shared module's route table.
"""

from pathlib import Path

import yaml

REPO_ROOT = Path(__file__).resolve().parents[2]
DOCKERFILE = (REPO_ROOT / "deploy" / "Dockerfile.brain").read_text(encoding="utf-8")
LLM_DOCKERFILE = (REPO_ROOT / "deploy" / "Dockerfile.llm").read_text(encoding="utf-8")
BRAIN_SERVICE = (
    REPO_ROOT / "backend" / "adapters" / "inference" / "brain_service.py"
).read_text(encoding="utf-8")
CLOUDBUILD = yaml.safe_load(
    (REPO_ROOT / "cloudbuild.yaml").read_text(encoding="utf-8-sig")
)


def test_brain_no_longer_ships_a_model_server():
    """Le texte vit sur animetix-llm depuis le 2026-08-26. Garder Ollama ici,
    c'est garder ~12 GB de poids dans l'image et un second GPU réveillé pour rien."""
    assert "ollama" not in DOCKERFILE.lower()
    assert (
        "merge_and_unload" not in DOCKERFILE
    ), "l'étage de bake GGUF d'otaku a été retiré"


def test_brain_still_carries_the_vision_stack():
    """La réduction ne doit pas emporter la vision avec elle : brain_engine porte
    CLIP, CCIP et SmolVLM, et c'est tout ce que le service sert désormais."""
    assert "brain_engine" in BRAIN_SERVICE
    for route in ("/vision/embedding", "/vision/describe", "/video/describe"):
        assert route in BRAIN_SERVICE


def test_brain_no_longer_exposes_text_generation():
    """`/generate` et `/moderate` restent dans le module partagé (animetix-llm
    en a besoin) : ce n'est plus le fichier qu'on interroge, mais l'IMAGE brain
    elle-même, qui ne doit rien porter permettant de les servir -- ni Ollama, ni
    le drapeau qui les débloque."""
    assert "ollama" not in DOCKERFILE.lower()
    assert "SERVES_TEXT" not in DOCKERFILE


def test_llm_image_is_the_one_that_declares_it_serves_text():
    """Garde symétrique à celui ci-dessus : sans lui, si `Dockerfile.llm`
    cessait de poser `SERVES_TEXT=1`, ou si `/generate`/`/moderate` disparaissaient
    du module partagé, `animetix-llm` répondrait 503 à toute génération -- une
    régression qu'aucun des deux tests ci-dessus n'aurait attrapée seul."""
    assert "SERVES_TEXT=1" in LLM_DOCKERFILE
    assert '"/generate"' in BRAIN_SERVICE
    assert '"/moderate"' in BRAIN_SERVICE


def test_cloudbuild_can_actually_build_the_image():
    """Default Cloud Build = 10 min deadline and a 100 GB disk; this image is
    ~13 GB and spends minutes pulling weights. The defaults fail it."""
    assert CLOUDBUILD["timeout"] != "600s"
    assert int(CLOUDBUILD["timeout"].rstrip("s")) >= 1800

    options = CLOUDBUILD["options"]
    assert int(options["diskSizeGb"]) >= 150
