"""Construit l'index textuel d'un type de media (ou de tous) depuis MediaItem.

Pendant de `build_visual_index`, pour les collections que la similarite et la
recommandation textuelles interrogent (`anime_thematic`, `character_vibe`...).
Mesure le 2026-09-07 : elles n'avaient jamais existe en prod.

La source est la BASE, pas les fichiers JSON : c'est elle qui sert le catalogue,
donc elle seule porte les identifiants que quelqu'un interrogera. L'encodeur est
CELUI DU LECTEUR (meme classe, meme `resolve_text_embedding_model_id()`), sur
CPU : ~45 000 fiches en prod, pas de GPU.

Reprenable : on saute ce qui est deja DANS la collection, cle par cle. Une
ecriture qui echoue leve (CommandError) : mieux vaut s'arreter -- la reprise ne
coutera que ce qui reste -- qu'annoncer en vert des vecteurs qui n'existent pas.
"""

import logging

from core.domain.services.text_index import TEXT_COLLECTIONS, TextIndexService
from django.core.management.base import BaseCommand, CommandError

from animetix.models import MediaItem, VectorRecord

logger = logging.getLogger("animetix.text_index")

BATCH = 256


def _embedding_fn():
    """La fonction d'embedding du lecteur, pas une autre : meme espace."""
    from adapters.persistence.pgvector_repository_adapter import (  # noqa: E402
        LocalSentenceTransformerEmbeddingFunction,
    )
    from core.utils.model_registry import resolve_text_embedding_model_id  # noqa: E402

    return LocalSentenceTransformerEmbeddingFunction(
        model_name=resolve_text_embedding_model_id()
    )


def _repository():
    from animetix.containers import get_container  # noqa: E402

    return get_container().persistence.repository()


class Command(BaseCommand):
    help = (
        "Construit l'index textuel (une collection par type de media) depuis MediaItem."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--target",
            required=True,
            choices=["all", *TEXT_COLLECTIONS.keys()],
        )
        parser.add_argument("--limit", type=int, default=None)
        parser.add_argument("--batch-size", type=int, default=BATCH)

    def handle(self, *args, **options):
        targets = (
            list(TEXT_COLLECTIONS.keys())
            if options["target"] == "all"
            else [options["target"]]
        )
        service = TextIndexService(
            repository=_repository(), embedding_fn=_embedding_fn()
        )
        grand_written = 0
        for media_type in targets:
            written, skipped = self._index_type(
                service, media_type, options["limit"], options["batch_size"]
            )
            grand_written += written
            self.stdout.write(
                f"{media_type}: {written} indexes, {skipped} sans texte, "
                f"collection {TEXT_COLLECTIONS[media_type]}"
            )
        self.stdout.write(
            self.style.SUCCESS(f"Total : {grand_written} vecteurs ecrits.")
        )

    def _index_type(self, service, media_type, limit, batch_size):
        collection = TEXT_COLLECTIONS[media_type]
        existing = set(
            VectorRecord.objects.filter(collection_name=collection).values_list(
                "item_id", flat=True
            )
        )
        queryset = (
            MediaItem.objects.filter(media_type=media_type)
            .exclude(external_id__in=existing)
            .order_by("pk")
        )
        if limit is not None:
            queryset = queryset[:limit]

        written = skipped = 0
        batch = []
        for item in queryset.iterator(chunk_size=batch_size):
            batch.append(item)
            if len(batch) >= batch_size:
                report = self._write(service, media_type, batch)
                written += report.written
                skipped += report.skipped
                self.stdout.write(f"  {media_type}: {written} indexes...")
                batch = []
        if batch:
            report = self._write(service, media_type, batch)
            written += report.written
            skipped += report.skipped
        return written, skipped

    @staticmethod
    def _write(service, media_type, batch):
        """Le seul endroit qui ecrit. Un echec s'arrete ici, il ne se deguise
        pas en succes."""
        try:
            return service.index(media_type, batch)
        except Exception as e:
            raise CommandError(
                f"Ecriture du lot echouee pour {media_type} ({len(batch)} fiches, "
                f"le lot entier a ete annule) : {e}. Rien n'a ete annonce comme "
                "ecrit. Relancer la commande : elle reprendra ou elle s'est arretee."
            ) from e
