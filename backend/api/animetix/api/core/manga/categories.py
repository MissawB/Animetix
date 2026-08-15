"""Categories de bibliotheque et affectation des oeuvres."""

from animetix_project.logging_config import get_logger
from core.domain.services.manga_category_service import CategoryError
from dependency_injector.wiring import Provide, inject
from rest_framework import permissions, status
from rest_framework.response import Response
from rest_framework.views import APIView

from ....containers import Container
from .helpers import is_identifier

logger = get_logger("animetix.api")

# Un corps form-encoded (ou un client qui sérialise ses booléens à la main)
# livre des chaînes : `bool("false")` vaut True, ce qui inverse silencieusement
# la demande — un « marquer non lu » deviendrait un « marquer lu ».
_FALSY_STRINGS = frozenset({"false", "0", "", "none", "null", "off", "no"})


class LibraryCategoryListView(APIView):
    """Liste et création des catégories de bibliothèque."""

    permission_classes = [permissions.IsAuthenticated]

    @inject
    def __init__(
        self, category_service=Provide[Container.core.manga_category_service], **kwargs
    ):
        super().__init__(**kwargs)
        self.category_service = category_service

    def get(self, request):
        return Response(self.category_service.list_categories(request.user))

    def post(self, request):
        try:
            category = self.category_service.create(
                request.user, request.data.get("name", "")
            )
        except CategoryError as exc:
            return Response({"error": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        return Response(category, status=status.HTTP_201_CREATED)


class LibraryCategoryDetailView(APIView):
    """Renommage et suppression d'une catégorie de bibliothèque."""

    permission_classes = [permissions.IsAuthenticated]

    @inject
    def __init__(
        self, category_service=Provide[Container.core.manga_category_service], **kwargs
    ):
        super().__init__(**kwargs)
        self.category_service = category_service

    def patch(self, request, category_id):
        try:
            category = self.category_service.rename(
                request.user, category_id, request.data.get("name", "")
            )
        except CategoryError as exc:
            return Response({"error": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        if category is None:
            return Response(
                {"error": "Category not found"}, status=status.HTTP_404_NOT_FOUND
            )
        return Response(category)

    def delete(self, request, category_id):
        deleted = self.category_service.delete(request.user, category_id)
        if not deleted:
            return Response(
                {"error": "Category not found"}, status=status.HTTP_404_NOT_FOUND
            )
        return Response({"success": True})


class LibraryCategoryReorderView(APIView):
    """Réordonne les catégories de bibliothèque de l'utilisateur."""

    permission_classes = [permissions.IsAuthenticated]

    @inject
    def __init__(
        self, category_service=Provide[Container.core.manga_category_service], **kwargs
    ):
        super().__init__(**kwargs)
        self.category_service = category_service

    def post(self, request):
        ordered_ids = request.data.get("ordered_ids")
        if (
            not isinstance(ordered_ids, list)
            or not ordered_ids
            or not all(is_identifier(value) for value in ordered_ids)
        ):
            return Response(
                {"error": "ordered_ids must be a non-empty list of integers"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            categories = self.category_service.reorder(request.user, ordered_ids)
        except CategoryError as exc:
            return Response({"error": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        return Response(categories)


class MangaCategoriesView(APIView):
    """Catégories de bibliothèque attribuées à une œuvre donnée."""

    permission_classes = [permissions.IsAuthenticated]

    @inject
    def __init__(
        self, category_service=Provide[Container.core.manga_category_service], **kwargs
    ):
        super().__init__(**kwargs)
        self.category_service = category_service

    def get(self, request, media_id):
        payload = self.category_service.list_categories_for_manga(
            request.user, media_id
        )
        if payload is None:
            # Manga absent du catalogue local : rien à afficher.
            return Response(status=status.HTTP_204_NO_CONTENT)
        return Response(payload)

    def put(self, request, media_id):
        category_ids = request.data.get("category_ids")
        if not isinstance(category_ids, list) or not all(
            is_identifier(value) for value in category_ids
        ):
            return Response(
                {"error": "category_ids must be a list of integers"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            payload = self.category_service.set_categories_for_manga(
                request.user, media_id, category_ids
            )
        except CategoryError as exc:
            return Response({"error": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        if payload is None:
            return Response(status=status.HTTP_204_NO_CONTENT)
        return Response(payload)
