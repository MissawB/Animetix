"""Le catalogue Suwayomi, garde chez nous.

Suwayomi est la seule autorite sur ce qu'il a installe, mais l'interroger
reveille la VM. Or l'explorateur, la boite de migration et le bouton « Chercher
ou lire » demandent tous la liste des 106 sources : ouvrir une de ces pages
allumait donc une machine pour une liste qui ne bouge qu'a une installation
d'extension.

On en garde un miroir : les extensions installees, les sources qu'elles
portent, et le logo de chacune. `synced_at` date le miroir — c'est lui qui
distingue « le cache dit zero » de « la machine dit zero ».
"""

from django.db import models


class SuwayomiExtension(models.Model):
    """Une extension installee, et tout ce qui lui est rattache.

    L'icone vit ICI plutot que dans sa propre table : elle appartient a
    l'extension, elle est capturee au meme moment, et la separer obligeait a
    tenir deux miroirs qui pouvaient diverger.
    """

    pkg = models.CharField(max_length=200, primary_key=True)
    name = models.CharField(max_length=200, blank=True)
    version = models.CharField(max_length=64, blank=True)
    lang = models.CharField(max_length=32, blank=True)

    is_installed = models.BooleanField(default=True)
    is_nsfw = models.BooleanField(default=False)
    is_obsolete = models.BooleanField(default=False)
    has_update = models.BooleanField(default=False)

    # Octets bruts plutot qu'une URL : celle de Suwayomi pointe sur Suwayomi,
    # donc l'afficher reveillerait la machine — ce que ce cache existe pour
    # eviter.
    icon = models.BinaryField(null=True, blank=True)
    icon_content_type = models.CharField(max_length=64, default="image/png")

    synced_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["name", "pkg"]

    def __str__(self):
        return f"{self.name or self.pkg} ({self.lang})"


class SuwayomiSource(models.Model):
    """Une source servie par une extension.

    Une meme extension en porte souvent plusieurs : MangaDex seul en expose 61,
    une par langue. C'est cette arete extension -> sources qui permet au client
    de n'en sonder qu'une par extension au lieu des 106.
    """

    source_id = models.CharField(max_length=64, primary_key=True)
    # `null` autorise : Suwayomi ne rattache pas toujours une source a une
    # extension (schema derive, source locale). Elle reste dans le miroir et
    # formera sa propre entree, plutot que de disparaitre.
    extension = models.ForeignKey(
        SuwayomiExtension,
        null=True,
        blank=True,
        on_delete=models.CASCADE,
        related_name="sources",
    )
    name = models.CharField(max_length=200)
    lang = models.CharField(max_length=32, db_index=True)
    synced_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["name", "lang"]

    def __str__(self):
        return f"{self.name} [{self.lang}]"
