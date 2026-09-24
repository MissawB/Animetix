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
    # --- Corps rendu par le serveur ---------------------------------------
    #
    # Le `<head>` était renseigné, le `<body>` restait `<div id="root"></div>` :
    # tout robot qui n'exécute pas de JavaScript voyait un site de zéro mot, ce
    # qui a valu le refus AdSense « contenu à faible valeur informative ».
    #
    # `heading` est le `<h1>` ; à vide, il est composé depuis `title`.
    # `sections` est une liste de `{"heading", "paragraphs", "items"}`, alimentée
    # par la table de locale pour une page statique et par la base pour une fiche.
    # Le rendu vit dans `seo/body.py`.
    heading: str = ""
    sections: list = field(default_factory=list)
    # Le CONTENU permet-il l'index ? Vrai pour une page statique (le sitemap
    # en décide), calculé par `seo.media.is_rich` pour une fiche. Stable pour
    # un contenu donné, donc mis en cache avec lui ; le drapeau
    # `MEDIA_PAGES_INDEXABLE`, lui, est relu à chaque requête.
    indexable: bool = True


def absolute_url(path: str) -> str:
    """URL absolue en https sur le domaine canonique.

    Le protocole est épinglé plutôt que déduit de la requête, pour la même
    raison que dans ``sitemaps.BaseSitemap`` : l'origine Cloud Run est jointe
    en http derrière le Worker Cloudflare.
    """
    return f"https://{settings.SITE_DOMAIN}{path}"
