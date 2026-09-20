"""
Single source of truth for the Berrix (Bx) economy.

Pure-Python (no Django) so it stays a domain service like pricing_service.py.
Config is read once at import via os.getenv with literal defaults; override per
environment without code changes.

Margin model: 1 Bx is backed by its net selling value (BX_PRICE_USD_NET). A
feature may only cost as much real compute as (1 - TARGET_MARGIN) of the Bx
value the user spends on it — that residual is the treasury cushion.
"""

import math
import os


def _f(name: str, default: float) -> float:
    return float(os.getenv(name, str(default)))


def _i(name: str, default: int) -> int:
    return int(os.getenv(name, str(default)))


# --- Anchors (env-overridable) ---
BX_PRICE_USD_NET = _f(
    "BERRIX_BX_PRICE_USD_NET", 0.00043
)  # net $ per Bx sold (pack price after fees)
TARGET_MARGIN = _f("BERRIX_TARGET_MARGIN", 0.10)  # cushion, mid of 5-15%
AD_REVENUE_USD = _f("BERRIX_AD_REVENUE_USD", 0.02)  # net $ per rewarded ad
MINING_REWARD_BX = _i(
    "BERRIX_MINING_REWARD_BX", 10
)  # loss-leader (no real revenue), capped
# Delai minimal entre deux credits `daily_grant` pour un meme compte. Le type de
# transaction porte ce nom depuis l'origine, mais rien ne le faisait respecter :
# l'endpoint creditait 1000 Bx a chaque POST, sans lire la date du dernier
# credit. Les throttles DRF par defaut (user 1000/day) sont partages entre
# toutes les vues et n'ont jamais ete concus comme une limite economique.
DAILY_GRANT_COOLDOWN_HOURS = _i("BERRIX_DAILY_GRANT_COOLDOWN_HOURS", 24)
DAILY_GRANT_BX = _i("BERRIX_DAILY_GRANT_BX", 1000)


def bx_cost_for_usd(usd_compute: float) -> int:
    """Minimum Bx price for a feature costing `usd_compute`, guaranteeing the margin."""
    denom = BX_PRICE_USD_NET * (1 - TARGET_MARGIN)
    return max(1, math.ceil(usd_compute / denom))


def ad_reward_bx() -> int:
    """Bx granted per rewarded ad, so the ad keeps the margin on the Bx it funds."""
    return math.floor(AD_REVENUE_USD * (1 - TARGET_MARGIN) / BX_PRICE_USD_NET)


# ---------------------------------------------------------------------------
# Feature cost table
# ---------------------------------------------------------------------------
# FEATURE_COMPUTE_USD: real-compute cost (USD) per feature invocation.
#   Labs (2026-09-20) : MESURÉ en prod, brain chaud, secondes × 0,00018 $/s — le L4
#   de Cloud Run est facturé à l'instance (~0,65 $/h d'après la facture d'août),
#   du démarrage à l'extinction ~15 min après le dernier appel. Un réveil (≈ 1 min 30
#   + 15 min d'inactivité ≈ 0,18 $ ≈ 470 Bx au plancher) n'est facturable à aucun
#   appel : le ×2 des prix des labs en amortit une partie, le reste est de l'hébergement.
#   Les autres lignes sont des estimations d'avant les mesures.
# FEATURE_BX_COSTS:    how many Bx we actually charge — always >= bx_cost_for_usd(usd),
#                      so the margin floor is guaranteed on every call.
#
# To add a feature: set its USD anchor here; the charged Bx is computed automatically.
# To add a premium: set a higher value in FEATURE_BX_COSTS than the floor requires.
# ---------------------------------------------------------------------------

FEATURE_COMPUTE_USD: dict[str, float] = {
    "companion": 0.002,
    "agentic_rag": 0.002,
    "knowledge_graph": 0.001,
    "video_rag": 0.002,  # vector/RAG search over indexed video embeddings
    "vn_script": 0.02,
    "creative_fusion": 0.03,
    "singularity_basic": 0.0011,  # 1-6 s (compiler, quantum, synaptique)
    "singularity_mid": 0.0076,  # 42 s (swarm)
    "multiverse_synth": 0.0580,  # 322 s, mesure du 19/09
    "manga_voice": 0.0151,  # 84 s : lecture + 27B + XTTS
    "style_transfer": 0.0918,  # 510 s : sdxl-turbo depuis gcsfuse, mesure du 19/09
    "voice_ingest": 0.005,
    "soundscape": 0.0106,  # 59 s : VLM vidéo + VLM image + 27B + AudioLDM
    "speech_to_speech": 0.0091,  # 50 s : STT + 27B + XTTS
    "s2s_live": 0.004,  # Gemini Multimodal Live streaming session (flat, per-session)
    "manga_clean": 0.0011,  # 6 s
    "manga_translate": 0.0110,  # 61 s : OCR + 27B + réécriture
    "voice_clone": 0.0006,  # 3 s
    "depth_estimation": 0.0006,  # 3 s
    "image_to_3d": 0.0002,  # 1 s, profondeur chaude
    "cinematic_3d": 0.0014,  # 8 s : profondeur + nuage de points
    "vision_clip": 0.002,  # single CLIP forward pass
    "sketchix_score": 0.002,  # single CCIP forward pass (drawing embedding)
    "paradox": 0.003,  # one LLM reasoning + scenario generation
    "vs_battle": 0.004,  # battle reasoning generation
    "akinetix_rl": 0.004,  # RL agent rollout
    # GPU-backed SSE streams (per generation)
    "emoji_stream": 0.002,  # emoji hint generation
    "animinator": 0.002,  # oracle Q&A turn
    "tree_of_thoughts": 0.0266,  # 148 s : 2×2, deux appels en parallèle
    # GPU-backed cognition labs
    "neural_diagnostics": 0.0005,  # 3 s
    "ai_debate": 0.0589,  # 327 s : ~6 tours du 27B
    "cove_oracle": 0.0050,  # 28 s
    "counterfactual": 0.0118,  # 65 s
}

FEATURE_BX_COSTS: dict[str, int] = {
    # Chatbot / RAG / companion — floor is 5 Bx; bumped to 6 to stay above floor at all envs
    "agentic_rag": 6,
    "companion": 6,
    # Graph & speech quick ops
    "knowledge_graph": 10,
    "speech_to_speech": 50,
    "video_rag": 6,  # RAG/vector search over indexed video embeddings
    "s2s_live": 12,  # Gemini Multimodal Live session (flat per-session charge)
    # Labs (grille du 2026-09-20 : 2× le plancher mesuré, 10 Bx minimum)
    "depth_estimation": 10,
    "singularity_basic": 10,
    "manga_clean": 10,
    "manga_translate": 60,
    "voice_ingest": 30,
    # creative_fusion bumped to 78 (brand premium above floor 50)
    "creative_fusion": 78,
    "soundscape": 60,
    "singularity_mid": 40,
    "vn_script": 100,
    "multiverse_synth": 300,
    "voice_clone": 10,
    "image_to_3d": 10,
    "manga_voice": 80,
    "style_transfer": 500,
    "cinematic_3d": 10,
    "vision_clip": 6,
    "sketchix_score": 6,
    "paradox": 8,
    "vs_battle": 12,
    "akinetix_rl": 12,
    # GPU-backed SSE streams
    "emoji_stream": 6,
    "animinator": 6,
    "tree_of_thoughts": 150,
    "neural_diagnostics": 10,
    "ai_debate": 300,
    "cove_oracle": 30,
    "counterfactual": 60,
}
