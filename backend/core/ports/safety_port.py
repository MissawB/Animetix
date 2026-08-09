from abc import ABC, abstractmethod
from typing import Any, Dict, List, Optional


class SafetyPort(ABC):
    @abstractmethod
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
        """Journalise un événement de sécurité.

        ``shadow`` distingue l'OBSERVATION de l'APPLICATION : un contrôle en
        mode ombre journalise ce qu'il aurait fait sans rien décider. Le défaut
        ``False`` décrit une action réellement appliquée, pour qu'un appelant
        qui ignore ce paramètre ne fasse pas disparaître ses blocages des
        statistiques.
        """

    @abstractmethod
    def get_safety_stats(self) -> Dict[str, Any]:
        pass

    @abstractmethod
    def get_recent_events(self, limit: int = 50) -> List[Dict[str, Any]]:
        pass
