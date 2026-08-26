"""Les sources Suwayomi d'une fiche manga : lister, découvrir, activer.

La règle de permission suit le coût. Lister ne touche à rien et reste public.
Découvrir réveille la VM et lance des recherches : compte requis. Activer
resynchronise les chapitres : compte requis.
"""

from core.domain.services.source_activation_service import EmptySourceError
from core.domain.services.source_count_service import TooManyBindingsError
from core.domain.services.source_discovery_service import TooManySourcesError
from dependency_injector.wiring import Provide, inject
from django.http import HttpResponse
from rest_framework import permissions, status
from rest_framework.response import Response
from rest_framework.views import APIView

from ....containers import Container
from ....models import MangaSourceBinding, SuwayomiExtension
from ....serializers import MangaSourceBindingSerializer


class MangaSourceBindingListView(APIView):
    """Public, et sans un seul appel à Suwayomi."""

    permission_classes = [permissions.AllowAny]

    def get(self, request, media_id):
        bindings = MangaSourceBinding.objects.filter(
            manga__external_id=media_id, manga__media_type="Manga"
        ).order_by("extension_pkg", "lang")
        return Response(MangaSourceBindingSerializer(bindings, many=True).data)


class MangaSourceBindingDiscoverView(APIView):
    """La découverte réveille la machine : elle exige un compte."""

    permission_classes = [permissions.IsAuthenticated]

    @inject
    def __init__(
        self,
        discovery=Provide[Container.core.source_discovery_service],
        icons=Provide[Container.core.extension_icon_service],
        **kwargs,
    ):
        super().__init__(**kwargs)
        self.discovery = discovery
        self.icons = icons

    def post(self, request, media_id):
        sources = request.data.get("sources") or []
        if not isinstance(sources, list):
            return Response(
                {
                    "error": "invalid_sources",
                    "message": "`sources` doit être une liste.",
                },
                status=status.HTTP_400_BAD_REQUEST,
            )
        try:
            result = self.discovery.discover(
                media_id,
                sources,
                extension_pkg=request.query_params.get("extension"),
            )
        except TooManySourcesError as exc:
            # 400 explicite et non une troncature : tronquer ferait croire à une
            # découverte complète alors qu'elle serait partielle.
            return Response(
                {"error": "too_many_sources", "message": str(exc)},
                status=status.HTTP_400_BAD_REQUEST,
            )

        # La machine est réveillée MAINTENANT : c'est le seul moment où capturer
        # les logos ne coûte rien. Les prendre à l'affichage réveillerait la VM à
        # chaque ouverture de fiche.
        self.icons.ensure(
            {s.get("pkg") for s in sources if isinstance(s, dict) and s.get("pkg")}
        )
        return Response(result)


class MangaSourceBindingCountView(APIView):
    """Compte les chapitres de liaisons déjà connues, sans rien basculer.

    Réveille la VM comme la découverte : même règle de permission. C'est ce qui
    permet de comparer la couverture des sources SANS les activer une par une.
    """

    permission_classes = [permissions.IsAuthenticated]

    @inject
    def __init__(self, counts=Provide[Container.core.source_count_service], **kwargs):
        super().__init__(**kwargs)
        self.counts = counts

    def post(self, request, media_id):
        ids = request.data.get("binding_ids") or []
        if not isinstance(ids, list) or any(not isinstance(i, int) for i in ids):
            return Response(
                {
                    "error": "invalid_binding_ids",
                    "message": "`binding_ids` doit être une liste d'entiers.",
                },
                status=status.HTTP_400_BAD_REQUEST,
            )
        try:
            result = self.counts.count(media_id, ids)
        except TooManyBindingsError as exc:
            # 400 explicite et non une troncature : tronquer ferait croire à un
            # comptage complet alors qu'il serait partiel.
            return Response(
                {"error": "too_many_bindings", "message": str(exc)},
                status=status.HTTP_400_BAD_REQUEST,
            )
        return Response(result)


class MangaSourceBindingActivateView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    @inject
    def __init__(
        self, activation=Provide[Container.core.source_activation_service], **kwargs
    ):
        super().__init__(**kwargs)
        self.activation = activation

    def post(self, request, binding_id):
        try:
            result = self.activation.activate(binding_id)
        except MangaSourceBinding.DoesNotExist:
            return Response(
                {
                    "error": "binding_not_found",
                    "message": "Cette liaison de source n'existe pas.",
                },
                status=status.HTTP_404_NOT_FOUND,
            )
        except EmptySourceError as exc:
            # La source visée n'a rendu aucun chapitre : la bascule a été
            # refusée et annulée. 409 et non 400 — la demande était valide,
            # c'est l'état de la source qui l'empêche.
            return Response(
                {"error": "empty_source", "message": str(exc)},
                status=status.HTTP_409_CONFLICT,
            )
        return Response(result)


class MangaExtensionIconView(APIView):
    """Le logo d'une extension, servi depuis NOTRE base.

    Public et sans un seul appel à Suwayomi : c'est tout l'intérêt du cache.
    Une icône ne bouge qu'à une mise à jour d'extension, d'où le cache long —
    posé sur le 200 uniquement, pour ne pas graver une absence chez tous les
    lecteurs (même règle que le proxy d'images).
    """

    permission_classes = [permissions.AllowAny]

    def get(self, request, pkg):
        extension = SuwayomiExtension.objects.filter(pkg=pkg).first()
        if extension is None or not extension.icon:
            return HttpResponse(status=404)
        reponse = HttpResponse(
            bytes(extension.icon), content_type=extension.icon_content_type
        )
        reponse["Cache-Control"] = "public, max-age=604800"
        return reponse
