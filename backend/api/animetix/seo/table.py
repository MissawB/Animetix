"""Lecture de la table SEO et composition du repli.

Les clés SONT les chemins (``/explore/``), sans préfixe de langue et avec leur
barre oblique finale — la forme exacte de ``sitemaps.STATIC_PATHS``. Aucun slug
n'est dérivé, donc rien ne peut dériver.
"""

import json
import logging
import os
from functools import lru_cache

from django.conf import settings

from .metadata import SITE_NAME

logger = logging.getLogger(__name__)


@lru_cache(maxsize=None)
def load_document(lang: str) -> dict:
    """Le fichier de locale ENTIER. Mémoïsé : lu une fois par langue.

    ``load_table`` n'en expose que le namespace ``seo`` ; ``seo/content.py`` a
    besoin du reste, parce qu'il compose le corps des pages à partir des textes
    d'interface déjà affichés plutôt que d'une seconde copie.
    """
    path = os.path.join(settings.SEO_LOCALES_DIR, lang, "translation.json")
    try:
        with open(path, encoding="utf-8") as handle:
            document = json.load(handle)
            return document if isinstance(document, dict) else {}
    except (OSError, ValueError):
        logger.exception("Locale illisible, repli sur un document vide : %s", path)
        return {}


@lru_cache(maxsize=None)
def load_table(lang: str) -> dict:
    """Namespace ``seo`` du fichier de locale. Mémoïsé : lu une fois par langue.

    Une table vide veut dire : les 32 copies rédigées disparaissent ET
    `_fallback` disparaît, donc chaque page du site sert `content=""` — 200 OK,
    HTML valide, silence total. `SEO_LOCALES_DIR` est une variable
    d'environnement ; une mauvaise valeur en prod produit exactement ce repli,
    sans jamais lever. Le repli reste correct, c'est le silence qui ne l'est pas
    — d'où le `logger.exception` dans ``load_document``, qui porte désormais
    seul la lecture du fichier (et donc seul le rattrapage des erreurs).
    """
    return load_document(lang).get("seo", {})


def clear_locale_caches() -> None:
    """Vide les deux mémoïsations. Un test qui n'en vide qu'une lit l'autre
    depuis le fichier du test précédent, et échoue pour la mauvaise raison."""
    load_document.cache_clear()
    load_table.cache_clear()


def _compose_title(path: str) -> str:
    # Sur une route à identifiant (`/character/7/`, `/staff/9/`, `/clubs/12/`
    # ...), le dernier segment est un id numérique : le composer tel quel
    # rendrait `<title>7 — Animetix</title>`, vrai nulle part. On remonte au
    # premier segment (en partant de la fin) qui contient au moins un
    # caractère alphabétique ; si aucun ne convient, le nom du site seul.
    segments = [segment for segment in path.split("/") if segment]
    for segment in reversed(segments):
        if any(char.isalpha() for char in segment):
            words = segment.replace("-", " ").split()
            label = " ".join(word.capitalize() for word in words)
            return f"{label} — {SITE_NAME}"
    return SITE_NAME


def _compose_description(path: str, lang: str) -> str:
    # Le test d'appartenance à une liste tenue à part (`FALLBACK_SECTIONS`) ne
    # changeait le comportement que pour un premier segment nommé "default",
    # qu'aucune route ne porte : `fallbacks.get(section, ...)` seul est déjà
    # équivalent, et le JSON de locale reste alors la seule source de vérité.
    fallbacks = load_table(lang).get("_fallback", {})
    segments = [segment for segment in path.split("/") if segment]
    section = segments[0] if segments else ""
    return fallbacks.get(section, fallbacks.get("default", ""))


def lookup(path: str, lang: str) -> tuple:
    """``(titre, description)`` — de la table si la clé existe, composé sinon."""
    entry = load_table(lang).get(path)
    if entry and entry.get("title") and entry.get("description"):
        return entry["title"], entry["description"]
    return _compose_title(path), _compose_description(path, lang)
