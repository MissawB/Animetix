import logging
from typing import Any, Dict, List, Optional

logger = logging.getLogger("animetix.persistence.safety")
from animetix.models import AISafetyEvent  # noqa: E402
from core.ports.safety_port import SafetyPort  # noqa: E402
from django.contrib.auth.models import User  # noqa: E402


class DjangoSafetyAdapter(SafetyPort):
    def log_safety_event(
        self,
        event_type: str,
        action_taken: str,
        detected_categories: Optional[List[str]] = None,
        input_text: str = "",
        output_text: str = "",
        reasoning: str = "",
        user_id: Optional[int] = None,
        shadow: bool = False,
    ) -> Any:

        user = None
        if user_id:
            try:
                user = User.objects.get(id=user_id)
            except User.DoesNotExist:
                logger.debug(f"Safety event for non-existent user_id: {user_id}")

        return AISafetyEvent.objects.create(
            user=user,
            event_type=event_type,
            action=action_taken,
            detected_categories=detected_categories or [],
            input_text=input_text,
            output_text=output_text,
            reasoning=reasoning,
            shadow=shadow,
        )

    def get_safety_stats(self) -> Dict[str, Any]:
        """Statistiques de ce que la modération a APPLIQUÉ.

        Les lignes d'ombre sont exclues de bout en bout — total, blocages et
        distribution des catégories. Elles décrivent ce qu'un contrôle AURAIT
        fait ; les mêler à l'application rendrait le chiffre faux exactement
        quand on s'en sert, puisque le mode ombre est la première étape du
        déploiement d'un nouvel étage et produit alors l'essentiel du volume.
        Elles restent comptées à part, sous ``shadow_count``.
        """
        enforced = AISafetyEvent.objects.filter(shadow=False)

        total_blocked = enforced.filter(action__in=["block", "rewrite"]).count()
        total_events = enforced.count()
        shadow_qs = AISafetyEvent.objects.filter(shadow=True)
        shadow_count = shadow_qs.count()
        # Depuis le 2026-09-19 l'ombre échantillonne aussi les bandes non
        # bloquantes ; `would_block=1` dans `reasoning` marque celles qui
        # auraient été bloquées. Le ratio est la seule mesure de faux positifs
        # disponible avant d'armer l'étage — sans dénominateur, dix jours
        # d'ombre n'avaient rien dit.
        shadow_would_block = shadow_qs.filter(
            reasoning__contains="would_block=1"
        ).count()

        # Categories distribution
        categories: Dict[str, int] = {}
        for event in enforced:
            for cat in event.detected_categories:
                categories[cat] = categories.get(cat, 0) + 1

        return {
            "total_violations": total_events,
            "blocked_count": total_blocked,
            "shadow_count": shadow_count,
            "shadow_would_block": shadow_would_block,
            "shadow_would_block_ratio": (
                round(shadow_would_block / shadow_count, 4) if shadow_count else None
            ),
            "safety_health_score": round(
                (1 - (total_blocked / max(1, total_events / 100))) * 100, 1
            ),  # Simulated formula
            "category_distribution": categories,
        }

    def get_recent_events(self, limit: int = 50) -> List[Dict[str, Any]]:
        events = AISafetyEvent.objects.all().order_by("-created_at")[:limit]
        return [
            {
                "id": e.id,
                "timestamp": e.created_at.isoformat(),
                "event_type": e.event_type,
                "action": e.action,
                "shadow": e.shadow,
                "categories": e.detected_categories,
                "input_snippet": (
                    e.input_text[:100] + "..."
                    if len(e.input_text) > 100
                    else e.input_text
                ),
                "reasoning": e.reasoning,
            }
            for e in events
        ]
