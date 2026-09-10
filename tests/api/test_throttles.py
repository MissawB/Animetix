from animetix.api.throttles import (
    BurstAnonRateThrottle,
    BurstUserRateThrottle,
    CpuGameThrottle,
)
from django.conf import settings
from rest_framework.throttling import ScopedRateThrottle


def test_all_declared_scopes_have_a_rate():
    rates = settings.REST_FRAMEWORK["DEFAULT_THROTTLE_RATES"]
    for scope in ("anon", "user", "anon_burst", "user_burst", "cpu_game", "gpu"):
        assert scope in rates, f"missing rate for scope {scope}"
        assert rates[scope], f"empty rate for scope {scope}"


def test_burst_throttles_have_expected_scopes():
    assert BurstAnonRateThrottle.scope == "anon_burst"
    assert BurstUserRateThrottle.scope == "user_burst"
    assert CpuGameThrottle.scope == "cpu_game"


def test_burst_classes_are_in_default_throttle_classes():
    classes = settings.REST_FRAMEWORK["DEFAULT_THROTTLE_CLASSES"]
    assert "animetix.api.throttles.BurstAnonRateThrottle" in classes
    assert "animetix.api.throttles.BurstUserRateThrottle" in classes


def test_gpu_scoped_throttle_resolves_a_rate():
    # A view declaring throttle_scope="gpu" with ScopedRateThrottle must resolve
    # a concrete rate (the historical bug: scope declared but no rate → no-op).
    t = ScopedRateThrottle()
    t.scope = "gpu"
    assert t.get_rate() == "30/hour"


def test_cpu_game_throttle_actually_limits_without_view_scope(monkeypatch):
    # SimpleRateThrottle.THROTTLE_RATES is bound to api_settings.DEFAULT_THROTTLE_RATES
    # at module-import time, so overriding settings.REST_FRAMEWORK at test time (via
    # the `settings` fixture) does NOT change it — monkeypatch the class attribute
    # directly instead, which is the standard way to override DRF throttle rates.
    from types import SimpleNamespace

    from django.core.cache import cache
    from django.test import RequestFactory

    monkeypatch.setattr(CpuGameThrottle, "THROTTLE_RATES", {"cpu_game": "3/min"})
    cache.clear()
    req = RequestFactory().get("/")
    req.user = SimpleNamespace(is_authenticated=False)
    view = SimpleNamespace()  # NO throttle_scope attribute — the bug condition

    allowed = [CpuGameThrottle().allow_request(req, view) for _ in range(5)]
    assert allowed[:3] == [True, True, True]
    assert allowed[3] is False and allowed[4] is False  # 4th+ blocked at 3/min
    cache.clear()


# --- Les deux routes du Manga Lab n'avaient AUCUNE limite -------------------
#
# `MangaVoiceLabView`, dans le MEME fichier, declare `throttle_scope = "gpu"`.
# Ses deux voisines -- nettoyage et traduction de planche -- ne declaraient
# rien, alors qu'elles appellent le brain GPU et prelevent des Bx. Un
# utilisateur authentifie pouvait donc les marteler sans autre borne que son
# solde.
#
# Constat plus large, mesure le 2026-09-08 : **21 des 25 vues qui facturent des
# Bx** n'ont pas de `throttle_scope`. On ne les traite PAS en bloc ici -- la
# portee `gpu` vaut 30/heure, ce qui casserait des routes de parcours normal
# comme `MediaSearchView` ou `GraphNeighborsView`. Le choix du bon debit est
# par route ; cf. TODO.


def test_the_manga_lab_routes_declare_the_gpu_throttle():
    """Elles appellent le brain GPU et prelevent des Bx : sans limite, le seul
    garde-fou est le portefeuille de l'utilisateur."""
    from animetix.api.labs.manga import MangaCleanLabView, MangaTranslateLabView

    for view in (MangaCleanLabView, MangaTranslateLabView):
        assert (
            getattr(view, "throttle_scope", None) == "gpu"
        ), f"{view.__name__} n'a pas de throttle_scope"
        assert ScopedRateThrottle in getattr(view, "throttle_classes", []), (
            f"{view.__name__} declare un scope sans la classe qui l'applique — "
            "le scope seul ne limite rien"
        )


def test_the_manga_lab_routes_match_their_already_throttled_neighbour():
    """Garde de coherence : les trois vues du meme fichier appellent le meme
    backend et doivent partager la meme limite. Sans cette assertion, une
    valeur divergente passerait inapercue."""
    from animetix.api.labs.manga import (
        MangaCleanLabView,
        MangaTranslateLabView,
        MangaVoiceLabView,
    )

    reference = MangaVoiceLabView.throttle_scope
    assert MangaCleanLabView.throttle_scope == reference
    assert MangaTranslateLabView.throttle_scope == reference
