from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


class AkinetixQuestion(BaseModel):
    """Represents a question and its answer in the history."""

    q: str
    a: str
    # Attribut technique derrière la question (``genre:Action``, ``studio:MAPPA``…).
    # Le texte seul ne permet pas de retrouver l'espace de noms, or c'est LUI qui
    # décide si le joueur pouvait raisonnablement répondre : tout ce qu'on sait
    # aujourd'hui du taux d'ignorance vient d'une grille simulée, faute de trace.
    # Optionnel : les parties d'avant le 2026-08-09 n'en portent pas.
    attr: Optional[str] = None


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
    # L'univers de la partie (« Anime », « Manga », « Character ») : il décide
    # quels traits fins s'appliquent et comment ils se posent. « Anime » pour
    # une partie commencée avant ce champ.
    media_type: str = "Anime"
    # Progression 0..1 : à quel point l'IA est proche de deviner (confiance du
    # meilleur candidat, normalisée par le seuil de décision). 1.0 = sûre.
    confidence: float = 0.0
    # Budget de questions de CETTE partie, figé au démarrage d'après la taille
    # du vivier servi (cf. `akinetix.budget.max_steps_for`). Il valait 25 pour
    # toutes les difficultés, ce qui était sous le minimum théorique aux plus
    # hautes : à 2000 œuvres et 20 % d'ignorance il en faut 25,8, et le mode
    # était ingagnable en moyenne. Le défaut reste 25 pour que les parties
    # ouvertes avant ce changement finissent sous leur règle d'origine.
    max_steps: int = 25

    def to_dict(self) -> Dict[str, Any]:
        """Legacy compatibility for dictionary-based ports."""
        return self.model_dump()
