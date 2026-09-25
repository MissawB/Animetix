"""Sitemaps XML du site public.

Les routes de l'application vivent dans React (``features/*/routes/*.tsx``), pas
dans l'URLconf Django : la liste des pages statiques est donc une constante
explicite ici, tenue honnête par la garde anti-dérive de
``tests/api/test_sitemap.py`` (toute route publique nouvelle doit atterrir dans
``STATIC_PATHS`` ou dans ``EXCLUDED_PATHS`` avec sa raison).

Deux pièges, tous deux silencieux :

1. ``i18n = True`` ne préfixe pas l'URL tout seul. Le mécanisme Django repose sur
   ``reverse()`` sous ``translation.override(lang)`` ; nos chemins sont des
   littéraux React. Chaque ``location()`` construit donc son préfixe à partir de
   ``get_language()``, que Django a bien activé au moment de l'appel.
2. Les URLs absolues sortent de ``get_current_site()``, c'est-à-dire de la ligne
   ``django_site``. Elle vaut ``example.com`` tant que la migration
   ``0063_site_domain`` ne l'a pas alignée sur ``settings.SITE_DOMAIN`` — et un
   sitemap dont les URLs sont sur un autre hôte est rejeté *en entier*, sans le
   moindre symptôme côté serveur.
"""

from collections.abc import Mapping

from django.conf import settings
from django.contrib.sitemaps import Sitemap
from django.utils.translation import get_language

from .models import MediaItem


def media_pages_indexable() -> bool:
    """Les fiches d'œuvres sont-elles proposées à l'indexation ? (défaut : non)

    Source unique : le résolveur SEO lit la MÊME fonction pour décider du
    ``robots`` d'une fiche. Deux lectures indépendantes du réglage finiraient par
    diverger, et le site annoncerait au sitemap des URLs qu'il sert en noindex.
    """
    return bool(getattr(settings, "MEDIA_PAGES_INDEXABLE", False))


# --- Pages statiques -------------------------------------------------------
#
# PUBLIC_PATHS : toutes les routes publiques connues du routeur React (la garde
# anti-dérive les exige ici ou dans EXCLUDED_PATHS). STATIC_PATHS : celles qui
# sont INDEXABLES — au sitemap et en `index,follow` — parce qu'elles ont un
# corps rendu côté serveur (`seo/content.py`).
#
# Refus AdSense du 2026-09-24 (« contenu à faible valeur informative ») :
# mesuré en Googlebot, 55 des 71 URL /fr/ soumises faisaient moins de 100 mots,
# presque toutes le même gabarit de 69 mots pour un outil qui exige un compte.
# Une page sans corps serveur reste servie, en `noindex,follow` ; pour qu'elle
# revienne dans l'index, on déclare son contenu dans `seo/content.py`.
#
# Priorité par défaut 0.6 ; les exceptions sont dans PRIORITIES ci-dessous.
PUBLIC_PATHS = [
    # Institutionnel
    "/",
    "/about/",
    "/contact/",
    "/privacy/",
    "/pricing/",
    "/support/",
    # Découverte
    "/explore/",
    "/explore/market/",
    "/explore/seichijunrei/",
    "/explore/tachidesk/",
    "/search/",
    "/search/counterfactual/",
    "/graph/",
    "/graph/map/",
    "/graph/neighborhood/",
    "/media/manga/library/",
    "/media/manga/offline/",
    "/multiverse/catalog/",
    # Jeux
    "/games/hub/",
    "/theater/",
    "/game/classic/",
    "/game/vsbattle/",
    "/akinetix/",
    "/akinetix-expert/",
    "/quiz-who/",
    "/blindtest/",
    "/covertest/",
    "/undercover/",
    "/codemanga/",
    "/sketchix/",
    "/emoji/",
    "/vision/",
    "/paradox/",
    "/animinator/",
    "/forge/",
    "/daily-challenge/",
    # Communauté
    "/clubs/",
    "/leaderboard/",
    "/achievements/",
    "/social/nexus/",
    "/social/debate-arena/",
    "/social/open-data/",
    "/social/transparency/",
    # Labs
    "/lab/",
    "/lab/audio/",
    "/lab/audio/seiyuu/",
    "/lab/video/",
    "/lab/manga/",
    "/lab/manga-voice/",
    "/lab/quantum/",
    "/lab/synaptic/",
    "/lab/swarm/",
    "/lab/visual-nexus/",
    "/lab/latent-space/",
    "/lab/spatial/",
    "/lab/spatial/gallery/",
    "/lab/soundscape/",
    "/lab/speech-to-speech/",
    "/lab/cinematic/",
    "/lab/compiler/",
    "/lab/liquid-neural-networks/",
    "/lab/tree-of-thoughts/",
    "/lab/multiverse/",
    "/lab/voice/",
    "/lab/cove-oracle/",
    "/lab/strategy/",
    "/lab/video-rag/",
    # Recherche & documentation
    "/research/papers/",
    "/research/papers/bed-llm/",
    "/guide/archetypes/",
    "/developer/",
]


def _indexable(paths: list[str]) -> list[str]:
    from .seo.content import PAGE_CONTENT

    return [p for p in paths if p in PAGE_CONTENT]


STATIC_PATHS = _indexable(PUBLIC_PATHS)

# Chaque route publique connue du routeur React qui n'est PAS déclarée doit
# figurer ici avec sa raison. La garde anti-dérive échoue sur toute route absente
# des trois listes : c'est le seul mécanisme qui empêche STATIC_PATHS de se périmer.
#
# EXCLUDED_PREFIXES couvre les sous-arbres entiers, séparés des chemins unitaires
# parce qu'ils grossissent tout seuls : la console d'administration gagne des
# pages régulièrement, et aucune n'a à être classée une par une.
EXCLUDED_PREFIXES = {
    "/admin/": "console d'administration (déjà Disallow dans robots.txt)",
    "/dev/": "console interne",
    "/error/": "page d'erreur",
    "/auth/": "parcours d'authentification et pages de compte",
}

EXCLUDED_PATHS = {
    # Alias de /lab/ (resolver.ALIASES) : les anciens hubs y redirigent.
    "/lab/forge-hub/": "alias de /lab/",
    "/lab/cognition-hub/": "alias de /lab/",
    "/lab/diagnostics/": "console interne",
    # Pages liées au compte : rien à indexer.
    "/notifications/": "page de compte",
    "/custom-config/": "page de compte",
    "/social/dashboard/": "page de compte",
    "/social/sync/": "page de compte",
    "/social/feed/": "page de compte",
    "/social/collection/": "page de compte",
    "/social/ai-feedback-history/": "page de compte",
    "/companion/chat/": "exige une session (fonctionnalité facturée)",
    # États de partie en cours : sans session, ces routes n'ont pas de contenu.
    "/akinetix/play/": "état de partie en cours",
    "/blindtest/play/": "état de partie en cours",
    "/covertest/play/": "état de partie en cours",
    "/game/classic/play/": "état de partie en cours",
    "/game/duel/lobby/": "salon multijoueur",
    "/game/quiz-who/lobby/": "salon multijoueur",
    "/game/world-boss/active/": "état de partie en cours",
    # Doublons : même composant qu'une route déjà déclarée, ou simple redirection.
    "/lab/tot/": "alias de /lab/tree-of-thoughts/",
    "/lab/multiverse-generator/": "redirige vers /lab/multiverse/",
    "/lab/multiverse-gallery/": "redirige vers /multiverse/catalog/",
    "/social/archetype-nexus/": "alias de /social/nexus/",
    "/power-station/": "alias de /pricing/",
    "/search/expert-nexus/": "alias de /search/",
}

PRIORITIES = {
    "/": 1.0,
    "/explore/": 0.8,
    "/search/": 0.8,
    "/games/hub/": 0.8,
    "/lab/": 0.8,
    "/graph/": 0.8,
    "/clubs/": 0.8,
    "/research/papers/": 0.8,
    "/about/": 0.3,
    "/contact/": 0.3,
    "/privacy/": 0.3,
    "/support/": 0.3,
}


class BaseSitemap(Sitemap):
    """Réglages communs : deux langues, alternates hreflang, https forcé.

    ``protocol`` est épinglé plutôt que déduit de la requête : le sitemap est lu
    par un robot externe, l'origine Cloud Run est jointe en http derrière le
    Worker, et une URL ``http://`` dans le fichier annoncerait la mauvaise
    version canonique.
    """

    i18n = True
    alternates = True
    x_default = True
    protocol = "https"


class StaticViewSitemap(BaseSitemap):
    changefreq = None

    def items(self):
        return STATIC_PATHS

    def location(self, item):
        return f"/{get_language()}{item}"

    def priority(self, item):
        return PRIORITIES.get(item, 0.6)


class MediaSitemap(BaseSitemap):
    """Fiches d'œuvres, les plus populaires d'abord.

    Le second critère de tri n'est pas cosmétique : ``popularity`` vaut 0.0 par
    défaut sur une large part du catalogue, et un ``LIMIT`` sur un tri à égalités
    rend un jeu de lignes arbitraire — donc potentiellement différent à chaque
    requête, ce qui ferait clignoter le sitemap d'un crawl à l'autre.
    """

    media_type: str = ""
    priority = 0.6

    def items(self):
        # Deuxième verrou, volontairement redondant avec le filtrage de
        # `SITEMAPS` : si une route future sert une MediaSitemap sans passer par
        # la vue d'index, elle ne peut toujours pas proposer une fiche que le
        # résolveur sert en `noindex`. Un sitemap qui annonce des URLs
        # noindex est un signal de qualité contradictoire.
        if not media_pages_indexable():
            return []
        from .seo.media import is_rich

        limit = getattr(settings, "SITEMAP_MEDIA_LIMIT", 2000)
        candidates = (
            MediaItem.objects.filter(media_type=self.media_type)
            .only(
                "external_id",
                "media_type",
                "updated_at",
                "synopsis_fr",
                "synopsis_en",
                "description",
                "metadata",
            )
            .order_by("-popularity", "external_id")[:limit]
        )
        # Le sitemap annonce les DEUX langues de chaque fiche : elle n'y entre
        # que riche dans les deux, sinon une des URL annoncées serait servie
        # en noindex (`is_rich`, le même prédicat que le `robots`).
        return [i for i in candidates if is_rich(i, "fr") and is_rich(i, "en")]

    def location(self, item):
        return f"/{get_language()}/media/{item.media_type}/{item.external_id}/"

    def lastmod(self, item):
        return item.updated_at


# Un type de média = une sous-classe et une entrée dans SITEMAPS. Character et
# Actor sont volontairement absents : ce sont les fiches les plus pauvres du
# catalogue et, de loin, le plus gros volume — les déclarer noierait les œuvres.
class AnimeSitemap(MediaSitemap):
    media_type = "Anime"


class MangaSitemap(MediaSitemap):
    media_type = "Manga"


class MovieSitemap(MediaSitemap):
    media_type = "Movie"


ALL_SITEMAPS = {
    "static": StaticViewSitemap,
    "anime": AnimeSitemap,
    "manga": MangaSitemap,
    "movie": MovieSitemap,
}

MEDIA_SECTIONS = ("anime", "manga", "movie")


def get_sitemaps() -> dict:
    """Les sections réellement publiées, à l'instant de l'appel."""
    if media_pages_indexable():
        return dict(ALL_SITEMAPS)
    return {
        section: cls
        for section, cls in ALL_SITEMAPS.items()
        if section not in MEDIA_SECTIONS
    }


class _LiveSitemaps(Mapping):
    """Vue sur ``get_sitemaps()`` recalculée à chaque accès.

    ``urls.py`` capture cet objet une seule fois, à l'import, et le passe aux deux
    vues de ``django.contrib.sitemaps`` : un dict ordinaire y figerait la valeur
    du réglage au démarrage du processus. Ça marcherait en production (l'env est
    posé au boot) mais rendrait le comportement intestable — le fixture
    ``settings`` de pytest n'aurait aucun effet, et la garde ci-dessous
    passerait au vert sans rien vérifier.

    Les deux vues n'ont besoin que du protocole ``Mapping`` : ``items()`` pour
    l'index, ``__contains__`` puis ``__getitem__`` pour une section (une section
    retirée rend alors un 404, la réponse juste pour un fichier qui n'est plus
    publié).
    """

    def __getitem__(self, key):
        return get_sitemaps()[key]

    def __iter__(self):
        return iter(get_sitemaps())

    def __len__(self):
        return len(get_sitemaps())


SITEMAPS = _LiveSitemaps()
