"""
Single source of truth for the local (self-hosted) model ids used across
Animetix. Each role is env-overridable; centralizing here resolves the
divergent hardcoded defaults (LLM llama3 vs qwen3.5; text Qwen2.5-1.5B vs
Qwen3.5-4B). Pure module — only `os`.
"""

import os

# Must name a tag the LLM image actually registers with Ollama: Ollama 404s on
# an unknown tag, and downstream that reads as "the whole service is offline" --
# which is exactly how prod broke (`qwen3.5` asked for, `qwen3.5:9b` baked).
#
# Depuis l'extraction du LLM (2026-08-26), ce tag est baké par
# `deploy/Dockerfile.llm` et servi par `animetix-llm`, PAS par le brain : le
# brain n'embarque plus Ollama. Garde : tests/deploy/test_llm_model_tag_is_baked.py.
LLM_OLLAMA_MODEL = os.getenv("LLM_MODEL_NAME", "qwen3.8:27b")
# Modérateur du guardrail. Un rôle SÉPARÉ de LLM_OLLAMA_MODEL : la modération est
# une classification à sortie courte, pas de la synthèse, et la faire tourner sur
# le 27B coûterait deux appels au gros modèle par tour de chat. Depuis
# l'extraction du LLM (2026-08-26), le guardrail a déménagé avec le texte : ce
# tag doit nommer un modèle que `deploy/Dockerfile.llm` registre, pas le brain
# (qui n'embarque plus Ollama). Garde : tests/deploy/test_llm_model_tag_is_baked.py.
# EN PROD (décision du 2026-09-20, mesurée) : `GUARDRAIL_MODEL_NAME=otaku-qwen3.8:27b`
# sur le web, le brain et les jobs. Le 27B résident juge 4/4 entrées juste
# (10-11 s) ; le 7B ne tient jamais entier à côté de lui (4 Go libres → moitié
# CPU, 5-17 s, et le bail doit le décharger avant chaque retour du 27B) ; le
# 1.5B bloque tout (« auteur de One Piece » bloqué). Le défaut ci-dessous ne
# sert plus qu'au poste.
GUARDRAIL_OLLAMA_MODEL = os.getenv("GUARDRAIL_MODEL_NAME", "qwen2.5:1.5b-instruct")
LOCAL_TEXT_MODEL = os.getenv("LOCAL_MODEL_ID", "Qwen/Qwen3.5-9B")
DRAFT_TEXT_MODEL = os.getenv("DRAFT_MODEL_ID", "Qwen/Qwen2.5-0.5B-Instruct")
COMPACT_REASONING_MODEL = os.getenv("COMPACT_MODEL_ID", "WeiboAI/VibeThinker-3B")
LOCAL_DIFFUSION_MODEL_ID = os.getenv(
    "LOCAL_DIFFUSION_MODEL", "black-forest-labs/FLUX.1-schnell"
)
# Default multimodal VLM (image understanding) served by the local/brain stack.
LOCAL_VLM_MODEL = os.getenv("LOCAL_VLM_MODEL_ID", "Qwen/Qwen3-VL-30B-A3B-Instruct")
# Lighter VLM used for temporal/video analysis.
LOCAL_VIDEO_VLM_MODEL = os.getenv(
    "LOCAL_VIDEO_VLM_MODEL_ID", "Qwen/Qwen3-VL-8B-Instruct"
)
# Small student model for distillation and RL/DPO training runs.
SMALL_TRAINABLE_MODEL = os.getenv("SMALL_TRAINABLE_MODEL_ID", "Qwen/Qwen3-0.6B")
# Cross-encoder used by RerankComponent (revision pinned in model_registry).
RERANKER_MODEL = os.getenv("RERANKER_MODEL", "cross-encoder/ms-marco-MiniLM-L-12-v2")
# SentenceTransformer used by LocalTextAdapter.get_text_embedding.
LOCAL_EMBEDDING_MODEL = os.getenv("LOCAL_EMBEDDING_MODEL_ID", "all-MiniLM-L6-v2")
# Diffusion vidéo légère (image-to-video / frame prior), séparée du modèle
# image (LOCAL_DIFFUSION_MODEL_ID) : les deux peuvent devoir tenir en VRAM en
# même temps sur le L4 partagé.
LOCAL_VIDEO_DIFFUSION_MODEL = os.getenv(
    "LOCAL_VIDEO_DIFFUSION_MODEL", "stabilityai/sd-turbo"
)
# "nf4" active la quantification 4 bits de la diffusion au chargement (FLUX sur le L4).
DIFFUSION_QUANT = os.getenv("DIFFUSION_QUANT") or None

# Plafond de planification du bail VRAM : 24 Go de L4 moins activations et
# fragmentation. Un modèle qui pèse plus que déclaré échoue au chargement et
# la ligne se corrige à la mesure ; la table est la vérité, pas une estimation
# faite en vol.
GPU_PLANNING_CEILING_MB = 22_000

GPU_COSTS_MB: dict[str, int] = {
    # texte (Ollama, Q4_K_M, ctx 4096) — mesuré au préchauffage de l'image otaku,
    # confirmé par le journal du bail sur le L4 (2026-09-17) : 18 356 Mo rendus
    # par `unload_llm`, rechargé en ~25 s par Ollama depuis l'image.
    "otaku-qwen3.8:27b": 17_700,
    "qwen3.8:27b": 17_700,
    "qwen2.5:7b-instruct": 5_000,
    "qwen2.5:1.5b-instruct": 1_500,
    # VLM
    "Qwen/Qwen2.5-VL-7B-Instruct": 16_000,
    "Qwen/Qwen2-VL-2B-Instruct": 4_500,
    "Qwen/Qwen3-VL-8B-Instruct": 17_000,
    "Qwen/Qwen3-VL-30B-A3B-Instruct": 60_000,
    # VLM image (chargés en dur par vlm_mixin) : description + détecteur
    # partagent la clé `vlm`, le bail réserve leur somme.
    "HuggingFaceTB/SmolVLM-Instruct": 5_000,
    "google/owlv2-base-patch16-ensemble": 700,
    # diffusion
    "black-forest-labs/FLUX.1-schnell": 34_000,
    # nf4 : ≈ 4 536 Mo au repos sur le L4 (2026-09-17, journal du bail, offload
    # CPU) ; 12 000 couvre le calcul en bf16 et reste la réservation.
    "black-forest-labs/FLUX.1-schnell@nf4": 12_000,
    # Essai comparatif du 2026-09-21 (bf16 + offload CPU : un composant à la
    # fois en VRAM ; pics à 1024² à mesurer sur le L4).
    "black-forest-labs/FLUX.2-klein-4B": 14_000,
    "Tongyi-MAI/Z-Image-Turbo": 16_000,
    "stabilityai/sdxl-turbo": 7_000,
    "stabilityai/sd-turbo": 2_500,
    # petits
    "tts_models/multilingual/multi-dataset/xtts_v2": 2_000,
    "cvssp/audioldm-s-full-v2": 1_300,
    "kyutai/stt-1b-en_fr-trfs": 2_500,
    "microsoft/trocr-base-handwritten": 1_300,
    # Mesuré sur le L4 (2026-09-17, journal du bail) : 468 Mo rendus à
    # l'éviction, pas 100 -- activations et cache CUDA compris.
    "LiheYoung/depth-anything-small-hf": 500,
    # CLIP / ColPali / reranker — ids lus dans clip_vision.py et
    # rerank_component.py (le reranker est la constante RERANKER_MODEL
    # ci-dessus).
    "clip-ViT-B-32": 600,
    "vidore/colpali-v1.2": 6_000,
    RERANKER_MODEL: 500,
}


def gpu_cost_mb(model_id: str, quant: str | None = None) -> int:
    """Coût VRAM déclaré d'un modèle, variante quantifiée d'abord."""
    for key in ((f"{model_id}@{quant}",) if quant else ()) + (model_id,):
        if key in GPU_COSTS_MB:
            return GPU_COSTS_MB[key]
    raise KeyError(
        f"{model_id!r} n'a pas de coût VRAM : ajouter une ligne à GPU_COSTS_MB "
        "(core/utils/local_models.py) avant de le charger."
    )
