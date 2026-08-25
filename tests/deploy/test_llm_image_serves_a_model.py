"""L'image LLM doit réellement faire tourner un serveur de modèles.

`brain_service` construit son engine en client OpenAI-compatible contre
LLM_API_BASE et expose /health comme la santé de cet engine. Une image sans
serveur sur ce port = GPU inerte, /health "offline", et le routeur web qui
écarte le service entier.

Ces assertions portent sur le CONTRAT entre le code et l'image -- le port que
le client compose, et le serveur que l'image démarre. Aucun test unitaire ne
l'atteint.
"""

import re
from pathlib import Path

import yaml
from core.utils.local_models import GUARDRAIL_OLLAMA_MODEL, LLM_OLLAMA_MODEL

REPO_ROOT = Path(__file__).resolve().parents[2]
DOCKERFILE = (REPO_ROOT / "deploy" / "Dockerfile.llm").read_text(encoding="utf-8")
CLOUDBUILD = yaml.safe_load(
    (REPO_ROOT / "cloudbuild.yaml").read_text(encoding="utf-8-sig")
)


def test_image_installs_a_model_server():
    assert "ollama.com/install.sh" in DOCKERFILE


def test_the_models_the_code_asks_for_are_actually_in_the_image():
    baked = {
        m.group(1)
        for m in re.finditer(r"ARG (?:OLLAMA_MODEL|GUARDRAIL_MODEL)=(\S+)", DOCKERFILE)
    }
    assert baked, "les modèles doivent être bakés, pas pullés au cold start"
    assert (
        LLM_OLLAMA_MODEL in baked
    ), f"le code demande {LLM_OLLAMA_MODEL!r} mais l'image ne registre que {sorted(baked)}"
    assert GUARDRAIL_OLLAMA_MODEL in baked, (
        f"le guardrail demande {GUARDRAIL_OLLAMA_MODEL!r} mais l'image ne registre "
        f"que {sorted(baked)} -- son 400 ne se verrait que comme un repli silencieux"
    )


def test_ollama_is_recent_enough_to_load_the_qwen3_5_architecture():
    """Inverse du garde du brain, et c'est délibéré.

    L'ancien pin (<= 0.5) protégeait du driver 535, que Cloud Run ne sert plus :
    la plateforme est passée à 580.x (CUDA 13.0), vérifié en prod le 2026-08-25.
    Ce qui compte désormais est un PLANCHER : 0.5.13 est antérieur à
    l'architecture `qwen3_5` et ne sait pas charger qwen3.8 du tout.
    """
    pin = re.search(r"ARG OLLAMA_VERSION=(\S+)", DOCKERFILE)
    assert (
        pin
    ), "Ollama doit rester épinglé : une version flottante rend le build irreproductible"
    major, minor = (int(p) for p in pin.group(1).split(".")[:2])
    assert (major, minor) >= (0, 6), (
        f"Ollama {pin.group(1)} est antérieur à l'architecture qwen3_5 et ne peut "
        "pas charger qwen3.8:27b"
    )


def test_context_window_is_capped_to_fit_the_card():
    """Le KV de qwen3.8 coûte 256 KiB/token (64 couches x 4 têtes KV x head_dim 256
    x 2 x 2 octets). À 4096 il pèse 1.0 GiB ; à 32768 il pèserait 8 GiB et ferait
    déborder les 22.0 GiB de la L4. Ce n'est pas un réglage de confort."""
    assert "PARAMETER num_ctx 4096" in DOCKERFILE


def test_model_server_is_started_and_awaited_before_the_api():
    cmd = DOCKERFILE[DOCKERFILE.index("CMD [") :]
    assert "ollama serve" in cmd
    assert "/api/tags" in cmd
    assert cmd.index("ollama serve") < cmd.index("uvicorn")


def test_ollama_host_matches_the_port_the_engine_dials():
    assert "OLLAMA_HOST=127.0.0.1:11434" in DOCKERFILE


def test_models_are_baked_before_the_source_copy():
    """La couche de modèles est chère ; un changement de code ne doit pas l'invalider."""
    assert DOCKERFILE.index("ollama pull") < DOCKERFILE.index("COPY . .")


def test_cloudbuild_can_actually_build_the_image():
    assert int(CLOUDBUILD["timeout"].rstrip("s")) >= 1800
    assert int(CLOUDBUILD["options"]["diskSizeGb"]) >= 150


def test_cloudbuild_has_a_dedicated_llm_target():
    """Sans étape dédiée, `_BUILD_TARGET=llm` ne construit rien et le déploiement
    pousse silencieusement une image absente ou périmée."""
    step_ids = {s.get("id") for s in CLOUDBUILD["steps"]}
    assert "build-llm" in step_ids
    step = next(s for s in CLOUDBUILD["steps"] if s.get("id") == "build-llm")
    body = "\n".join(step["args"])
    assert "deploy/Dockerfile.llm" in body
    assert 'BUILD_TARGET}" = "llm"' in body
    assert 'BUILD_TARGET}" = "all"' not in body, (
        "l'image LLM pèse ~19 GB : la construire dans le target `all` ferait "
        "exploser tout build générique"
    )
