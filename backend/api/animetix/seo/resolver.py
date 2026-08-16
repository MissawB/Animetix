"""``chemin + langue -> PageMetadata``.

Liste blanche : seuls ``STATIC_PATHS``, les fiches et les alias sont indexables.
Tout le reste part en ``noindex``. C'est le sens sûr, et il tient parce que la
garde anti-dérive du sitemap oblige déjà toute route nouvelle à être classée.
"""

import re

from .media import resolve_media
from .metadata import (
    DEFAULT_LANGUAGE,
    LANGUAGES,
    PageMetadata,
    absolute_url,
)
from .table import lookup

# Alias : même page qu'une route déjà déclarée. Ils reçoivent un canonical vers
# leur cible plutôt qu'un noindex — ça transfère le signal au lieu de le jeter.
# Chaque clé est aussi dans sitemaps.EXCLUDED_PATHS (vérifié par un test).
ALIASES = {
    "/lab/tot/": "/lab/tree-of-thoughts/",
    "/social/archetype-nexus/": "/social/nexus/",
    "/power-station/": "/pricing/",
}

LANGUAGE_PREFIX_RE = re.compile(r"^/(fr|en)(?=/|$)")


def split_language(path: str) -> tuple:
    """``/fr/explore/`` -> ``("fr", "/explore/")``. Sans préfixe, langue par défaut."""
    match = LANGUAGE_PREFIX_RE.match(path)
    if not match:
        return DEFAULT_LANGUAGE, path or "/"
    remainder = path[match.end() :] or "/"
    return match.group(1), remainder


def _alternates(canonical_path: str) -> dict:
    alternates = {code: absolute_url(f"/{code}{canonical_path}") for code in LANGUAGES}
    alternates["x-default"] = alternates[DEFAULT_LANGUAGE]
    return alternates


def resolve(path: str, lang: str) -> PageMetadata:
    from animetix.sitemaps import STATIC_PATHS

    _, canonical_path = split_language(path)

    if canonical_path in ALIASES:
        target = ALIASES[canonical_path]
        title, description = lookup(target, lang)
        return PageMetadata(
            title=title,
            description=description,
            canonical=absolute_url(f"/{lang}{target}"),
            alternates=_alternates(target),
        )

    media = resolve_media(canonical_path, lang)
    if media is not None:
        return media

    title, description = lookup(canonical_path, lang)
    indexable = canonical_path in STATIC_PATHS
    return PageMetadata(
        title=title,
        description=description,
        canonical=absolute_url(f"/{lang}{canonical_path}"),
        alternates=_alternates(canonical_path),
        robots="index,follow" if indexable else "noindex,follow",
    )
