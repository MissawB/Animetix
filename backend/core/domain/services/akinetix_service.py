import logging
from typing import Dict, List, Optional, Tuple

import numpy as np
from core.ports.game_state_port import GameStatePort

from ..entities.akinetix import AkinetixGameState, AkinetixQuestion
from .akinetix_engine import AkinetixEngine
from .catalog_service import CatalogService

logger = logging.getLogger("animetix.akinetix")


class AkinetixService:
    """
    Service de domaine orchestrant le jeu Akinetix.
    Utilise désormais AkinetixEngine pour la logique algorithmique.
    Supports local state for backward compatibility with ClassicalAkinetixService.
    """

    def __init__(
        self,
        catalog_service: CatalogService,
        engine: Optional[AkinetixEngine] = None,
        catalog_db: Optional[List[Dict]] = None,
        probs: Optional[List[float]] = None,
        asked_attributes: Optional[List[str]] = None,
    ):
        self.catalog_service = catalog_service
        self.engine = engine or AkinetixEngine(catalog_service)

        # Local state compatibility for legacy callers / tests
        self.catalog_db = catalog_db
        if self.catalog_db is not None:
            fine_attrs = self.catalog_service.get_akinetix_attributes()
            self.items, self.attributes = self.engine._prepare_classical_data(
                self.catalog_db, fine_attrs
            )
            self.n_items = len(self.items)
            if probs is not None and len(probs) == self.n_items:
                self.probs = np.array(probs)
            else:
                self.probs = (
                    np.full(self.n_items, 1.0 / self.n_items)
                    if self.n_items > 0
                    else np.array([])
                )
            self.asked_attributes = set(asked_attributes) if asked_attributes else set()

    def update_probabilities(self, attribute: str, answer: str):
        if self.catalog_db is None:
            raise ValueError("Stateful operation requires catalog_db")
        fine_attrs = self.catalog_service.get_akinetix_attributes()
        mapped_answer = answer.lower()
        self.probs = self.engine._update_classical_probs(
            self.items, self.probs, attribute, mapped_answer, fine_attrs
        )
        self.asked_attributes.add(attribute)

    def propose_next_question(self) -> Optional[str]:
        if self.catalog_db is None:
            raise ValueError("Stateful operation requires catalog_db")
        fine_attrs = self.catalog_service.get_akinetix_attributes()
        return self.engine._propose_classical_question(
            self.items, self.attributes, self.probs, self.asked_attributes, fine_attrs
        )

    def get_best_guess(self) -> Tuple[str, float]:
        if self.catalog_db is None:
            raise ValueError("Stateful operation requires catalog_db")
        return self.engine._get_classical_best_guess(self.items, self.probs)

    def get_probabilities(self) -> Dict[str, float]:
        if self.catalog_db is None:
            raise ValueError("Stateful operation requires catalog_db")
        return {
            (item.get("title") or item.get("name", "Inconnu")): prob
            # `probs` est recalé sur `items` à la construction (len == n_items)
            # et `_update_classical_probs` préserve la longueur : un écart ici
            # est un bug, pas un cas à tronquer en silence.
            for item, prob in zip(self.items, self.probs, strict=True)
        }

    def format_question(self, attribute: str, media_type: str = "Anime") -> str:
        # `_question_for` et non `formatter.format` : le formateur rend `None`
        # pour ce qu'il ne sait pas dire en francais, et cette methode promet un
        # `str`. Elle laissait donc fuir un `None` vers l'appelant -- la seule
        # des trois variantes du depot a le faire, les deux autres passent deja
        # par le repli (`_rl_format_question`, `_format_question`).
        return self.engine._question_for(attribute, media_type)

    def start_new_game(
        self,
        catalog_db: List[Dict],
        mode: str = "classical",
        media_type: str = "Anime",
    ) -> AkinetixGameState:
        """Initialise une nouvelle partie et retourne l'état initial.

        `media_type` : l'univers (« Anime », « Manga », « Character »), qui
        décide des traits fins et de leur formulation."""
        return self.engine.start_game(catalog_db, mode=mode, media_type=media_type)

    def process_answer(
        self,
        catalog_db: List[Dict],
        state: AkinetixGameState,
        raw_answer: str,
        mode: str = "classical",
    ) -> AkinetixGameState:
        """
        Traite une réponse utilisateur, met à jour l'état et décide de la suite.
        """
        return self.engine.process_answer(catalog_db, state, raw_answer, mode=mode)

    def reject_guess(
        self, catalog_db: List[Dict], state: AkinetixGameState
    ) -> AkinetixGameState:
        """Le joueur refuse la proposition : elimine le titre et reprend s'il
        reste du budget (cf. AkinetixEngine.reject_guess)."""
        return self.engine.reject_guess(catalog_db, state)

    def get_state(self, port: GameStatePort) -> AkinetixGameState:
        """Charge l'état spécifique à Akinetix depuis le port."""
        history_raw = port.get("akinetix_history", [])
        history = [
            AkinetixQuestion(**q) if isinstance(q, dict) else q for q in history_raw
        ]

        return AkinetixGameState(
            history=history,
            current_q=port.get("akinetix_current_q"),
            current_attr=port.get("akinetix_current_attr"),
            game_over=port.get("akinetix_game_over", False),
            ai_guess=port.get("akinetix_ai_guess"),
            user_target_id=port.get("akinetix_user_target_id"),
            user_target_name=port.get("akinetix_user_target_name"),
            probs=port.get("akinetix_probs", []),
            asked_attrs=port.get("akinetix_asked_attrs", []),
            rejected_guesses=port.get("akinetix_rejected_guesses", []),
            is_daily=port.get("is_daily", False),
            # Posé par la vue de démarrage (`port.set("media_type", ...)`) :
            # sans lui, une partie Personnages redevenait « Anime » au 2e tour.
            media_type=port.get("media_type", "Anime"),
        )

    def save_state(self, port: GameStatePort, state: AkinetixGameState) -> None:
        """Sauvegarde l'état spécifique à Akinetix dans le port."""
        port.update(
            {
                "akinetix_history": [q.model_dump() for q in state.history],
                "akinetix_current_q": state.current_q,
                "akinetix_current_attr": state.current_attr,
                "akinetix_game_over": state.game_over,
                "akinetix_ai_guess": state.ai_guess,
                "akinetix_user_target_id": state.user_target_id,
                "akinetix_user_target_name": state.user_target_name,
                "akinetix_probs": state.probs,
                "akinetix_asked_attrs": state.asked_attrs,
                "akinetix_rejected_guesses": state.rejected_guesses,
                "is_daily": state.is_daily,
            }
        )

    def reset_state(self, port: GameStatePort) -> None:
        """Réinitialise l'état Akinetix dans le port."""
        port.update(
            {
                "akinetix_history": [],
                "akinetix_current_q": None,
                "akinetix_current_attr": None,
                "akinetix_game_over": False,
                "akinetix_ai_guess": None,
                "akinetix_user_target_id": None,
                "akinetix_user_target_name": None,
                "akinetix_probs": [],
                "akinetix_asked_attrs": [],
                "akinetix_rejected_guesses": [],
                "is_daily": False,
            }
        )
