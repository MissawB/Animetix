from typing import Any, Dict, List, Optional, Tuple

from core.ports.manga_category_repository_port import MangaCategoryRepositoryPort


class DjangoMangaCategoryRepositoryAdapter(MangaCategoryRepositoryPort):
    """Implémentation Django ORM de :class:`MangaCategoryRepositoryPort`."""

    def list_categories(self, user: Any) -> List[Dict[str, Any]]:
        from animetix.models import MangaCategory
        from django.db.models import Count

        rows = (
            MangaCategory.objects.filter(user=user)
            .annotate(favorites_total=Count("favorites", distinct=True))
            .order_by("position", "name")
        )
        return [
            {
                "id": row.id,
                "name": row.name,
                "position": row.position,
                "manga_count": row.favorites_total,
            }
            for row in rows
        ]

    def get_category(self, user: Any, category_id: int) -> Optional[Any]:
        from animetix.models import MangaCategory

        try:
            return MangaCategory.objects.get(user=user, pk=category_id)
        except MangaCategory.DoesNotExist:
            return None

    def create_category(self, user: Any, name: str, position: int) -> Any:
        from animetix.models import MangaCategory

        return MangaCategory.objects.create(user=user, name=name, position=position)

    def rename_category(self, category: Any, name: str) -> Any:
        category.name = name
        category.save(update_fields=["name"])
        return category

    def delete_category(self, category: Any) -> None:
        # La suppression du M2M ne touche pas les FavoriteManga : ils basculent
        # simplement dans « Sans catégorie ».
        category.delete()

    def name_exists(
        self, user: Any, name: str, exclude_id: Optional[int] = None
    ) -> bool:
        from animetix.models import MangaCategory

        qs = MangaCategory.objects.filter(user=user, name=name)
        if exclude_id is not None:
            qs = qs.exclude(pk=exclude_id)
        return qs.exists()

    def max_position(self, user: Any) -> int:
        from animetix.models import MangaCategory
        from django.db.models import Max

        highest = MangaCategory.objects.filter(user=user).aggregate(Max("position"))
        return highest["position__max"] if highest["position__max"] is not None else -1

    def set_positions(self, user: Any, ordered_ids: List[int]) -> None:
        from animetix.models import MangaCategory

        by_id = {
            category.id: category
            for category in MangaCategory.objects.filter(user=user, pk__in=ordered_ids)
        }
        to_update = []
        for position, category_id in enumerate(ordered_ids):
            category = by_id.get(category_id)
            if category is None:
                continue
            category.position = position
            to_update.append(category)
        MangaCategory.objects.bulk_update(to_update, ["position"])

    def get_manga(self, media_id: str) -> Optional[Any]:
        from animetix.models import MediaItem

        try:
            return MediaItem.objects.get(external_id=media_id, media_type="Manga")
        except MediaItem.DoesNotExist:
            return None

    def get_or_create_favorite(self, user: Any, manga: Any) -> Tuple[Any, bool]:
        from animetix.models import FavoriteManga

        return FavoriteManga.objects.get_or_create(user=user, manga=manga)

    def get_favorite(self, user: Any, manga: Any) -> Optional[Any]:
        from animetix.models import FavoriteManga

        return FavoriteManga.objects.filter(user=user, manga=manga).first()

    def set_favorite_categories(self, favorite: Any, categories: List[Any]) -> None:
        favorite.categories.set(categories)

    def get_favorite_categories(self, favorite: Any) -> List[Any]:
        return list(favorite.categories.order_by("position", "name"))
