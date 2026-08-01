import logging
from typing import Any, Dict, List, Optional

from core.ports.manga_category_repository_port import MangaCategoryRepositoryPort

logger = logging.getLogger("animetix.library")

NAME_MAX_LENGTH = 50


class CategoryError(Exception):
    """Entrée invalide : nom vide, trop long, déjà pris, ou identifiant étranger."""


class MangaCategoryService:
    """Catégories de bibliothèque, second axe indépendant du statut.

    Le statut reste automatique et mono-valué ; ces catégories sont libres,
    multiples, et n'altèrent jamais l'appartenance à la bibliothèque — sauf
    l'ajout implicite au moment de catégoriser une œuvre non suivie.
    """

    def __init__(self, repository: MangaCategoryRepositoryPort):
        self.repo = repository

    def list_categories(self, user: Any) -> List[Dict[str, Any]]:
        return self.repo.list_categories(user)

    def create(self, user: Any, name: str) -> Dict[str, Any]:
        clean = self._clean_name(user, name)
        category = self.repo.create_category(
            user, clean, self.repo.max_position(user) + 1
        )
        return self._as_dict(category, 0)

    def rename(
        self, user: Any, category_id: int, name: str
    ) -> Optional[Dict[str, Any]]:
        category = self.repo.get_category(user, category_id)
        if category is None:
            return None
        clean = self._clean_name(user, name, exclude_id=category_id)
        self.repo.rename_category(category, clean)
        return self._find_in_listing(user, category_id)

    def delete(self, user: Any, category_id: int) -> bool:
        category = self.repo.get_category(user, category_id)
        if category is None:
            return False
        self.repo.delete_category(category)
        return True

    def reorder(self, user: Any, ordered_ids: List[int]) -> List[Dict[str, Any]]:
        for category_id in ordered_ids:
            if self.repo.get_category(user, category_id) is None:
                raise CategoryError("Une catégorie de cette liste n'existe pas.")
        self.repo.set_positions(user, ordered_ids)
        return self.repo.list_categories(user)

    def list_categories_for_manga(
        self, user: Any, media_id: str
    ) -> Optional[Dict[str, Any]]:
        manga = self.repo.get_manga(media_id)
        if manga is None:
            return None
        favorite = self.repo.get_favorite(user, manga)
        if favorite is None:
            # Pas encore suivie : aucune catégorie, et l'appelant doit pouvoir
            # prévenir que valider l'ajoutera à la bibliothèque.
            return {"categories": [], "in_library": False}
        return {
            "categories": [
                self._as_dict(category, None)
                for category in self.repo.get_favorite_categories(favorite)
            ],
            "in_library": True,
        }

    def set_categories_for_manga(
        self, user: Any, media_id: str, category_ids: List[int]
    ) -> Optional[Dict[str, Any]]:
        manga = self.repo.get_manga(media_id)
        if manga is None:
            return None

        categories = []
        for category_id in category_ids:
            category = self.repo.get_category(user, category_id)
            if category is None:
                raise CategoryError("Une catégorie de cette liste n'existe pas.")
            categories.append(category)

        if not categories and self.repo.get_favorite(user, manga) is None:
            # L'ajout à la bibliothèque est la conséquence d'une catégorisation,
            # jamais un effet de bord d'une sélection vide sur une œuvre pas
            # encore suivie.
            return {"categories": [], "added_to_library": False}

        # Catégoriser une œuvre non suivie l'ajoute à la bibliothèque ; retirer
        # sa dernière catégorie ne l'en retire jamais.
        favorite, created = self.repo.get_or_create_favorite(user, manga)
        self.repo.set_favorite_categories(favorite, categories)
        return {
            "categories": [
                self._as_dict(category, None)
                for category in self.repo.get_favorite_categories(favorite)
            ],
            "added_to_library": created,
        }

    def _clean_name(
        self, user: Any, name: str, exclude_id: Optional[int] = None
    ) -> str:
        clean = (name or "").strip()
        if not clean:
            raise CategoryError("Le nom ne peut pas être vide.")
        if len(clean) > NAME_MAX_LENGTH:
            raise CategoryError(
                f"Le nom ne peut pas dépasser {NAME_MAX_LENGTH} caractères."
            )
        if self.repo.name_exists(user, clean, exclude_id=exclude_id):
            raise CategoryError("Une catégorie porte déjà ce nom.")
        return clean

    def _as_dict(self, category: Any, manga_count: Optional[int]) -> Dict[str, Any]:
        return {
            "id": category.id,
            "name": category.name,
            "position": category.position,
            "manga_count": manga_count,
        }

    def _find_in_listing(self, user: Any, category_id: int) -> Optional[Dict[str, Any]]:
        for row in self.repo.list_categories(user):
            if row["id"] == category_id:
                return row
        return None
