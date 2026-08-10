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

from django.conf import settings
from django.contrib.sitemaps import Sitemap
from django.utils.translation import get_language

from .models import MediaItem

# --- Pages statiques -------------------------------------------------------
#
# Priorité par défaut 0.6 ; les exceptions sont dans PRIORITIES ci-dessous.
STATIC_PATHS = [
    # Institutionnel
    "/",
    "/about/",
    "/contact/",
    "/privacy/",
    "/pricing/",
    "/sponsors/",
    "/support/",
    # Découverte
    "/explore/",
    "/explore/market/",
    "/explore/seichijunrei/",
    "/explore/tachidesk/",
    "/search/",
    "/search/expert-nexus/",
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
    "/social/hub/",
    "/social/nexus/",
    "/social/debate-arena/",
    "/social/neuro-memory/",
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
    "/lab/forge-hub/",
    "/lab/liquid-neural-networks/",
    "/lab/tree-of-thoughts/",
    "/lab/multiverse/",
    "/lab/cognition-hub/",
    "/lab/voice/",
    "/lab/cove-oracle/",
    "/lab/strategy/",
    "/lab/video-rag/",
    "/lab/singularity/command-center/",
    # Recherche & documentation
    "/research/papers/",
    "/research/papers/bed-llm/",
    "/guide/archetypes/",
    "/developer/",
]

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
    "/lab/diagnostics/": "console interne",
    # Pages liées au compte : rien à indexer.
    "/notifications/": "page de compte",
    "/custom-config/": "page de compte",
    "/social/dashboard/": "page de compte",
    "/social/friends/": "page de compte",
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
}

PRIORITIES = {
    "/": 1.0,
    "/explore/": 0.8,
    "/search/": 0.8,
    "/games/hub/": 0.8,
    "/lab/": 0.8,
    "/graph/": 0.8,
    "/clubs/": 0.8,
    "/social/hub/": 0.8,
    "/research/papers/": 0.8,
    "/about/": 0.3,
    "/contact/": 0.3,
    "/privacy/": 0.3,
    "/sponsors/": 0.3,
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
        limit = getattr(settings, "SITEMAP_MEDIA_LIMIT", 2000)
        return (
            MediaItem.objects.filter(media_type=self.media_type)
            .only("external_id", "media_type", "updated_at")
            .order_by("-popularity", "external_id")[:limit]
        )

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


SITEMAPS = {
    "static": StaticViewSitemap,
    "anime": AnimeSitemap,
    "manga": MangaSitemap,
    "movie": MovieSitemap,
}
