"""Lecture de la table SEO et composition du repli.

Les clés SONT les chemins (``/explore/``), sans préfixe de langue et avec leur
barre oblique finale — la forme exacte de ``sitemaps.STATIC_PATHS``. Aucun slug
n'est dérivé, donc rien ne peut dériver.
"""

import json
import os
from functools import lru_cache

from django.conf import settings

from .metadata import SITE_NAME

# Une phrase par section, indexée sur le premier segment du chemin. Le repli
# doit couvrir 100 % des chemins : les libellés de navigation ne sont déclarés
# que pour une trentaine d'entrées, ils ne peuvent pas servir de source.
FALLBACK_SECTIONS = (
    "lab",
    "game",
    "games",
    "social",
    "explore",
    "search",
    "graph",
    "research",
)


@lru_cache(maxsize=None)
def load_table(lang: str) -> dict:
    """Namespace ``seo`` du fichier de locale. Mémoïsé : lu une fois par langue."""
    path = os.path.join(settings.SEO_LOCALES_DIR, lang, "translation.json")
    try:
        with open(path, encoding="utf-8") as handle:
            return json.load(handle).get("seo", {})
    except (OSError, ValueError):
        return {}


def _compose_title(path: str) -> str:
    segments = [segment for segment in path.split("/") if segment]
    if not segments:
        return SITE_NAME
    words = segments[-1].replace("-", " ").split()
    return f"{' '.join(word.capitalize() for word in words)} — {SITE_NAME}"


def _compose_description(path: str, lang: str) -> str:
    table = load_table(lang)
    fallbacks = table.get("_fallback", {})
    segments = [segment for segment in path.split("/") if segment]
    section = segments[0] if segments else ""
    if section in FALLBACK_SECTIONS:
        return fallbacks.get(section, fallbacks.get("default", ""))
    return fallbacks.get("default", "")


def lookup(path: str, lang: str) -> tuple:
    """``(titre, description)`` — de la table si la clé existe, composé sinon."""
    entry = load_table(lang).get(path)
    if entry and entry.get("title") and entry.get("description"):
        return entry["title"], entry["description"]
    return _compose_title(path), _compose_description(path, lang)
