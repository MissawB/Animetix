"""Détection des œuvres orphelines et migration vers une autre source.

Une œuvre manga importée depuis Suwayomi porte son origine dans son
`external_id` (`suwayomi:<sourceId>:<mangaId>`). Si l'extension source est
désinstallée côté Suwayomi, l'œuvre reste en bibliothèque mais n'a plus rien
qui la serve : c'est une œuvre « orpheline ». Ce module ne fait QUE détecter
cet état — la migration proprement dite (Task 4) s'appuie sur
`_split_external_id`, réutilisée ici.
"""

import logging

from adapters.persistence.suwayomi_adapter import (
    SuwayomiQueryFailed,
    SuwayomiUnavailableError,
)
from rest_framework import permissions, status
from rest_framework.response import Response
from rest_framework.views import APIView

from ...containers import Container

logger = logging.getLogger(__name__)


def _split_external_id(external_id):
    """`suwayomi:<sourceId>:<mangaId>` -> `(sourceId, mangaId)`, sinon
    `(None, None)`. Une œuvre sans ce préfixe n'a pas de source à quitter."""
    if not isinstance(external_id, str) or not external_id.startswith("suwayomi:"):
        return None, None
    parts = external_id.split(":")
    if len(parts) < 3 or not parts[1] or not parts[2]:
        return None, None
    return parts[1], parts[2]


def _sources():
    """Indirection remplacée par les tests : ne pas inliner l'appel à
    l'adaptateur, exactement comme `_suwayomi_identities` dans
    `library_backup.py` (le conteneur d'injection est global au processus)."""
    return Container.persistence.suwayomi_adapter().get_sources()


def _probe(suwayomi_manga_id):
    """Indirection remplacée par les tests."""
    return Container.persistence.suwayomi_adapter().probe_manga_chapters(
        suwayomi_manga_id
    )


class LibraryOrphansView(APIView):
    """Les œuvres de la bibliothèque dont la source n'est plus installée."""

    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        from animetix.models import FavoriteManga

        try:
            installed = {str(s.get("id")) for s in _sources()}
        except SuwayomiUnavailableError:
            # Serveur éteint : `get_sources` rendrait une liste vide, et TOUTE
            # la bibliothèque paraîtrait orpheline. C'est le mensonge le plus
            # coûteux que cette fonctionnalité puisse produire — il pousserait
            # l'utilisateur à migrer des œuvres qui vont parfaitement bien, et
            # une migration inutile disperse sa progression sur une source
            # qu'il n'avait pas choisie. « Injoignable » rend donc « impossible
            # de vérifier », jamais une liste d'orphelines : un état de
            # première classe, distinct de « zéro orpheline ».
            return Response({"status": "unknown", "orphans": []})

        orphans = []
        favorites = FavoriteManga.objects.filter(user=request.user).select_related(
            "manga"
        )
        for favorite in favorites:
            source_id, _manga_id = _split_external_id(favorite.manga.external_id)
            if source_id is None or source_id in installed:
                # Pas de préfixe `suwayomi:` -> pas de source à quitter, donc
                # jamais orpheline. Source encore installée -> toujours servie.
                continue
            orphans.append(
                {
                    "external_id": favorite.manga.external_id,
                    "title": favorite.manga.title,
                    "source_id": source_id,
                }
            )
        return Response({"status": "ok", "orphans": orphans})


class MangaSourceHealthView(APIView):
    """Sonde UNE œuvre : sa source la sert-elle encore ?

    Coûteuse (elle force une récupération à la source), donc jamais en
    balayage : appelée seulement quand l'utilisateur ouvre une œuvre dont la
    liste de chapitres est vide.
    """

    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        external_id = request.query_params.get("external_id")
        _source_id, manga_id = _split_external_id(external_id)
        if manga_id is None:
            return Response(
                {
                    "error": "not_suwayomi",
                    "message": "Cette œuvre n'a pas de source.",
                },
                status=status.HTTP_400_BAD_REQUEST,
            )
        try:
            return Response({"state": _probe(manga_id)})
        except (SuwayomiQueryFailed, SuwayomiUnavailableError):
            # Une requête en échec n'est PAS une œuvre vide. Les confondre
            # enverrait migrer une œuvre à cause d'un hoquet réseau — l'état
            # « je ne sais pas » doit rester distinct de « vide ».
            return Response({"state": "unknown"})
