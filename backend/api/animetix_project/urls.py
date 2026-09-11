from animetix import api_views
from animetix.api.monitoring import ClusterHealthView, PipelineControlView
from animetix.api.observability import ObservabilityView  # noqa: E402
from animetix.tasks_views import (
    eventarc_gcs_upload_view,  # noqa: E402
    poll_workflow_view,
    run_task_view,
)
from django.conf.urls.i18n import i18n_patterns
from django.contrib import admin
from django.urls import include, path
from django.views.generic.base import RedirectView  # noqa: E402
from rest_framework import routers

# REST Router
router = routers.DefaultRouter()
router.register(r"profiles", api_views.ProfileViewSet, basename="profiles")
router.register(
    r"daily-challenges", api_views.DailyChallengeViewSet, basename="daily-challenges"
)
router.register(r"achievements", api_views.AchievementViewSet, basename="achievements")
router.register(r"fusions", api_views.CreativeFusionViewSet, basename="fusions")
router.register(r"curation", api_views.DataCurationTicketViewSet, basename="curation")


from animetix.api.admin_api import AdEventLoggingAPIView  # noqa: E402
from animetix.api.mlops import AdaptersView, DPOFeedbackLoopView  # noqa: E402
from animetix.views.sitemap import sitemap_index, sitemap_section  # noqa: E402
from django.contrib.admin.views.decorators import staff_member_required  # noqa: E402
from django.views.decorators.cache import cache_page  # noqa: E402
from django_prometheus import exports as prometheus_exports  # noqa: E402
from drf_spectacular.views import (  # noqa: E402
    SpectacularAPIView,
    SpectacularRedocView,
    SpectacularSwaggerView,
)

from animetix_project.health import healthz  # noqa: E402

SITEMAP_CACHE_SECONDS = 60 * 60 * 24

urlpatterns = [
    # Outside i18n_patterns: the deploy smoke test must hit it without a
    # locale redirect (an unknown path 302s to /fr/... via the i18n catch-all).
    path("healthz/", healthz, name="healthz"),
    # Sitemap — hors i18n_patterns pour la même raison que healthz : à
    # l'intérieur, le catch-all SPA renverrait un 302 vers /fr/sitemap.xml, que
    # Google lit comme « pas de sitemap » (c'est déjà ce qui a fait sortir
    # robots.txt et ads.txt vers le Worker Cloudflare).
    path(
        "sitemap.xml",
        cache_page(SITEMAP_CACHE_SECONDS)(sitemap_index),
        name="sitemap-index",
    ),
    # Le nom de cette route n'est pas décoratif : la vue d'index le reverse pour
    # fabriquer les liens vers chaque section. La renommer lève NoReverseMatch.
    #
    # `sitemap_section` (et non la vue Django nue) parce qu'une section retirée
    # doit répondre 410 : son 404 serait réécrit en 302 vers le SPA, donc en
    # page HTML à 200. Le détail est documenté dans animetix/views/sitemap.py.
    path(
        "sitemap-<section>.xml",
        cache_page(SITEMAP_CACHE_SECONDS)(sitemap_section),
        name="django.contrib.sitemaps.views.sitemap",
    ),
    path("admin/", admin.site.urls),
    # `frontend/public/favicon.ico` est copie dans dist/ et servi sous /static/
    # (cf. test_favicon_route) ; l'ancienne cible n'a jamais existe.
    path("favicon.ico", RedirectView.as_view(url="/static/favicon.ico")),
    path(
        "i18n/",
        include("django.conf.urls.i18n"),  # noqa: E402
    ),  # Permet le switch de langue via POST
    # --- PROFESSIONNALISATION : API REST (Headless) ---
    path("api/v1/", include(router.urls)),
    path("api/v1/", include("animetix.urls.api")),
    path("api/v1/search/", api_views.MediaSearchView.as_view(), name="api_search"),
    path("api/v1/session/", api_views.GameSessionView.as_view(), name="api_session"),
    path("api-auth/", include("rest_framework.urls", namespace="rest_framework")),
    # --- DOCUMENTATION API (Spectacular) - Restreint au Staff ---
    path(
        "api/schema/",
        staff_member_required(SpectacularAPIView.as_view()),
        name="schema",
    ),
    path(
        "api/schema/swagger-ui/",
        staff_member_required(SpectacularSwaggerView.as_view(url_name="schema")),
        name="swagger-ui",
    ),
    path(
        "api/schema/redoc/",
        staff_member_required(SpectacularRedocView.as_view(url_name="schema")),
        name="redoc",
    ),
    # --- OBSERVABILITÉ : PROMETHEUS - Restreint au Staff ---
    path(
        "metrics/",
        staff_member_required(prometheus_exports.ExportToDjangoView),
        name="prometheus-django-metrics",
    ),
    path("api/observability/", ObservabilityView.as_view(), name="observability"),
    # --- MLOps API (Restricted to Staff) ---
    path(
        "api/mlops/dpo-loop/",
        staff_member_required(DPOFeedbackLoopView.as_view()),
        name="mlops-dpo-loop",
    ),
    path(
        "api/mlops/adapters/",
        staff_member_required(AdaptersView.as_view()),
        name="mlops-adapters",
    ),
    # --- IMAGE PROXY (Global, no i18n) ---
    path("cdn-proxy/", api_views.image_proxy_view, name="cdn_proxy"),
    # --- CLOUD TASKS WORKER VIEW ---
    path(
        "api/tasks/run/",
        include(
            [
                path(
                    "", RedirectView.as_view(url="/"), name="run_task_view_redirect"
                ),  # fallback
            ]
        ),
    ),
    path(
        "api/monitoring/<str:action>/",
        PipelineControlView.as_view(),
        name="pipeline-control",
    ),
    path(
        "api/monitoring/cluster-health/",
        ClusterHealthView.as_view(),
        name="cluster-health",
    ),
    path("api/tasks/run/", run_task_view, name="run_task_view"),
    path("api/tasks/poll-workflow/", poll_workflow_view, name="poll-workflow"),
    path(
        "api/events/gcs-upload/", eventarc_gcs_upload_view, name="eventarc-gcs-upload"
    ),
    # --- BILLING ENDPOINTS ---
    path(
        "billing/log_ad_event/",
        AdEventLoggingAPIView.as_view(),
        name="api_log_ad_event",
    ),
]


# En dev (DEBUG), Django sert les fichiers média uploadés (avatars, etc.).
# En prod, c'est le stockage objet (GCS) qui les sert directement.
from django.conf import settings  # noqa: E402

if settings.DEBUG:
    from django.urls import re_path  # noqa: E402
    from django.views.static import serve as _static_serve  # noqa: E402

    def _secure_media_serve(request, path, document_root=None):
        """Défense en profondeur : un média uploadé ne doit jamais s'exécuter comme
        document dans l'origine de l'app (pièce jointe + nosniff + CSP sandbox).
        Sans effet sur l'affichage <img>, qui ignore Content-Disposition."""
        response = _static_serve(request, path, document_root=document_root)
        response["X-Content-Type-Options"] = "nosniff"
        response["Content-Disposition"] = "attachment"
        response["Content-Security-Policy"] = "sandbox; default-src 'none'"
        return response

    urlpatterns += [
        re_path(
            r"^media/(?P<path>.*)$",
            _secure_media_serve,
            {"document_root": settings.MEDIA_ROOT},
        ),
    ]


# URLs traduites
urlpatterns += i18n_patterns(
    path("", include("animetix.urls")),
)
