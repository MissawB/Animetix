"""``chemin + langue -> PageMetadata``.

Liste blanche : seuls ``STATIC_PATHS`` (les pages publiques qui ont un corps
rendu côté serveur), les fiches et les alias sont indexables. Tout le reste part
en ``noindex``. C'est le sens sûr, et il tient parce que la
garde anti-dérive du sitemap oblige déjà toute route nouvelle à être classée.
"""

import re

from .content import sections_for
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
    "/search/expert-nexus/": "/search/",
    # Les trois hubs des labs sont une seule page depuis le 2026-09-13.
    "/lab/forge-hub/": "/lab/",
    "/lab/cognition-hub/": "/lab/",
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
    from animetix.sitemaps import PUBLIC_PATHS, STATIC_PATHS

    _, canonical_path = split_language(path)

    if canonical_path in ALIASES:
        target = ALIASES[canonical_path]
        title, description = lookup(target, lang)
        return PageMetadata(
            title=title,
            description=description,
            canonical=absolute_url(f"/{lang}{target}"),
            alternates=_alternates(target),
            # L'alias suit l'index de sa cible : un canonical vers une page
            # servie en noindex, sur une URL indexable, serait contradictoire.
            robots="index,follow" if target in STATIC_PATHS else "noindex,follow",
            sections=sections_for(target, lang),
        )

    # Un chemin déclaré est vérifié AVANT le motif de fiche. Sinon, une page
    # statique dont l'URL a la forme d'une fiche (ex. /media/manga/library/,
    # media_type="manga", external_id="library" pour MEDIA_PATH_RE) tomberait
    # sur resolve_media et interrogerait la base pour un media_type "manga"
    # qui ne correspond à aucune vraie œuvre. Sur Postgres/SQLite ça ne
    # matche jamais ("manga" != "Manga", comparaison sensible à la casse) et
    # le résolveur retomberait quand même sur la bonne réponse — mais la
    # justesse dépendrait alors d'une collation, pas de la logique : sur un
    # moteur en collation insensible à la casse, "manga" matcherait une
    # œuvre réelle et la page statique servirait son titre/JSON-LD au hasard.
    # Aucune fiche réelle ne figure dans PUBLIC_PATHS, donc classer ces
    # chemins avant resolve_media est toujours correct et ne coûte jamais
    # une fiche légitime. C'est PUBLIC_PATHS qui décide « page statique » ;
    # STATIC_PATHS (celles qui ont un corps serveur) décide de l'index.
    if canonical_path in PUBLIC_PATHS:
        title, description = lookup(canonical_path, lang)
        return PageMetadata(
            title=title,
            description=description,
            canonical=absolute_url(f"/{lang}{canonical_path}"),
            alternates=_alternates(canonical_path),
            robots=(
                "index,follow" if canonical_path in STATIC_PATHS else "noindex,follow"
            ),
            sections=sections_for(canonical_path, lang),
        )

    media = resolve_media(canonical_path, lang)
    if media is not None:
        return media

    title, description = lookup(canonical_path, lang)
    return PageMetadata(
        title=title,
        description=description,
        canonical=absolute_url(f"/{lang}{canonical_path}"),
        alternates=_alternates(canonical_path),
        robots="noindex,follow",
    )
