"""Vues sitemap : l'index, et une section — publiée ou retirée.

Pourquoi une vue à nous plutôt que ``django.contrib.sitemaps.views.sitemap``
directement : retirer une section de ``SITEMAPS`` fait lever un 404 à la vue
Django, et sur ce site un 404 n'est jamais un 404. ``LocaleMiddleware`` le
réécrit en 302 vers ``/fr/<chemin>``, où le catch-all SPA répond 200 en
``text/html``. Mesuré : ``/sitemap-anime.xml`` -> 302 -> 200 text/html, titre
« Sitemap Anime.xml — Animetix ».

Ce qu'en lit Google est le contraire de l'intention : Search Console garde
``/sitemap-anime.xml`` dans sa file, le réclame, reçoit une page HTML, signale
« sitemap au format HTML » — et ne retire jamais les 12 000 URLs qu'on veut
justement sortir de l'index.

``410 Gone`` dit exactement la bonne chose (« ce fichier est supprimé, oublie-le »),
et surtout le middleware ne le réécrit pas : lui ne s'intéresse qu'aux 404.
"""

from django.contrib.sitemaps import views as sitemap_views
from django.http import HttpResponse

from ..sitemaps import ALL_SITEMAPS, get_sitemaps

GONE_MESSAGE = (
    "Ce sitemap n'est plus publie. Les fiches d'oeuvres sont hors index tant "
    "qu'elles n'ont pas de contenu propre ; voir /sitemap.xml pour les sections "
    "encore publiees.\n"
)


def sitemap_index(request):
    return sitemap_views.index(request, sitemaps=get_sitemaps())


def sitemap_section(request, section):
    """Une section publiée, ou 410 si elle ne l'est plus.

    Le 410 couvre aussi une section qui n'a jamais existé. C'est volontaire :
    l'alternative est un 404 que le middleware transforme en page HTML à 200,
    donc en « sitemap illisible » plutôt qu'en « sitemap absent ». Sur cet
    espace de noms, dont nous publions la totalité, « supprimé » est la réponse
    juste pour tout ce qui n'est pas servi.
    """
    sitemaps = get_sitemaps()
    if section in sitemaps:
        return sitemap_views.sitemap(request, sitemaps=sitemaps, section=section)
    return HttpResponse(
        GONE_MESSAGE,
        status=410,
        content_type="text/plain; charset=utf-8",
    )


__all__ = ["ALL_SITEMAPS", "sitemap_index", "sitemap_section"]
