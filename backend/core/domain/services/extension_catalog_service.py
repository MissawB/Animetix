"""Le miroir local du catalogue Suwayomi.

Interroger Suwayomi réveille la VM. Or l'explorateur, la boîte de migration et
le bouton « Chercher où lire » demandent tous la même liste de 106 sources —
une liste qui ne change qu'à une installation d'extension. Ce service la
capture une fois et la sert ensuite depuis la base.

Il ne rafraîchit JAMAIS de lui-même : c'est l'appelant qui décide de payer un
réveil, jamais un affichage.
"""

import logging
from typing import Any, Dict, List, Optional

logger = logging.getLogger("animetix.suwayomi.catalog")


class CatalogueVideError(RuntimeError):
    """Suwayomi n'a rendu aucune source.

    `get_sources` avale les erreurs de requête et rend une liste vide : un
    serveur joignable mais EN ERREUR (mot de passe tourné, démarrage en cours,
    dérive de schéma) ne se distingue pas de « zéro extension installée ».
    Écraser le miroir sur ce silence effacerait un catalogue entier et ferait
    disparaître toutes les sources de l'explorateur.
    """


class ExtensionCatalogService:
    def __init__(self, suwayomi_adapter: Any) -> None:
        self.suwayomi_adapter = suwayomi_adapter

    def refresh(self) -> Dict[str, Any]:
        """Rejoue le catalogue depuis Suwayomi. RÉVEILLE la machine.

        Rend `{extensions, sources, retirees}` — les compteurs de ce qui a été
        écrit et de ce qui a disparu de l'amont.
        """
        from animetix.models import SuwayomiExtension, SuwayomiSource

        sources = self.suwayomi_adapter.get_sources() or []
        if not sources:
            raise CatalogueVideError(
                "Suwayomi n'a rendu aucune source : miroir laissé intact."
            )

        # Les extensions d'abord : les sources s'y rattachent.
        #
        # UNIQUEMENT les installées. `get_extensions` rend tout le dépôt —
        # mesuré : 1376 entrées pour 28 installées. Les écrire toutes, une par
        # une vers une base distante, prenait plus de dix minutes et se faisait
        # tuer en chemin ; et « les extensions téléchargées » sont justement les
        # 28, pas le catalogue de ce qu'on pourrait installer.
        extensions = [
            e
            for e in (self.suwayomi_adapter.get_extensions() or [])
            if e.get("isInstalled")
        ]
        vues_ext = set()
        for brut in extensions:
            pkg = brut.get("pkgName")
            if not pkg:
                continue
            # `icon` n'est PAS touchée : elle est capturée à part, et un
            # rafraîchissement de métadonnées ne doit pas l'effacer.
            SuwayomiExtension.objects.update_or_create(
                pkg=pkg,
                defaults={
                    "name": brut.get("name") or "",
                    "version": brut.get("versionName") or "",
                    "lang": brut.get("lang") or "",
                    "is_installed": bool(brut.get("isInstalled")),
                    "is_nsfw": bool(brut.get("isNsfw")),
                    "is_obsolete": bool(brut.get("isObsolete")),
                    "has_update": bool(brut.get("hasUpdate")),
                },
            )
            vues_ext.add(pkg)

        vues_src = set()
        for brut in sources:
            source_id = brut.get("id")
            if not source_id:
                continue
            pkg = brut.get("pkg")
            # Une source dont l'extension n'a pas été rendue garde son arête à
            # `None` plutôt que de disparaître : elle formera sa propre entrée.
            extension = None
            if pkg:
                extension, _ = SuwayomiExtension.objects.get_or_create(pkg=pkg)
            SuwayomiSource.objects.update_or_create(
                source_id=str(source_id),
                defaults={
                    "extension": extension,
                    "name": brut.get("name") or "",
                    "lang": brut.get("lang") or "",
                },
            )
            vues_src.add(str(source_id))

        # Ce que l'amont ne porte plus. Sûr parce qu'on sait la réponse NON
        # vide : le garde ci-dessus a déjà écarté le cas du silence.
        retirees, _ = SuwayomiSource.objects.exclude(source_id__in=vues_src).delete()

        logger.info(
            "Catalogue rafraîchi : %d extensions, %d sources, %d retirées.",
            len(vues_ext),
            len(vues_src),
            retirees,
        )
        return {
            "extensions": len(vues_ext),
            "sources": len(vues_src),
            "retirees": retirees,
        }

    @staticmethod
    def sources() -> List[Dict[str, Any]]:
        """Les sources du miroir, au format EXACT de la route historique.

        Le contrat de `/explore/suwayomi/sources/` est plat (`id, name, lang,
        pkg`) et quatre écrans en dépendent : le miroir ne le change pas, il en
        change seulement la provenance.
        """
        from animetix.models import SuwayomiSource

        return [
            {
                "id": s.source_id,
                "name": s.name,
                "lang": s.lang,
                "pkg": s.extension_id,
            }
            for s in SuwayomiSource.objects.select_related("extension").all()
        ]

    @staticmethod
    def last_synced() -> Optional[Any]:
        """Date du miroir, ou `None` s'il est vide.

        C'est elle qui distingue « le cache dit zéro » de « la machine dit
        zéro » : sans elle, un miroir jamais rempli se lit comme un Suwayomi
        sans extension.
        """
        from animetix.models import SuwayomiSource

        derniere = SuwayomiSource.objects.order_by("-synced_at").first()
        return derniere.synced_at if derniere else None
