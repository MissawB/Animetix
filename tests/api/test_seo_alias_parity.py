"""Garde anti-dérive entre les deux résolveurs SEO, côté listes tenues à la main.

Même motif que `test_route_files_are_where_the_guard_expects_them` /
`test_no_public_route_is_silently_absent_from_the_sitemap` dans
`test_sitemap.py` : ce fichier relit `frontend/src/seo/resolve.ts` **depuis
Python**, au regex plutôt qu'en analysant du TypeScript, et compare ce qu'il y
trouve à la source de vérité Python. Sans cette lecture croisée, un alias — ou
une exception « forme de fiche mais pas une fiche » — ajouté d'un seul côté ne
ferait rougir personne : chaque suite continuerait de tester ce qu'elle
connaît déjà.
"""

import re
from pathlib import Path

from animetix.seo.media import MEDIA_PATH_RE
from animetix.seo.resolver import ALIASES
from animetix.sitemaps import STATIC_PATHS

RESOLVE_TS = (
    Path(__file__).resolve().parents[2] / "frontend" / "src" / "seo" / "resolve.ts"
)

ALIAS_BLOCK_RE = re.compile(
    r"ALIASES:\s*Record<string,\s*string>\s*=\s*\{(?P<body>.*?)\};", re.DOTALL
)
STATIC_SHAPED_BLOCK_RE = re.compile(
    r"STATIC_PATHS_SHAPED_LIKE_MEDIA\s*=\s*new Set<string>\(\[(?P<body>.*?)\]\);",
    re.DOTALL,
)
PAIR_RE = re.compile(r"'(/[^']*)'\s*:\s*'(/[^']*)'")
STRING_RE = re.compile(r"'(/[^']*)'")
LINE_COMMENT_RE = re.compile(r"//[^\n]*")
BLOCK_COMMENT_RE = re.compile(r"/\*.*?\*/", re.DOTALL)


def _ts_source() -> str:
    return RESOLVE_TS.read_text(encoding="utf-8")


def _without_comments(body: str) -> str:
    """Un chemin cité dans un commentaire (ex. exemple, explication) ne doit
    jamais compter comme une entrée réelle — sans quoi la garde manquerait
    justement les régressions qu'elle existe pour attraper. Vérifié : une
    tentative de mutation qui gardait un chemin cité en commentaire est
    passée à tort avant ce nettoyage.

    Les deux formes de commentaire TypeScript doivent être retirées : une
    entrée commentée en bloc (`/* ... */`) est retirée du code exécuté tout
    en restant visible à `PAIR_RE`/`STRING_RE` — sans ce second nettoyage, la
    garde annoncerait à tort que les deux tables sont identiques alors
    qu'elles ont divergé (faux vert, dans le sens dangereux)."""
    return LINE_COMMENT_RE.sub("", BLOCK_COMMENT_RE.sub("", body))


def _ts_aliases() -> dict:
    match = ALIAS_BLOCK_RE.search(_ts_source())
    assert match, "ALIASES introuvable dans resolve.ts — la garde ne peut plus le lire"
    return dict(PAIR_RE.findall(_without_comments(match.group("body"))))


def _ts_static_paths_shaped_like_media() -> set:
    match = STATIC_SHAPED_BLOCK_RE.search(_ts_source())
    assert match, (
        "STATIC_PATHS_SHAPED_LIKE_MEDIA introuvable dans resolve.ts — "
        "la garde ne peut plus le lire"
    )
    return set(STRING_RE.findall(_without_comments(match.group("body"))))


# --- La garde ne doit jamais devenir vacuously verte ------------------------


def test_resolve_ts_is_where_the_guard_expects_it():
    assert RESOLVE_TS.is_file()


def test_the_ts_extraction_is_not_empty():
    """Sans ce test, un renommage de `ALIASES` ou de `Record<string, string>`
    ferait échouer silencieusement l'extraction (dict vide) et les deux
    assertions ci-dessous passeraient en comparant `{} == {}` — vertes pour
    la mauvaise raison."""
    assert _ts_aliases()
    assert _ts_static_paths_shaped_like_media()


# --- Les deux tables d'alias sont le même dict -------------------------------


def test_the_two_alias_tables_are_identical():
    assert _ts_aliases() == ALIASES


# --- Les deux exceptions « forme de fiche, pas une fiche » sont la même liste


def test_ts_media_shaped_static_paths_match_the_ones_that_actually_collide():
    """Le côté Python n'a pas de liste séparée : la collision est réglée par
    l'ORDRE des vérifications dans `resolve()` (STATIC_PATHS avant
    MEDIA_PATH_RE), documenté dans `resolver.py`. La source de vérité côté
    Python est donc calculée ici — pas recopiée — pour ne jamais se périmer
    si une nouvelle page statique en forme de fiche apparaît dans
    STATIC_PATHS sans que quiconque touche cette garde."""
    collides_in_python = {path for path in STATIC_PATHS if MEDIA_PATH_RE.match(path)}
    assert _ts_static_paths_shaped_like_media() == collides_in_python
