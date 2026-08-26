from django.db import models

from .catalog import MediaItem


class MangaSourceBinding(models.Model):
    """Une fiche manga, et les sources Suwayomi où l'œuvre a été trouvée.

    `source_name`, `extension_pkg` et `lang` sont DÉNORMALISÉS à dessein. La VM
    Suwayomi dort par défaut : si la fiche devait lui demander le nom et la
    langue de chaque source pour s'afficher, ouvrir une fiche réveillerait la
    machine — exactement le levier de coût que le réveil à la demande sert à
    éviter. Avec ces colonnes, la fiche rend « Mangakawaii (fr) — 308 chapitres »
    sans un seul appel à Suwayomi.
    """

    manga = models.ForeignKey(
        MediaItem,
        on_delete=models.CASCADE,
        related_name="source_bindings",
        limit_choices_to={"media_type": "Manga"},
    )
    source_id = models.CharField(max_length=64)
    suwayomi_manga_id = models.CharField(max_length=64)

    source_name = models.CharField(max_length=128)
    extension_pkg = models.CharField(max_length=200, db_index=True)
    lang = models.CharField(max_length=16)

    # Le titre TEL QU'IL APPARAÎT DANS LA SOURCE. Les sources renomment
    # beaucoup : une correspondance douteuse doit être visible AVANT le clic,
    # pas découverte en ouvrant un chapitre.
    matched_title = models.CharField(max_length=255)
    chapter_count = models.IntegerField(null=True, blank=True)

    is_active = models.BooleanField(default=False)
    discovered_at = models.DateTimeField(auto_now_add=True)
    last_synced_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        unique_together = ("manga", "source_id")
        constraints = [
            # La règle « une seule source active » vit dans la BASE. En code
            # applicatif, une seconde vue oublierait de la respecter et la
            # ChapterList servirait un mélange de deux sources.
            models.UniqueConstraint(
                fields=["manga"],
                condition=models.Q(is_active=True),
                name="one_active_binding_per_manga",
            )
        ]

    def __str__(self):
        return f"{self.manga.title} @ {self.source_name} ({self.lang})"


class MangaExtensionIcon(models.Model):
    """Le logo d'une extension Suwayomi, gardé chez nous.

    Suwayomi ne sert ses icônes que sur un chemin à lui
    (`/api/v1/extension/icon/<pkg>`) : les afficher en direct réveillerait la VM
    à CHAQUE ouverture de fiche — précisément le levier de coût que le réveil à
    la demande sert à éviter, et pour une image de 10 Ko.

    On les capture donc pendant la découverte, qui réveille déjà la machine
    légitimement, et on les sert ensuite depuis cette table. Une icône ne change
    qu'à une mise à jour d'extension : la garder est sans risque.
    """

    pkg = models.CharField(max_length=200, primary_key=True)
    content_type = models.CharField(max_length=64, default="image/png")
    data = models.BinaryField()
    fetched_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"icône {self.pkg} ({len(self.data)} octets)"
