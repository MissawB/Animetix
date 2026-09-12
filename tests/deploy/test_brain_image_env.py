"""L'image du L4 en temps partage (spec 2026-09-12) doit nommer, par env, les
memes modeles que le bail VRAM du moteur sait couter -- sinon le premier
chargement d'un gros echoue avec un `KeyError` que rien avant le deploiement
n'aurait vu venir. Ce fichier lit les DEFAUTS COMMITES (Dockerfile.brain-otaku,
deployments.yaml) sans rien deployer, puis verifie leur coherence avec
`GPU_COSTS_MB` via `gpu_cost_mb` -- meme esprit que test_llm_model_tag_is_baked.py :
un ARG/ENV declare n'est pas une garantie, il faut le confronter a la table.
"""

from pathlib import Path

import yaml
from core.utils.local_models import gpu_cost_mb

REPO_ROOT = Path(__file__).resolve().parents[2]
DOCKERFILE = REPO_ROOT / "deploy" / "Dockerfile.brain-otaku"
DEPLOYMENTS = REPO_ROOT / "deploy" / "deployments.yaml"

DOCKERFILE_TEXT = DOCKERFILE.read_text(encoding="utf-8")

# (cle ENV, valeur attendue, cle de coherence a quantifier via DIFFUSION_QUANT)
#
# Seul `flux` lit DIFFUSION_QUANT : `_capability_costs()` (unified_inference_
# adapter.py) appelle `gpu_cost_mb(..., quant=DIFFUSION_QUANT)` pour `flux`
# mais `gpu_cost_mb(LOCAL_VIDEO_DIFFUSION_MODEL)` SANS quant pour
# `sdxl_turbo` -- le moteur ne quantifie jamais le pipeline video. Un `True`
# ici pour LOCAL_VIDEO_DIFFUSION_MODEL ferait mentir la garde par rapport au
# cout que le moteur calcule reellement.
EXPECTED_MODEL_ENV = {
    "LOCAL_VLM_MODEL_ID": ("Qwen/Qwen2.5-VL-7B-Instruct", False),
    "LOCAL_VIDEO_VLM_MODEL_ID": ("Qwen/Qwen2.5-VL-7B-Instruct", False),
    "LOCAL_DIFFUSION_MODEL": ("black-forest-labs/FLUX.1-schnell", True),
    "LOCAL_VIDEO_DIFFUSION_MODEL": ("stabilityai/sdxl-turbo", False),
}


def test_dockerfile_names_the_five_l4_env_vars():
    """Sans ces cinq `ENV`, l'image retombe sur les defauts de
    `local_models.py` (Qwen3-VL-30B, sd-turbo, pas de quantification nf4) --
    des modeles differents de ceux que la spec 2026-09-12 nomme pour le
    temps-partage du L4."""
    for key, (value, _) in EXPECTED_MODEL_ENV.items():
        assert f"ENV {key}={value}" in DOCKERFILE_TEXT, (
            f"ENV {key}={value} absent de Dockerfile.brain-otaku : l'image "
            "servirait les defauts de local_models.py, pas les modeles "
            "voulus pour le bail VRAM du L4."
        )
    assert "ENV DIFFUSION_QUANT=nf4" in DOCKERFILE_TEXT, (
        "sans DIFFUSION_QUANT=nf4, FLUX charge en bf16 (34 000 Mo) et ne tient "
        "plus a cote du 27B resident (17 700 Mo) sous le plafond de "
        "planification (22 000 Mo)."
    )


def test_deployments_yaml_asks_for_32gib_and_8_vcpu():
    """8 vCPU / 32 Gio : la quantification nf4 de FLUX fait transiter les
    shards bf16 par la RAM avant de descendre en VRAM, et Cloud Run impose 8
    vCPU pour obtenir 32 Gio avec un L4 attache."""
    brain_config = yaml.safe_load(DEPLOYMENTS.read_text(encoding="utf-8"))[
        "gcp_services"
    ]["brain"]
    assert brain_config["cpu"] == 8
    assert brain_config["memory"] == "32Gi"


def test_every_l4_model_named_by_the_image_has_a_declared_vram_cost():
    """GARDE DE COHERENCE. Un modele nomme par l'image mais absent de
    `GPU_COSTS_MB` ne casse pas au build -- il casse au premier chargement en
    prod, avec le GPU deja reveille. `gpu_cost_mb` leve un `KeyError` dans ce
    cas precis ; ce test l'appelle pour de vrai plutot que de lire la table a
    la main, pour rester vrai si la table change de forme.

    Le quantifieur applique ici MIROITE `_capability_costs()` : seul `flux`
    (LOCAL_DIFFUSION_MODEL) y passe `quant=DIFFUSION_QUANT` ; `sdxl_turbo`
    (LOCAL_VIDEO_DIFFUSION_MODEL) y est lu SANS quant -- le moteur ne
    quantifie jamais le pipeline video. Appeler `gpu_cost_mb` avec
    `quant="nf4"` pour ce dernier testerait un cout que le moteur ne calcule
    jamais."""
    for key, (value, quantized) in EXPECTED_MODEL_ENV.items():
        quant = "nf4" if quantized else None
        cost = gpu_cost_mb(value, quant=quant)
        assert cost > 0, f"{key}={value} (quant={quant!r}) : cout VRAM non positif"
