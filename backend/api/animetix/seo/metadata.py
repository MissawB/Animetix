"""Types et constantes partagés par le résolveur SEO."""

from dataclasses import dataclass, field

from django.conf import settings

LANGUAGES = ("fr", "en")
DEFAULT_LANGUAGE = "fr"
SITE_NAME = "Animetix"
DEFAULT_OG_IMAGE = "/static/img/og-default.png"


@dataclass(frozen=True)
class PageMetadata:
    title: str
    description: str
    canonical: str
    alternates: dict
    robots: str = "index,follow"
    image: str = ""
    og_type: str = "website"
    jsonld: list = field(default_factory=list)


def absolute_url(path: str) -> str:
    """URL absolue en https sur le domaine canonique.

    Le protocole est épinglé plutôt que déduit de la requête, pour la même
    raison que dans ``sitemaps.BaseSitemap`` : l'origine Cloud Run est jointe
    en http derrière le Worker Cloudflare.
    """
    return f"https://{settings.SITE_DOMAIN}{path}"
