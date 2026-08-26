from rest_framework import serializers

from ..models import MangaSourceBinding


class MangaSourceBindingSerializer(serializers.ModelSerializer):
    """Tout ce que la fiche affiche vient d'ici — et de nulle part ailleurs.

    Aucun champ n'exige d'appeler Suwayomi : c'est ce qui permet à la fiche de
    s'afficher machine éteinte.
    """

    class Meta:
        model = MangaSourceBinding
        fields = [
            "id",
            "source_id",
            "suwayomi_manga_id",
            "source_name",
            "extension_pkg",
            "lang",
            "matched_title",
            "chapter_count",
            "is_active",
            "last_synced_at",
        ]
