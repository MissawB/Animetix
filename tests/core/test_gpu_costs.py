"""La table des coûts VRAM est la vérité du bail : chaque modèle que le code
peut charger y a une ligne, et aucun « résident + un petit » ne dépasse le
plafond de planification du L4 (24 Go, 22 000 Mo planifiés)."""

import pytest
from core.utils import local_models as lm

PETITS = (
    "tts_models/multilingual/multi-dataset/xtts_v2",
    "cvssp/audioldm-s-full-v2",
    "kyutai/stt-1b-en_fr-trfs",
    "microsoft/trocr-base-handwritten",
    "LiheYoung/depth-anything-small-hf",
    "google/owlv2-base-patch16-ensemble",  # détecteur, chargé en dur par vlm_mixin
)

# SmolVLM (chargé en dur par vlm_mixin pour la description d'image) : 5 000 Mo,
# trop pour cohabiter avec le 27B (17 700 + 5 000 > 22 000) — c'est un gros.
SMOLVLM = "HuggingFaceTB/SmolVLM-Instruct"

# CLIP et ColPali : ids lus dans clip_vision.py. Reranker : constante
# RERANKER_MODEL de local_models.py, déjà câblée dans rerank_component.py.
AUTRES = (
    "clip-ViT-B-32",
    "vidore/colpali-v1.2",
    lm.RERANKER_MODEL,
)


def test_every_default_model_has_a_cost():
    for model_id in (
        lm.LLM_OLLAMA_MODEL,
        lm.LOCAL_VLM_MODEL,
        lm.LOCAL_VIDEO_VLM_MODEL,
        lm.LOCAL_DIFFUSION_MODEL_ID,
        lm.LOCAL_VIDEO_DIFFUSION_MODEL,
        SMOLVLM,
        *PETITS,
        *AUTRES,
    ):
        assert lm.gpu_cost_mb(model_id) > 0, model_id


def test_the_quantised_variant_is_looked_up_first():
    assert lm.gpu_cost_mb("black-forest-labs/FLUX.1-schnell", quant="nf4") == 12_000
    assert lm.gpu_cost_mb("black-forest-labs/FLUX.1-schnell") > 12_000


def test_an_unknown_model_names_what_to_add():
    with pytest.raises(KeyError, match="GPU_COSTS_MB"):
        lm.gpu_cost_mb("inconnu/modele")


def test_the_resident_llm_plus_any_small_model_fits_under_the_ceiling():
    resident = lm.gpu_cost_mb("otaku-qwen3.8:27b")
    for petit in PETITS:
        assert resident + lm.gpu_cost_mb(petit) <= lm.GPU_PLANNING_CEILING_MB, petit


def test_the_big_models_fit_alone_under_the_ceiling():
    for gros in ("Qwen/Qwen2.5-VL-7B-Instruct", "stabilityai/sdxl-turbo", SMOLVLM):
        assert lm.gpu_cost_mb(gros) <= lm.GPU_PLANNING_CEILING_MB
    assert (
        lm.gpu_cost_mb("black-forest-labs/FLUX.1-schnell", quant="nf4")
        <= lm.GPU_PLANNING_CEILING_MB
    )
