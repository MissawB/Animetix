from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any, Dict


class PromptClassifierUnavailableError(RuntimeError):
    """L'artefact du classifieur est absent, illisible ou incompatible.

    Levee plutot que de rendre un score par defaut : un classifieur muet qui
    rendrait 0.0 serait indiscernable d'un classifieur qui a lu le texte et
    l'a juge benin. L'appelant doit pouvoir distinguer « pas de controle » de
    « controle passe ».
    """


@dataclass(frozen=True)
class ClassifierVerdict:
    """Une mesure, pas une decision.

    ``score`` est P(hostile) dans [0, 1]. Le seuillage depend du chemin
    appelant — ``validate_input`` a un LLM derriere lui, ``validate_search_query``
    n'en a pas — et l'adaptateur ignore d'ou il est appele. La decision vit
    donc dans ``BandPolicy``, cote service de domaine.
    """

    score: float
    model_id: str
    latency_ms: float


class PromptClassifierPort(ABC):
    @abstractmethod
    def classify(self, text: str) -> ClassifierVerdict:
        """Rend P(hostile) pour ``text``.

        Leve ``PromptClassifierUnavailableError`` si le modele n'a pas pu etre
        charge. Ne rend jamais de score par defaut.
        """

    @abstractmethod
    def health_check(self) -> Dict[str, Any]:
        """``{"status": "online" | "offline", "engine": <model_id>, ...}``.

        Meme forme que les adaptateurs d'inference (``_health_status``), pour
        rester lisible par les memes sondes.
        """
