"""File de téléchargement Suwayomi côté SERVEUR.

À ne pas confondre avec la file hors-ligne du navigateur : celle-ci écrit sur le
disque de Suwayomi. Elle ne rend rien lisible hors ligne — elle évite de
re-scraper la source aux lectures et téléchargements suivants.
"""

from adapters.persistence.suwayomi_adapter import SuwayomiUnavailableError
from rest_framework import permissions, status
from rest_framework.response import Response
from rest_framework.views import APIView

from ...containers import Container
from ..throttles import BurstAnonRateThrottle, BurstUserRateThrottle
from .suwayomi import suwayomi_unreachable_response

ANONYMOUS_MSG = "Connecte-toi pour préparer des chapitres sur le serveur."
# Suwayomi est MONO-utilisateur : une seule file, pour tout le site. Empiler des
# chapitres depuis le web modifie donc l'état partagé, pas celui de son compte.
NOT_OWNER_MSG = (
    "La file de téléchargement du serveur est partagée : seul un compte "
    "administrateur peut la remplir ou l'arrêter."
)


def _adapter():
    """Indirection volontaire : les tests la remplacent sans toucher au
    conteneur d'injection, qui est global au processus."""
    return Container.persistence.suwayomi_adapter()


def _serialize(payload):
    """Forme unique rendue par les TROIS routes : le client ne doit pas avoir à
    connaître trois variantes selon l'appel."""
    queue = payload.get("queue") or []
    return {
        "state": payload.get("state") or "STOPPED",
        "queue": [
            {
                "position": item.get("position"),
                "progress": item.get("progress") or 0,
                "state": item.get("state") or "QUEUED",
                "tries": item.get("tries") or 0,
                "chapter": item.get("chapter") or {},
                "manga": item.get("manga") or {},
            }
            for item in queue
        ],
    }


def _suwayomi_manga_id(media_id):
    """`suwayomi:<sourceId>:<mangaId>` -> `<mangaId>`, sinon `None`.

    Le composite est la clé que le frontend manipule partout ; il ne la découpe
    jamais lui-même, donc c'est ici que ça se fait."""
    if not isinstance(media_id, str) or not media_id.startswith("suwayomi:"):
        return None
    parts = media_id.split(":")
    return parts[2] if len(parts) == 3 and parts[2] else None


def _requires_account():
    """403 portant un message du DOMAINE.

    `IsAuthenticated` rendrait « Informations d'authentification non fournies. »,
    le texte générique de DRF, qui ne dit pas quoi faire — défaut déjà constaté
    sur la popup Tachidesk. L'écriture est donc gardée explicitement plutôt que
    par une classe de permission.
    """
    return Response(
        {"error": "authentication_required", "message": ANONYMOUS_MSG},
        status=status.HTTP_403_FORBIDDEN,
    )


def _requires_owner():
    """403 quand le compte existe mais n'est pas propriétaire du serveur.

    Distinct de `_requires_account` : « connecte-toi » n'aide pas quelqu'un qui
    est déjà connecté. Même raison que ci-dessus de rester en garde explicite
    plutôt qu'en `IsAdminUser` — le texte générique de DRF ne dit pas pourquoi.
    """
    return Response(
        {"error": "owner_required", "message": NOT_OWNER_MSG},
        status=status.HTTP_403_FORBIDDEN,
    )


def _write_denied(request):
    """Refus applicable à toute écriture sur l'état partagé, ou None si permis."""
    user = getattr(request, "user", None)
    if not user or not user.is_authenticated:
        return _requires_account()
    if not user.is_staff:
        return _requires_owner()
    return None


class SuwayomiDownloadsView(APIView):
    """GET : statut, public. POST : empile une sélection, réservé aux comptes."""

    permission_classes = [permissions.AllowAny]

    def get_throttles(self):
        """La LECTURE est exemptée des plafonds JOURNALIERS, pas des anti-rafales.

        POURQUOI : c'est la première route du dépôt SONDÉE PAR CONSTRUCTION —
        `ServerQueueSection` la rafraîchit tant que le téléchargeur tourne.
        Contre les rates DRF par défaut (`user 1000/day`, `anon 100/day`),
        suivre une file quelques dizaines de minutes épuiserait le quota de
        TOUTE l'API (lecteur, progression, jeux, recherche), et le 429 qui en
        résulterait s'afficherait côté client en « Suwayomi est injoignable » :
        un diagnostic faux, sur un serveur qui va très bien.

        Mais un tableau vide ôterait AUSSI les anti-rafales par minute — et
        cette route est `AllowAny` avec un appel GraphQL vers Suwayomi à chaque
        requête, donc une vraie surface ouverte. `throttles.py` documente déjà
        ce précédent payé une fois : `throttle_classes = []` avait supprimé
        TOUTE protection sur des vues coûteuses. On garde donc les throttles
        `*_burst` (30/min anon, 120/min user) qui couvrent largement le sondage
        (12 req/min) sans jamais épuiser un quota journalier. Le POST
        d'empilement, lui, garde tous les plafonds par défaut : il écrit et
        n'est pas sondé.
        """
        if self.request.method == "GET":
            return [BurstAnonRateThrottle(), BurstUserRateThrottle()]
        return super().get_throttles()

    def get(self, request):
        try:
            return Response(_serialize(_adapter().get_download_status()))
        except SuwayomiUnavailableError:
            return suwayomi_unreachable_response(request)

    def post(self, request):
        denied = _write_denied(request)
        if denied is not None:
            return denied

        media_id = request.data.get("media_id")
        numbers = request.data.get("chapter_numbers") or []

        manga_id = _suwayomi_manga_id(media_id)
        if not manga_id:
            return Response(
                {
                    "error": "invalid_media_id",
                    "message": "Cette œuvre ne vient pas de Suwayomi.",
                },
                status=status.HTTP_400_BAD_REQUEST,
            )
        if not isinstance(numbers, list) or not numbers:
            return Response(
                {"error": "empty_selection", "message": "Aucun chapitre sélectionné."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            chapters = _adapter().get_chapters(manga_id)
        except SuwayomiUnavailableError:
            return suwayomi_unreachable_response(request)

        # Le client envoie des NUMÉROS : les ids Suwayomi se résolvent ici, la
        # source de vérité étant Suwayomi lui-même.
        by_number = {}
        for c in chapters:
            try:
                # Oneshots et extras arrivent souvent avec un chapterNumber
                # absent ou nul côté source : un chapitre non numérotable est
                # ignoré, il ne doit pas faire échouer la résolution des
                # autres.
                by_number[float(c.get("chapterNumber"))] = c.get("id")
            except (TypeError, ValueError):
                continue
        wanted = []
        for n in numbers:
            try:
                chapter_id = by_number.get(float(n))
            except (TypeError, ValueError):
                continue
            # Un numéro orphelin est ignoré : la liste a pu bouger côté source
            # entre l'affichage et le clic, et les autres doivent partir.
            if chapter_id is not None:
                wanted.append(chapter_id)

        if not wanted:
            return Response(
                {
                    "error": "nothing_to_enqueue",
                    "message": "Aucun de ces chapitres n'existe encore côté source.",
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            return Response(_serialize(_adapter().enqueue_downloads(wanted)))
        except SuwayomiUnavailableError:
            return suwayomi_unreachable_response(request)


class SuwayomiDownloadsStopView(APIView):
    permission_classes = [permissions.AllowAny]

    def post(self, request):
        # Arrêter le téléchargeur arrête celui de tout le monde.
        denied = _write_denied(request)
        if denied is not None:
            return denied
        try:
            return Response(_serialize(_adapter().stop_downloader()))
        except SuwayomiUnavailableError:
            return suwayomi_unreachable_response(request)
