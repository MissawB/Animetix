from abc import ABC, abstractmethod
from datetime import datetime
from typing import Optional


class UsagePort(ABC):
    @abstractmethod
    def log_usage(
        self,
        engine: str,
        input_tokens: int = 0,
        output_tokens: int = 0,
        units: int = 0,
        user_id: Optional[int] = None,
        allocated_budget: int = 0,
    ):
        """Logs AI usage (tokens or units)."""
        pass

    @abstractmethod
    def get_total_cost(self, since: Optional[datetime] = None) -> float:
        """Returns the total estimated cost of LLM usage."""
        pass

    @abstractmethod
    def check_quota(self, user_id: int, tier: str) -> bool:
        """Returns True if user is within their quota."""
        pass

    def get_usage_summary(self, user_id: int, tier: str, days: int = 7) -> dict:
        """Ce qu'un membre consomme : le jour en cours contre les limites de son
        palier, et un point par jour sur `days` jours (zéros compris).

        Forme (celle de `AIUsageData` côté front) :
        ``{"tier", "limits": {"daily_tokens", "daily_requests"},
        "usage_today": {"tokens", "requests", "estimated_cost_usd",
        "tokens_percent", "requests_percent"},
        "history": [{"date", "tokens", "requests"}, ...]}``.

        Non abstraite : seul l'adaptateur Django la porte ; les fausses
        implémentations des tests n'ont pas à la connaître.
        """
        raise NotImplementedError
