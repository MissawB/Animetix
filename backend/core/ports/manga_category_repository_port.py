from abc import ABC, abstractmethod
from typing import Any, Dict, List, Optional, Tuple


class MangaCategoryRepositoryPort(ABC):
    """Persistance des catégories de bibliothèque (garde l'ORM hors du domaine).

    L'absence est signalée par ``None`` ; aucune exception ORM ne remonte.
    """

    @abstractmethod
    def list_categories(self, user: Any) -> List[Dict[str, Any]]:
        """Catégories de l'utilisateur avec leur nombre d'œuvres, dans l'ordre."""

    @abstractmethod
    def get_category(self, user: Any, category_id: int) -> Optional[Any]:
        """Une catégorie de CET utilisateur, ou ``None``."""

    @abstractmethod
    def create_category(self, user: Any, name: str, position: int) -> Any:
        """Crée la catégorie et la renvoie."""

    @abstractmethod
    def rename_category(self, category: Any, name: str) -> Any:
        """Renomme et renvoie la catégorie."""

    @abstractmethod
    def delete_category(self, category: Any) -> None:
        """Supprime la catégorie sans toucher aux favoris qu'elle contenait."""

    @abstractmethod
    def name_exists(
        self, user: Any, name: str, exclude_id: Optional[int] = None
    ) -> bool:
        """Si l'utilisateur a déjà une catégorie de ce nom."""

    @abstractmethod
    def max_position(self, user: Any) -> int:
        """Position la plus élevée, ou ``-1`` si l'utilisateur n'a aucune catégorie."""

    @abstractmethod
    def set_positions(self, user: Any, ordered_ids: List[int]) -> None:
        """Réécrit les positions dans l'ordre donné."""

    @abstractmethod
    def get_manga(self, media_id: str) -> Optional[Any]:
        """Le MediaItem Manga, ou ``None`` s'il n'est pas au catalogue."""

    @abstractmethod
    def get_or_create_favorite(self, user: Any, manga: Any) -> Tuple[Any, bool]:
        """Entrée de bibliothèque ; renvoie ``(favorite, created)``."""

    @abstractmethod
    def get_favorite(self, user: Any, manga: Any) -> Optional[Any]:
        """Entrée de bibliothèque existante, ou ``None``."""

    @abstractmethod
    def set_favorite_categories(self, favorite: Any, categories: List[Any]) -> None:
        """Remplace l'ensemble des catégories de ce favori."""

    @abstractmethod
    def get_favorite_categories(self, favorite: Any) -> List[Any]:
        """Catégories de ce favori, dans l'ordre."""
