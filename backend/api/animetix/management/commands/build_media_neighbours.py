"""Écrit, sur chaque fiche, ses voisins dans l'espace vectoriel d'Animetix.

    python backend/api/manage.py build_media_neighbours [--media anime] [--k 6]

Étape B de la spec `docs/specs/2026-09-24-adsense-fiches-enrichies-design.md` :
« Proches selon Animetix », la seule section d'une fiche qui n'existe nulle part
ailleurs. Calculé ici une fois (CPU, quelques secondes par collection), stocké
dans `metadata.neighbours` = `[{id, media_type, title}]`, lu tel quel par l'API
de la fiche et par son pré-rendu. Jamais calculé à la requête (~800 ms).

Un vecteur sans fiche au catalogue est écarté AVANT le calcul, pour que chaque
fiche garde ses k voisins réels. Le reste de `metadata` n'est pas touché.
"""

import logging
import time

from core.domain.services.media_neighbours import NEIGHBOURS, nearest_neighbours
from django.core.management.base import BaseCommand
from django.db import close_old_connections, transaction

logger = logging.getLogger("animetix.media_neighbours")

SPACES = (("anime", "Anime", "anime_thematic"), ("manga", "Manga", "manga_thematic"))


def _vector_manager():
    from pipeline.vector_client import vector_manager  # noqa: E402

    return vector_manager


class Command(BaseCommand):
    help = "Calcule les voisins vectoriels de chaque œuvre et les écrit en base."

    def add_arguments(self, parser):
        parser.add_argument("--media", default=None, help="anime | manga")
        parser.add_argument("--k", type=int, default=NEIGHBOURS)

    def handle(self, *args, **options):
        from animetix.models import MediaItem

        manager = _vector_manager()
        for key, media_type, collection_name in SPACES:
            if options["media"] and options["media"] != key:
                continue
            started = time.monotonic()
            try:
                res = manager.get_collection(collection_name).get(
                    include=["embeddings", "metadatas"]
                )
            except Exception as exc:  # collection absente, base injoignable
                self.stderr.write(f"{collection_name} illisible ({exc}), sauté")
                continue

            items = {
                i.external_id: i
                for i in MediaItem.objects.filter(media_type=media_type).only(
                    "id", "external_id", "title", "metadata"
                )
            }
            ids, vectors, seen = [], [], set()
            for meta, vector in zip(
                res.get("metadatas") or [], res.get("embeddings") or [], strict=True
            ):
                ext = str((meta or {}).get("external_id") or "")
                if ext in items and ext not in seen:
                    seen.add(ext)
                    ids.append(ext)
                    vectors.append(vector)
            if len(ids) < 2:
                self.stderr.write(f"{collection_name} : {len(ids)} fiche(s), sauté")
                continue

            neighbours = nearest_neighbours(ids, vectors, k=options["k"])
            for ext, near in neighbours.items():
                item = items[ext]
                item.metadata = {
                    **(item.metadata or {}),
                    "neighbours": [
                        {"id": n, "media_type": media_type, "title": items[n].title}
                        for n in near
                    ],
                }

            # Vu en prod le 2026-09-21 (build_latent_space) : Neon ferme une
            # connexion restée muette pendant un calcul long.
            close_old_connections()
            with transaction.atomic():
                MediaItem.objects.bulk_update(
                    [items[e] for e in neighbours], ["metadata"], batch_size=500
                )
            self.stdout.write(
                f"{key} : {len(neighbours)} fiches, {options['k']} voisins, "
                f"{time.monotonic() - started:.0f} s"
            )
            self.stdout.flush()
