import logging
from typing import Any, Dict, Optional

from ..entities.personalization import ARCHETYPE_VISUAL_MAP, VisualConfig

logger = logging.getLogger("animetix.personalization.drift")

# Ce que vaut une mention selon sa source. Un souvenir sémantique pèse plus
# qu'une partie ou une fusion : c'est le seul signal qui vient d'une
# conversation, pas d'un réglage par défaut.
SOURCE_WEIGHTS = {"feedback": 1.0, "games": 1.0, "fusions": 1.0, "memories": 1.5}
SOURCES = tuple(SOURCE_WEIGHTS)


def score_of(counts: Dict[str, int]) -> float:
    """Le score d'un archétype à partir de ses mentions par source."""
    return sum(
        counts.get(source, 0) * weight for source, weight in SOURCE_WEIGHTS.items()
    )


class ArchetypeDriftService:
    def __init__(self, feedback_port, memory_service, repository):
        self.feedback_port = feedback_port
        self.memory_service = memory_service
        self.repository = repository

    def tally(self, user_id: int) -> Dict[str, Dict[str, int]]:
        """Combien de fois le nom de chaque archétype apparaît, par source.

        C'est tout ce que l'archétype « déduit » est : un comptage de mots
        (`shonen`, `cyberpunk`, `tsundere`…) dans le texte des retours
        positifs, la cible des parties, le style des fusions et les souvenirs.
        La page Votre aura montre ce comptage tel quel.
        """
        counts = {
            arch: {source: 0 for source in SOURCES} for arch in ARCHETYPE_VISUAL_MAP
        }
        if not user_id:
            return counts

        for fb in self.feedback_port.get_user_feedback(user_id):
            if not fb.get("is_positive"):
                continue
            context = (
                fb.get("input_context", "") + " " + fb.get("output_text", "")
            ).lower()
            for arch in counts:
                if arch in context:
                    counts[arch]["feedback"] += 1

        for session in self.repository.get_user_gameplay_history(user_id):
            target = session.get("target", "").lower()
            for arch in counts:
                if arch in target:
                    counts[arch]["games"] += 1

        for fusion in self.repository.get_user_creative_history(user_id):
            art_style = fusion.get("art_style", "").lower()
            for arch in counts:
                if arch in art_style:
                    counts[arch]["fusions"] += 1

        for summary in self.memory_service.get_user_memories(user_id):
            summary_low = summary.lower()
            for arch in counts:
                if arch in summary_low:
                    counts[arch]["memories"] += 1

        return counts

    def calculate_drift(
        self, user_id: int, user_settings: Optional[Dict[str, Any]] = None
    ) -> VisualConfig:
        # 0. Initial Default or Manual Mode
        user_settings = user_settings or {}
        mode = user_settings.get("mode", "auto")
        intensity_mult = user_settings.get("intensity_multiplier", 1.0)
        feature_toggles = user_settings.get(
            "features", {"aura": True, "font": True, "accent": True}
        )

        if mode == "manual":
            dominant = user_settings.get("manual_archetype", "shonen_hero")
            vibe = ARCHETYPE_VISUAL_MAP.get(dominant, {})
            return VisualConfig(
                archetype_id=dominant,
                primary_accent=(
                    vibe.get("primary_accent", "#FD7706")
                    if feature_toggles.get("accent", True)
                    else "#FD7706"
                ),
                aura_type=(
                    vibe.get("aura_type", "none")
                    if feature_toggles.get("aura", True)
                    else "none"
                ),
                aura_intensity=intensity_mult,
                font_vibe=(
                    vibe.get("font_vibe", "default")
                    if feature_toggles.get("font", True)
                    else "default"
                ),
            )

        # Default fallback if auto mode fails
        default_config = VisualConfig(
            archetype_id="default",
            primary_accent="#FD7706",
            aura_type="none",
            aura_intensity=0.0,
            font_vibe="default",
        )

        if not user_id:
            return default_config

        scores = {
            arch: score_of(counts) for arch, counts in self.tally(user_id).items()
        }

        # 5. Select dominant archetype
        total_score = sum(scores.values())
        if total_score == 0:
            return default_config

        dominant = max(scores, key=lambda a: scores[a])
        vibe = ARCHETYPE_VISUAL_MAP.get(dominant, {})

        # Normalize intensity (max 1.0) and apply multiplier
        intensity = min(
            1.0,
            (scores[dominant] / (total_score if total_score > 0 else 1))
            * intensity_mult,
        )

        return VisualConfig(
            archetype_id=dominant,
            primary_accent=(
                vibe.get("primary_accent", "#FD7706")
                if feature_toggles.get("accent", True)
                else "#FD7706"
            ),
            aura_type=(
                vibe.get("aura_type", "none")
                if feature_toggles.get("aura", True)
                else "none"
            ),
            aura_intensity=intensity,
            font_vibe=(
                vibe.get("font_vibe", "default")
                if feature_toggles.get("font", True)
                else "default"
            ),
        )
