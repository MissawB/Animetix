from animetix.api.throttles import (
    BurstAnonRateThrottle,
    BurstUserRateThrottle,
    CpuGameThrottle,
)
from django.conf import settings
from rest_framework.throttling import ScopedRateThrottle


def test_all_declared_scopes_have_a_rate():
    rates = settings.REST_FRAMEWORK["DEFAULT_THROTTLE_RATES"]
    for scope in (
        "anon",
        "user",
        "anon_burst",
        "user_burst",
        "cpu_game",
        "gpu",
        "llm_turn",
    ):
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


# --- Generalisation aux labos : toute vue qui facture est limitee ----------
#
# 2026-09-11. Le constat du 2026-09-08 (21 vues facturant sans limite) refusait
# le traitement en bloc parce que `gpu` = 30/heure casserait des routes de
# parcours normal. Cet arbitrage ne vaut que HORS labos : dans `api/labs/`,
# chaque vue qui preleve des Bx appelle un moteur d'inference (brain GPU ou
# LLM), et la convention est deja ecrite trois fois dans `manga.py`. Huit vues
# la manquaient encore : audio (x4), singularity (x2), spatial (x2).
#
# La garde lit le SOURCE, pas une liste : une vue nouvelle qui facture sans
# se limiter rougit ici sans qu'on ait pense a l'ajouter.


def _labs_views_that_bill():
    import inspect
    import pkgutil

    from animetix.api import labs
    from rest_framework.views import APIView

    found = []
    for module_info in pkgutil.iter_modules(labs.__path__):
        module = __import__(f"animetix.api.labs.{module_info.name}", fromlist=["*"])
        for _name, obj in inspect.getmembers(module, inspect.isclass):
            if not issubclass(obj, APIView) or obj.__module__ != module.__name__:
                continue
            source = inspect.getsource(obj)
            if "deduct_berrix(" in source or "ensure_berrix(" in source:
                found.append(obj)
    return found


def test_the_probe_sees_the_billed_labs_views():
    """Garde de la garde : si l'analyse ne trouvait rien, le test suivant
    passerait a vide."""
    names = {v.__name__ for v in _labs_views_that_bill()}
    assert {"MangaVoiceLabView", "VoiceCloningLabView", "Generate3DDataView"} <= names


def test_every_labs_view_that_bills_declares_the_gpu_throttle():
    unlimited = sorted(
        f"{v.__module__}.{v.__name__}"
        for v in _labs_views_that_bill()
        if getattr(v, "throttle_scope", None) != "gpu"
        or ScopedRateThrottle not in getattr(v, "throttle_classes", [])
    )
    assert unlimited == [], (
        "Ces vues de labos prelevent des Bx sans throttle `gpu` — le seul "
        "garde-fou contre le martelage est le portefeuille de l'utilisateur :\n  "
        + "\n  ".join(unlimited)
    )


# --- Hors labos : l'arbitrage PAR ROUTE, enfin pose (2026-09-11) ------------
#
# Les 11 vues restantes avaient les defauts DRF (1000/jour, 120/min) mais aucun
# plafond horaire sur l'INFERENCE. Trois cas, mesures dans le code et le front :
#   A. generation lourde, une par action (LLM multi-tours, CLIP) -> `gpu` 30/h ;
#   B. un appel d'inference PAR TOUR de jeu ou de chat, 20+ par partie -> un
#      scope dedie `llm_turn` 180/h : 30/h couperait une partie d'Animinator ;
#   C. base seule (GraphNeighborsView, Neo4j) -> les defauts suffisent, zero GPU.
# Dans tous les cas le scope s'AJOUTE aux defauts : les remplacer relachait le
# cap journalier (180/h x 24 > 1000/j).
#
# `MediaSearchView` est le cas piege : son GET texte est un lookup SQL gratuit
# appele a chaque frappe de la barre de recherche, seul son POST (image, CLIP)
# facture. Un `throttle_scope` de classe s'appliquerait aux deux ; le scope y
# est donc pose par methode.

ROUTE_SCOPES = {
    "animetix.api.cognition.AIDebateArenaView": "gpu",
    "animetix.api.cognition.CounterfactualSimulatorView": "gpu",
    "animetix.api.cognition.CoveOracleView": "gpu",
    "animetix.api.forge_vn.ForgeVNView": "gpu",
    "animetix.api.games.archetypist.ArchetypistStartFusionView": "gpu",
    "animetix.api.games.paradox.ParadoxGameStartView": "gpu",
    "animetix.api.games.sketchix.SketchixScoreView": "gpu",
    "animetix.api.core.media.MediaSearchView": "gpu",
    "animetix.api.games.animinator.AniminatorAskView": "llm_turn",
    "animetix.api.companion.CompanionInteractView": "llm_turn",
    "animetix.api.games.vision.VisionGameGuessView": "llm_turn",
}
DB_ONLY_BILLED_VIEWS = {"animetix.api.graph.GraphNeighborsView"}


def _api_views_that_bill():
    """Toute APIView du paquet `animetix.api` dont le source appelle la
    facturation — labos compris, pour que la garde n'ait qu'un angle."""
    import importlib
    import inspect
    import pkgutil

    from animetix import api
    from rest_framework.views import APIView

    found = []
    for module_info in pkgutil.walk_packages(api.__path__, prefix="animetix.api."):
        module = importlib.import_module(module_info.name)
        for _name, obj in inspect.getmembers(module, inspect.isclass):
            if not issubclass(obj, APIView) or obj.__module__ != module.__name__:
                continue
            source = inspect.getsource(obj)
            if "deduct_berrix(" in source or "ensure_berrix(" in source:
                found.append(obj)
    return found


def _scoped_throttle_of(view):
    """Le scope effectivement APPLIQUE par un ScopedRateThrottle, ou None.

    Lit `throttle_classes` (le cas courant) ou, quand la vue surcharge
    `get_throttles`, instancie la vue avec la methode demandee et regarde ce
    qu'elle rend reellement — un `throttle_scope` de classe sans classe qui
    l'applique ne limite rien.
    """

    def applied(method):
        instance = view()
        instance.request = type("Req", (), {"method": method})()
        instance.args, instance.kwargs = (), {}
        throttles = instance.get_throttles()
        return any(isinstance(t, ScopedRateThrottle) for t in throttles)

    scope = getattr(view, "throttle_scope", None)
    if scope is None:
        return {}
    return {m: scope for m in ("GET", "POST") if applied(m)}


def test_llm_turn_scope_is_looser_than_gpu_but_bounded():
    t = ScopedRateThrottle()
    t.scope = "llm_turn"
    num, period = t.parse_rate(t.get_rate())
    assert period == 3600 and 30 < num <= 300, (
        "llm_turn doit rester HORAIRE, plus large que gpu (30/h) pour ne pas "
        "couper une partie, mais borne pour couper un script"
    )


def test_every_billed_view_outside_labs_has_its_route_scope():
    """La table ci-dessus est l'arbitrage. Une vue qui facture et n'y figure
    pas, ou qui n'applique pas le scope prevu, rougit en se nommant."""
    problems = []
    for view in _api_views_that_bill():
        key = f"{view.__module__}.{view.__name__}"
        if ".labs." in key or key in DB_ONLY_BILLED_VIEWS:
            continue
        expected = ROUTE_SCOPES.get(key)
        applied = _scoped_throttle_of(view)
        if expected is None:
            problems.append(f"{key}: facture des Bx mais absente de ROUTE_SCOPES")
        elif expected not in applied.values():
            problems.append(
                f"{key}: attendu `{expected}`, applique {applied or 'rien'}"
            )
    assert problems == [], "\n  " + "\n  ".join(problems)


def test_route_scopes_table_names_only_billed_views():
    """L'inverse : une entree de la table dont la vue ne facture plus (ou n'existe
    plus) est une dette de documentation, pas une protection."""
    billed = {f"{v.__module__}.{v.__name__}" for v in _api_views_that_bill()}
    stale = sorted((set(ROUTE_SCOPES) | DB_ONLY_BILLED_VIEWS) - billed)
    assert stale == [], f"entrees de ROUTE_SCOPES sans vue facturante : {stale}"


def test_scoped_views_keep_the_default_throttles_underneath():
    """Le scope horaire s'ajoute aux defauts (1000/j, 120/min) ; les remplacer
    relacherait le cap journalier."""
    import importlib

    from rest_framework.throttling import UserRateThrottle

    for key in ROUTE_SCOPES:
        module_name, class_name = key.rsplit(".", 1)
        view = getattr(importlib.import_module(module_name), class_name)
        assert UserRateThrottle in getattr(
            view, "throttle_classes", []
        ), f"{key} a perdu le cap journalier par utilisateur"


def test_media_search_scopes_only_its_billed_method():
    """Le GET texte (navigation, SQL, gratuit) ne doit pas heriter du plafond du
    POST image (CLIP, facture)."""
    from animetix.api.core.media import MediaSearchView

    applied = _scoped_throttle_of(MediaSearchView)
    assert applied == {"POST": "gpu"}, applied
