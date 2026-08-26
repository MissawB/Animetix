"""La capture des logos d'extension, adossée à la découverte.

Suwayomi ne sert ses icônes que depuis lui-même. Les afficher en direct
réveillerait la VM à chaque ouverture de fiche, pour une image de 10 Ko — le
levier de coût exact que le réveil à la demande sert à éviter. On les capture
donc pendant la découverte, qui réveille déjà la machine, et on les sert ensuite
depuis notre base.
"""

import logging
from typing import Iterable, Set

logger = logging.getLogger("animetix.suwayomi")


class ExtensionIconService:

    def __init__(self, suwayomi_adapter):
        self.suwayomi_adapter = suwayomi_adapter

    def ensure(self, pkgs: Iterable[str]) -> Set[str]:
        """Capture les icônes MANQUANTES parmi `pkgs`. Rend celles ajoutées.

        Ne rafraîchit jamais une icône déjà connue : un logo ne bouge qu'à une
        mise à jour d'extension, et re-télécharger 29 images à chaque découverte
        rallongerait un geste déjà lent.

        Aucune exception ne remonte : perdre un logo ne doit jamais faire échouer
        la découverte qui l'accompagne.
        """
        # Import tardif : c'est la convention du dépôt pour un service de
        # domaine qui touche l'ORM (cf. source_activation_service).
        from animetix.models import SuwayomiExtension

        voulus = {p for p in pkgs if p}
        if not voulus:
            return set()

        deja = set(
            SuwayomiExtension.objects.filter(
                pkg__in=voulus, icon__isnull=False
            ).values_list("pkg", flat=True)
        )
        ajoutees: Set[str] = set()

        for pkg in sorted(voulus - deja):
            try:
                icone = self.suwayomi_adapter.get_extension_icon(pkg)
            except Exception:  # noqa: BLE001 - best effort, jamais bloquant
                logger.warning("Capture de l'icône %s impossible", pkg, exc_info=True)
                continue

            if not icone or not icone.get("data"):
                continue

            SuwayomiExtension.objects.update_or_create(
                pkg=pkg,
                defaults={
                    "icon_content_type": icone.get("content_type") or "image/png",
                    "icon": icone["data"],
                },
            )
            ajoutees.add(pkg)

        return ajoutees
