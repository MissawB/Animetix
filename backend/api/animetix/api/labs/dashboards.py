"""Labs dashboards: daily challenge hub and latent-space explorer data."""

import datetime

from animetix_project.logging_config import get_logger
from core.ports.repository_port import RepositoryPort
from dependency_injector.wiring import Provide, inject
from rest_framework import permissions, status, viewsets
from rest_framework.response import Response
from rest_framework.views import APIView

from ...containers import Container
from ...models import DailyChallenge  # noqa: E402
from ...serializers import DailyChallengeSerializer  # noqa: E402

logger = get_logger("animetix." + __name__)


class DailyChallengeViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = DailyChallenge.objects.all()
    serializer_class = DailyChallengeSerializer
    permission_classes = [permissions.AllowAny]


class LatentSpaceDataView(APIView):
    """L'espace latent que `/lab/latent/` affiche.

    Jusqu'au 2026-09-21 cette vue lisait les artefacts JSON de
    `data/artifacts/` directement — un troisième chemin, qui ignorait la table
    `LatentSpacePoint` que `build_latent_space` remplit : la page servait de
    vieux fichiers figés à 1 000 points. Elle passe par le dépôt, dont
    `load_latent_space` lit la base d'abord et retombe sur les artefacts.
    """

    permission_classes = [permissions.AllowAny]

    # L'espace des personnages fait 35 292 points, 15 Mo de JSON, que la page
    # rend en 3D d'un bloc (mesuré le 2026-09-21). Au-delà, un point sur k à
    # pas constant : la forme du nuage survit, le poids non. `?limit=` pour
    # en demander plus ou moins.
    DEFAULT_LIMIT = 6000

    @inject
    def __init__(
        self,
        repository: RepositoryPort = Provide[Container.persistence.repository],
        **kwargs,
    ):
        super().__init__(**kwargs)
        self.repository = repository

    def get(self, request):
        media = request.GET.get("media", "anime").lower()
        type_param = request.GET.get("type", "thematic").lower()
        try:
            limit = max(1, int(request.GET.get("limit", self.DEFAULT_LIMIT)))
        except (TypeError, ValueError):
            limit = self.DEFAULT_LIMIT
        try:
            data = self.repository.load_latent_space(media, type_param)
        except Exception:
            logger.exception("Error loading latent space")
            return Response({"error": "Internal server error"}, status=500)
        if not data:
            return Response([], status=status.HTTP_404_NOT_FOUND)
        if len(data) > limit:
            stride = -(-len(data) // limit)  # plafond entier
            data = data[::stride]
        return Response(data)


class DailyChallengeDataView(APIView):
    permission_classes = [permissions.AllowAny]

    # How far back past challenges stay replayable.
    MAX_BACK_DAYS = 30

    def get(self, request):
        today = datetime.date.today()
        day = today
        raw_date = request.query_params.get("date")
        if raw_date:
            try:
                parsed = datetime.date.fromisoformat(raw_date)
                if parsed <= today and (today - parsed).days <= self.MAX_BACK_DAYS:
                    day = parsed
            except ValueError:
                logger.debug("Ignoring invalid daily date param: %r", raw_date)

        modes = [
            {
                "id": "anime",
                "media_type": "Anime",
                "brush1": "ANIME",
                "brush2": "DU JOUR",
                "description": "Devine la série animée mystère du jour.",
                "gradient": "from-blue-600 to-indigo-900",
                "icon": "/static/img/modes/classic.png",
            },
            {
                "id": "manga",
                "media_type": "Manga",
                "brush1": "MANGA",
                "brush2": "DU JOUR",
                "description": "Devine l'œuvre papier mystère du jour.",
                "gradient": "from-rose-500 to-red-900",
                "icon": "/static/img/modes/covertest.png",
            },
            {
                "id": "character",
                "media_type": "Character",
                "brush1": "PERSO",
                "brush2": "DU JOUR",
                "description": "Devine le personnage mystère du jour.",
                "gradient": "from-purple-600 to-fuchsia-900",
                "icon": "/static/img/modes/akinetix.png",
            },
        ]

        # Attach this user's saved score per universe for the requested day.
        results = {}
        if request.user.is_authenticated:
            from ...models import DailyResult  # noqa: E402

            for r in DailyResult.objects.filter(user=request.user, date=day):
                results[r.media_type] = {"score": r.score, "attempts": r.attempts}
        for m in modes:
            res = results.get(m["media_type"])
            m["completed"] = bool(res)
            m["score"] = res["score"] if res else None

        prev_day = day - datetime.timedelta(days=1)
        can_prev = (today - prev_day).days <= self.MAX_BACK_DAYS
        return Response(
            {
                "date": day.isoformat(),
                "is_today": day == today,
                "prev_date": prev_day.isoformat() if can_prev else None,
                "next_date": (
                    None
                    if day >= today
                    else (day + datetime.timedelta(days=1)).isoformat()
                ),
                "total_score": sum(r["score"] for r in results.values()),
                "modes": modes,
            }
        )
