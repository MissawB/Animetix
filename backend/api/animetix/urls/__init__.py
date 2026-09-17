from django.http import HttpResponseGone
from django.urls import include, path, re_path

from ..views.spa import spa_view


def gone(_request, *_args, **_kwargs):
    """Une page retirée répond 410, pas la coquille SPA à 200.

    Le repli SPA sert `index.html` pour tout ce qu'il ne connaît pas : une URL
    retirée y deviendrait une page « introuvable » à 200, que les moteurs
    garderaient. `/sponsors/` (Boost sans effet, dons vers un Patreon inexistant)
    a été fondue dans `/pricing/` le 2026-09-12.
    """
    return HttpResponseGone()


RETIRED = ["sponsors/", "social/hub/", "social/friends/", "social/neuro-memory/"]

urlpatterns = [
    path("", spa_view, name="index"),
    *[path(route, gone, name=f"gone-{route.strip('/')}") for route in RETIRED],
    path("mlops/", include("animetix.urls.mlops")),
    # Règle catch-all pour React SPA
    re_path(r"^(?!api/|static/|admin/).*$", spa_view, name="spa-fallback"),
]
