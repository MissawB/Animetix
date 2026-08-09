from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


class AkinetixQuestion(BaseModel):
    """Represents a question and its answer in the history."""

    q: str
    a: str


class AkinetixGameState(BaseModel):
    """
    Structured state for an Akinetix game session.
    Ensures type safety and validation across domain and adapters.
    """

    history: List[AkinetixQuestion] = Field(default_factory=list)
    current_q: Optional[str] = None
    current_attr: Optional[str] = None
    game_over: bool = False
    ai_guess: Optional[str] = None
    user_target_id: Optional[str] = None
    user_target_name: Optional[str] = None
    probs: List[float] = Field(default_factory=list)
    asked_attrs: List[str] = Field(default_factory=list)
    # Titres déjà proposés et refusés par le joueur. Une devinette fausse ne
    # finit plus la partie tant qu'il reste du budget : le titre est éliminé du
    # posterior et le questionnement reprend (cf. AkinetixEngine.reject_guess).
    rejected_guesses: List[str] = Field(default_factory=list)
    is_daily: bool = False
    # Progression 0..1 : à quel point l'IA est proche de deviner (confiance du
    # meilleur candidat, normalisée par le seuil de décision). 1.0 = sûre.
    confidence: float = 0.0

    def to_dict(self) -> Dict[str, Any]:
        """Legacy compatibility for dictionary-based ports."""
        return self.model_dump()
