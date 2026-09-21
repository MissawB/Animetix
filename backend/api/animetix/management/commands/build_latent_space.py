"""Projette les espaces vectoriels en 3D et les écrit en base.

Le tableau de bord `/lab/latent/` lit `LatentSpacePoint` en premier
(`load_latent_space`), puis retombe sur des artefacts JSON que le job mlops en
pause ne produit plus. Cette commande remplit la table : aucune image à
reconstruire, le résultat est visible à la requête suivante.

    python backend/api/manage.py build_latent_space [--media anime] [--vibe visual]

CPU seulement (t-SNE + k-means sur les vecteurs déjà stockés). Un espace trop
petit est sauté, les autres sont écrits ; une collection illisible est
journalisée et sautée de même. La table des espaces vit dans
`core.domain.services.latent_space.LATENT_SPACES`.
"""

import logging
import time

from core.domain.services.latent_space import LATENT_SPACES, project_points
from django.core.management.base import BaseCommand
from django.db import close_old_connections

logger = logging.getLogger("animetix.latent_space")


def _vector_manager():
    from pipeline.vector_client import vector_manager  # noqa: E402

    return vector_manager


def _repository():
    from animetix.containers import get_container  # noqa: E402

    return get_container().persistence.repository()


class Command(BaseCommand):
    help = "Projette les espaces vectoriels en 3D (t-SNE) et écrit LatentSpacePoint."

    def add_arguments(self, parser):
        parser.add_argument("--media", default=None, help="anime | manga | character")
        parser.add_argument("--vibe", default=None, help="thematic | visual")
        parser.add_argument("--clusters", type=int, default=12)
        parser.add_argument("--seed", type=int, default=42)

    def handle(self, *args, **options):
        manager = _vector_manager()
        repository = _repository()
        wanted = [
            s
            for s in LATENT_SPACES
            if (options["media"] is None or s.media_type == options["media"])
            and (options["vibe"] is None or s.vibe_type == options["vibe"])
        ]
        if not wanted:
            self.stderr.write("aucun espace ne correspond à ces filtres")
            return

        for space in wanted:
            started = time.monotonic()
            label = f"{space.media_type}/{space.vibe_type}"
            try:
                collection = manager.get_collection(space.collection)
                res = collection.get(
                    include=["embeddings", "metadatas", "documents"],
                    where=dict(space.where) if space.where else None,
                )
            except Exception as exc:  # collection absente, base injoignable
                self.stderr.write(
                    f"{label} : lecture de `{space.collection}` impossible "
                    f"({exc}), sauté"
                )
                continue
            embeddings = res.get("embeddings") or []
            metadatas = res.get("metadatas") or []
            documents = res.get("documents") or None
            try:
                points = project_points(
                    embeddings,
                    metadatas,
                    n_clusters=options["clusters"],
                    seed=options["seed"],
                    documents=documents,
                )
            except ValueError as exc:
                self.stderr.write(f"{label} : {exc} (`{space.collection}`), sauté")
                continue
            # Vu en prod le 2026-09-21 : la connexion Neon, muette pendant la
            # projection, était fermée côté serveur quand l'écriture arrivait
            # (« SSL connection has been closed unexpectedly »). Une commande
            # n'a pas de frontière de requête où Django vérifie ses
            # connexions : on le fait ici, avant chaque écriture.
            close_old_connections()
            count = repository.sync_latent_space(
                space.media_type, space.vibe_type, points
            )
            self.stdout.write(
                f"{label} : {count} points depuis `{space.collection}` "
                f"en {time.monotonic() - started:.0f} s"
            )
            self.stdout.flush()  # Cloud Logging lit au fil de l'eau, pas à la fin
