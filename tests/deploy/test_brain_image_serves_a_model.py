"""The brain image no longer runs a text model server -- it serves vision only.

Text generation moved to `animetix-llm` on 2026-08-26 (Dockerfile.llm). Keeping
Ollama in the brain image would mean shipping ~12 GB of weights and waking a
second GPU for a role nothing calls anymore. `brain_engine` (a
`UnifiedInferenceAdapter`) stays: its vision mixins (CLIP, CCIP, video
analysis, SmolVLM) never dialed Ollama, they load lazily via transformers.
"""

from pathlib import Path

import yaml

REPO_ROOT = Path(__file__).resolve().parents[2]
DOCKERFILE = (REPO_ROOT / "deploy" / "Dockerfile.brain").read_text(encoding="utf-8")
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
    service = (
        REPO_ROOT / "backend" / "adapters" / "inference" / "brain_service.py"
    ).read_text(encoding="utf-8")
    assert "brain_engine" in service
    for route in ("/vision/embedding", "/vision/describe", "/video/describe"):
        assert route in service


def test_brain_no_longer_exposes_text_generation():
    service = (
        REPO_ROOT / "backend" / "adapters" / "inference" / "brain_service.py"
    ).read_text(encoding="utf-8")
    assert '"/generate"' not in service
    assert "def engine_for" not in service
    assert "def _served_models" not in service


def test_cloudbuild_can_actually_build_the_image():
    """Default Cloud Build = 10 min deadline and a 100 GB disk; this image is
    ~13 GB and spends minutes pulling weights. The defaults fail it."""
    assert CLOUDBUILD["timeout"] != "600s"
    assert int(CLOUDBUILD["timeout"].rstrip("s")) >= 1800

    options = CLOUDBUILD["options"]
    assert int(options["diskSizeGb"]) >= 150
