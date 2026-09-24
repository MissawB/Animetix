import logging
import re

from core.domain.services.llm_service import LLMService
from core.domain.services.prompt_manager import PromptManager

logger = logging.getLogger("animetix.rag.scout")

# Le seuil n'a pas changé (50) ; ce qu'il mesure, si : du texte PORTEUR, hors
# titres, séparateurs, décoration et écho de la requête. Un en-tête markdown de
# 104 caractères n'est pas un contexte.
MIN_SUBSTANCE_CHARS = 50
_HEADING = re.compile(r"^\s*(#{1,6}\s|[-*_]{3,}\s*$)")
_DECORATION = re.compile(r"[*_`>#\-—▸\s]+")


class ScoutAgent:
    """
    Agent SOTA 2026 responsable de la distillation du contexte.
    Transforme les résultats bruts en un 'Chemin de Vérité' (Truth Path) cohérent.
    """

    def __init__(
        self, llm_service: LLMService, prompt_manager: PromptManager, neo4j_manager=None
    ):
        self.llm_service = llm_service
        self.prompt_manager = prompt_manager
        self.neo4j_manager = neo4j_manager

    @staticmethod
    def _substance(text: str, query: str) -> int:
        """Nombre de caractères porteurs d'information : on retire les titres
        markdown, les séparateurs, la décoration, et l'écho de la requête (le
        modèle recopie souvent la question sous un titre « Requête analysée »)."""
        query_words = {w for w in _DECORATION.split(query.lower()) if w}
        kept = 0
        for line in text.splitlines():
            if not line.strip() or _HEADING.match(line):
                continue
            words = [w for w in _DECORATION.split(line.lower()) if w]
            if words and all(w in query_words for w in words):
                continue  # la requête, recopiée
            kept += len(line.strip())
        return kept

    def find_truth_path(self, query: str, plan, raw_context: str) -> str:
        """Filtre le bruit et extrait les faits essentiels du contexte brut."""
        logger.info("📡 Scout: Distilling raw context into a Truth Path...")

        try:
            # Si le contexte est trop petit, pas besoin de distiller
            if len(raw_context) < 500:
                return raw_context

            prompt, sys = self.prompt_manager.get_prompt(
                "scout_distiller", query=query, context=raw_context
            )

            # On utilise un modèle léger (SLM) pour cette tâche de filtrage
            truth_path = self.llm_service.generate(prompt, sys, use_slm=True)

            # Mesuré en prod le 2026-09-24 : sur une question d'analyse, la
            # génération du brain s'est arrêtée après son en-tête markdown —
            # 104 caractères pour 7 438 de contexte, et 1 337 à l'essai
            # suivant (la coupe est intermittente, elle vient du brain, rien
            # ne tronque côté web). Les 104 passaient le seuil de 50, le
            # Synthétiseur recevait un titre sans aucun fait et répondait au
            # visiteur que le contexte était vide — facturé. Ce n'est pas la
            # longueur qui compte, c'est la substance.
            substance = self._substance(truth_path or "", query)
            if not truth_path or substance < MIN_SUBSTANCE_CHARS:
                logger.warning(
                    "Scout: distillation sans substance (%d caractères dont %d "
                    "porteurs) — retour au contexte brut",
                    len(truth_path or ""),
                    substance,
                )
                return raw_context[:2000]  # Fallback sémantique

            return truth_path
        except Exception as e:
            logger.error(
                f"❌ Scout Distillation failed: {e}. Falling back to raw context."
            )
            return raw_context[:3000]  # Fallback de secours
