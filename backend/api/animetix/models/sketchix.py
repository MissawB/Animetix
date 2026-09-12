from typing import Iterable

from django.db import models
from django.db.models import QuerySet


class SketchixSubject(models.Model):
    """Sujets de Sketchix hors catalogue.

    En v2 seulement des cases de manga MangaZero, images sur le storage par
    défaut — bucket privé en prod, URL signée via `image.url`.
    """

    kind = models.CharField(max_length=16, db_index=True)  # "manga"
    title = models.CharField(max_length=255)
    series_slug = models.CharField(max_length=128)
    external_id = models.CharField(max_length=64)
    image = models.ImageField(upload_to="sketchix/manga/")
    caption = models.TextField(blank=True, default="")
    rank = models.IntegerField(db_index=True)
    source_ref = models.CharField(max_length=255, unique=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.kind}:{self.title} (#{self.rank})"

    @classmethod
    def pool(
        cls, kind: str, limit: int, exclude_titles: Iterable[str]
    ) -> "QuerySet[SketchixSubject]":
        return (
            cls.objects.filter(kind=kind)
            .exclude(title__in=list(exclude_titles))
            .order_by("rank")[:limit]
        )
