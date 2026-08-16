# Métadonnées de page (`<head>`) — plan d'implémentation

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Donner à chaque page un titre, une description, un `canonical`, des
`hreflang`, des cartes de partage et des données structurées propres, rendus par
Django pour les robots et par React 19 pendant la navigation.

**Architecture:** Une fonction `chemin + langue → métadonnées` écrite deux fois
(Python, TypeScript) et alimentée par une source unique — le namespace `seo` des
fichiers de locales. Django l'appelle dans `spa_view` et insère le bloc avant
`</head>` ; un unique `<PageMeta>` monté dans `Layout` la rappelle côté client et
retire les nœuds posés par le serveur. Aucun fichier de route ni de page n'est
touché, sauf les trois pages à données dynamiques.

**Tech Stack:** Django 5 (templates, `LocaleMiddleware`, cache Redis), React 19
(hissage natif des balises de `<head>` — aucune dépendance ajoutée),
react-router 7, i18next + i18next-browser-languagedetector, pytest, vitest.

**Spec:** [`docs/specs/2026-08-16-seo-head-metadata-design.md`](../specs/2026-08-16-seo-head-metadata-design.md)

## Global Constraints

- **Aucune dépendance npm ou pip nouvelle.** React 19 hisse `<title>`, `<meta>`,
  `<link>` et `<script>` nativement ; pas de react-helmet.
- **Deux langues, et deux seulement** : `fr` (défaut) et `en`. Constantes
  `LANGUAGES = ("fr", "en")` et `DEFAULT_LANGUAGE = "fr"`.
- **Domaine canonique** = `settings.SITE_DOMAIN` (défaut `animetix.xyz`), en
  `https` toujours, jamais déduit de la requête.
- **Jamais d'`aggregateRating`** dans le JSON-LD : `MediaItem` n'a aucun
  compteur de votes, `popularity` est un nombre de favoris.
- **Une défaillance SEO ne casse jamais une page** : toute résolution et toute
  injection sont enveloppées ; en cas d'échec le HTML part inchangé.
- **Les URLs de fiches gardent leur type capitalisé** (`/media/Anime/123/`) —
  normaliser serait une migration d'URLs, hors périmètre.
- **Longueurs de copie** : titre ≤ 60 caractères suffixe compris, description
  entre 120 et 155 caractères.
- **Commandes.** Backend depuis la racine du worktree :
  `"<main>/.venv/Scripts/python.exe" -m pytest <chemin> -q` où `<main>` est
  `C:/Users/bahma/PycharmProjects/Projet solo/Double_scenario_Project`.
  Frontend depuis `frontend/` : `npx vitest run <chemin> --project unit`.
  Commits : `git -c core.autocrlf=false commit` (le hook lint-staged boucle
  sinon sur les fins de ligne).

## Structure des fichiers

| Fichier | Responsabilité |
| --- | --- |
| `backend/api/animetix/seo/__init__.py` | Façade : ré-exporte `resolve`, `render_head`, `inject` |
| `backend/api/animetix/seo/metadata.py` | `PageMetadata`, constantes de site, URLs absolues |
| `backend/api/animetix/seo/table.py` | Lecture mémoïsée des locales, repli composé |
| `backend/api/animetix/seo/media.py` | Résolution d'une fiche, nettoyage du synopsis, JSON-LD |
| `backend/api/animetix/seo/resolver.py` | `resolve()`, normalisation du chemin, `ALIASES` |
| `backend/api/animetix/seo/render.py` | `render_head()`, `inject()` |
| `frontend/src/seo/path.ts` | Langue dans l'URL, préfixes — définition unique |
| `frontend/src/seo/table.ts` | Accès à la table i18next + repli composé |
| `frontend/src/seo/resolve.ts` | Miroir TypeScript de `resolve()` |
| `frontend/src/seo/serverTags.ts` | Retrait des nœuds `data-seo="server"` |
| `frontend/src/seo/PageMeta.tsx` | Balises des pages statiques, monté dans `Layout` |
| `frontend/src/seo/MediaMeta.tsx` | Balises + JSON-LD d'une fiche |
| `frontend/src/i18n/pathLanguageDetector.ts` | Détecteur i18next lisant l'URL |

Le design annonçait un module `seo.py` unique ; il est livré en **paquet** parce
que l'ensemble pèse ~400 lignes et que ce dépôt vient de découper deux fichiers
de 839 et 239 lignes pour cette raison exacte.

---

### Task 1: Fondations — `PageMetadata`, URLs absolues, rendu du bloc

**Files:**

- Create: `backend/api/animetix/seo/__init__.py`
- Create: `backend/api/animetix/seo/metadata.py`
- Create: `backend/api/animetix/seo/render.py`
- Create: `frontend/public/img/og-default.png`
- Test: `tests/api/test_seo_render.py`

**Interfaces:**

- Consumes: `settings.SITE_DOMAIN` (existe déjà, `settings.py:243`).
- Produces: `PageMetadata` (dataclass gelée), `absolute_url(path) -> str`,
  `LANGUAGES`, `DEFAULT_LANGUAGE`, `SITE_NAME`, `DEFAULT_OG_IMAGE`,
  `render_head(meta: PageMetadata) -> str`.

- [ ] **Step 1: Écrire le test qui échoue**

`tests/api/test_seo_render.py` :

```python
import json

from animetix.seo.metadata import PageMetadata, absolute_url
from animetix.seo.render import render_head


def _meta(**overrides):
    base = dict(
        title="Explorer le catalogue — Animetix",
        description="Parcourez plus de six mille animes, mangas et films.",
        canonical="https://animetix.xyz/fr/explore/",
        alternates={
            "fr": "https://animetix.xyz/fr/explore/",
            "en": "https://animetix.xyz/en/explore/",
            "x-default": "https://animetix.xyz/fr/explore/",
        },
    )
    base.update(overrides)
    return PageMetadata(**base)


def test_absolute_url_forces_https_and_the_configured_domain():
    assert absolute_url("/fr/explore/") == "https://animetix.xyz/fr/explore/"


def test_every_rendered_node_is_marked_as_coming_from_the_server():
    html = render_head(_meta())
    # Le marqueur est le seul moyen pour le client de savoir quoi retirer.
    assert html.count('data-seo="server"') == html.count("<")


def test_the_block_carries_title_description_canonical_and_alternates():
    html = render_head(_meta())
    assert "<title data-seo=\"server\">Explorer le catalogue — Animetix</title>" in html
    assert 'name="description" content="Parcourez plus de six mille animes, mangas et films."' in html
    assert 'rel="canonical" href="https://animetix.xyz/fr/explore/"' in html
    assert 'rel="alternate" hreflang="en" href="https://animetix.xyz/en/explore/"' in html
    assert 'rel="alternate" hreflang="x-default" href="https://animetix.xyz/fr/explore/"' in html


def test_open_graph_and_twitter_cards_are_emitted():
    html = render_head(_meta())
    assert 'property="og:title" content="Explorer le catalogue — Animetix"' in html
    assert 'property="og:url" content="https://animetix.xyz/fr/explore/"' in html
    assert 'property="og:type" content="website"' in html
    assert 'name="twitter:card" content="summary_large_image"' in html


def test_a_quote_in_the_title_cannot_break_out_of_the_attribute():
    html = render_head(_meta(title='Le "Nexus" & moi'))
    assert 'content="Le &quot;Nexus&quot; &amp; moi"' in html
    assert 'content="Le "Nexus"' not in html


def test_json_ld_is_embedded_and_cannot_close_its_own_script_tag():
    payload = {"@context": "https://schema.org", "@type": "TVSeries", "name": "</script><script>x"}
    html = render_head(_meta(jsonld=[payload]))
    assert '<script data-seo="server" type="application/ld+json">' in html
    # Une seule fermeture de script : celle que nous écrivons.
    assert html.count("</script>") == 1
    body = html.split('type="application/ld+json">')[1].split("</script>")[0]
    assert json.loads(body)["name"] == "</script><script>x"
```

- [ ] **Step 2: Lancer le test et vérifier qu'il échoue**

Run: `"<main>/.venv/Scripts/python.exe" -m pytest tests/api/test_seo_render.py -q`
Expected: FAIL — `ModuleNotFoundError: No module named 'animetix.seo'`

- [ ] **Step 3: Écrire `metadata.py`**

```python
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
```

- [ ] **Step 4: Écrire `render.py`**

```python
"""Rendu du bloc ``<head>`` injecté par le serveur."""

import json

from django.utils.html import escape

from .metadata import DEFAULT_OG_IMAGE, SITE_NAME, PageMetadata, absolute_url

MARKER = 'data-seo="server"'


def _meta(attr: str, name: str, content: str) -> str:
    return f'<meta {MARKER} {attr}="{escape(name)}" content="{escape(content)}">'


def render_head(meta: PageMetadata) -> str:
    """Rend le bloc. Chaque nœud porte le marqueur : c'est lui, et lui seul,
    qui permet au client de retirer ce que le serveur a posé (sans quoi React 19
    ajoute ses propres balises SANS effacer les nôtres, et c'est la première
    ``<title>`` — la nôtre — qui l'emporte)."""
    image = meta.image or absolute_url(DEFAULT_OG_IMAGE)
    tags = [
        f"<title {MARKER}>{escape(meta.title)}</title>",
        _meta("name", "description", meta.description),
        _meta("name", "robots", meta.robots),
        f'<link {MARKER} rel="canonical" href="{escape(meta.canonical)}">',
    ]
    tags += [
        f'<link {MARKER} rel="alternate" hreflang="{escape(code)}" href="{escape(url)}">'
        for code, url in meta.alternates.items()
    ]
    tags += [
        _meta("property", "og:site_name", SITE_NAME),
        _meta("property", "og:title", meta.title),
        _meta("property", "og:description", meta.description),
        _meta("property", "og:url", meta.canonical),
        _meta("property", "og:type", meta.og_type),
        _meta("property", "og:image", image),
        _meta("name", "twitter:card", "summary_large_image"),
        _meta("name", "twitter:title", meta.title),
        _meta("name", "twitter:description", meta.description),
        _meta("name", "twitter:image", image),
    ]
    for block in meta.jsonld:
        # `<` est échappé en \u003c : sans ça une chaîne contenant `</script>`
        # refermerait la balise et le reste deviendrait du HTML exécutable.
        payload = json.dumps(block, ensure_ascii=False).replace("<", "\\u003c")
        tags.append(
            f'<script {MARKER} type="application/ld+json">{payload}</script>'
        )
    return "\n    ".join(tags)
```

- [ ] **Step 5: Écrire la façade `__init__.py`**

```python
"""Métadonnées de page injectées par le serveur et rejouées par le client."""

from .metadata import LANGUAGES, DEFAULT_LANGUAGE, PageMetadata, absolute_url
from .render import render_head

__all__ = [
    "LANGUAGES",
    "DEFAULT_LANGUAGE",
    "PageMetadata",
    "absolute_url",
    "render_head",
]
```

- [ ] **Step 6: Lancer le test et vérifier qu'il passe**

Run: `"<main>/.venv/Scripts/python.exe" -m pytest tests/api/test_seo_render.py -q`
Expected: PASS (7 tests)

- [ ] **Step 7: Produire l'image Open Graph par défaut**

Créer `frontend/public/img/og-default.png` en **1200×630**, dérivée de
`frontend/public/img/hero.png` recadrée à ce ratio, avec le logo de
`frontend/public/img/logo/` posé dessus. Vérifier les dimensions :

```bash
node -e "const b=require('fs').readFileSync('frontend/public/img/og-default.png');console.log(b.readUInt32BE(16)+'x'+b.readUInt32BE(20))"
```

Expected: `1200x630`

- [ ] **Step 8: Commit**

```bash
git add backend/api/animetix/seo/ tests/api/test_seo_render.py frontend/public/img/og-default.png
git -c core.autocrlf=false commit -m "feat(seo): PageMetadata et rendu du bloc <head>"
```

---

### Task 2: La table de locales et le repli composé

**Files:**

- Create: `backend/api/animetix/seo/table.py`
- Modify: `backend/api/animetix_project/settings.py` (ajout d'un setting)
- Modify: `frontend/public/locales/fr/translation.json`
- Modify: `frontend/public/locales/en/translation.json`
- Test: `tests/api/test_seo_table.py`

**Interfaces:**

- Consumes: `PageMetadata`, `SITE_NAME` (Task 1).
- Produces: `load_table(lang) -> dict`, `lookup(path, lang) -> tuple[str, str]`
  rendant `(titre, description)` — de la table si la clé existe, composé sinon.

- [ ] **Step 1: Écrire le test qui échoue**

`tests/api/test_seo_table.py` :

```python
from animetix.seo.table import load_table, lookup


def test_the_table_is_read_from_the_frontend_locales():
    table = load_table("fr")
    assert "/explore/" in table
    assert table["/explore/"]["title"]


def test_a_declared_path_returns_its_written_copy():
    title, description = lookup("/explore/", "fr")
    assert title == load_table("fr")["/explore/"]["title"]
    assert description == load_table("fr")["/explore/"]["description"]


def test_the_two_languages_do_not_return_the_same_copy():
    assert lookup("/explore/", "fr") != lookup("/explore/", "en")


def test_an_undeclared_path_composes_a_distinct_title_from_its_last_segment():
    title, _ = lookup("/lab/liquid-neural-networks/", "fr")
    assert title == "Liquid Neural Networks — Animetix"


def test_the_composed_description_depends_on_the_section_not_on_the_page():
    _, lab = lookup("/lab/quantum/", "fr")
    _, other_lab = lookup("/lab/synaptic/", "fr")
    _, social = lookup("/social/nexus/", "fr")
    assert lab == other_lab          # même section, même phrase
    assert lab != social             # sections différentes, phrases différentes
    assert len(lab) >= 60


def test_the_home_path_has_no_segment_to_compose_from():
    title, _ = lookup("/", "en")
    assert title == "Animetix"


def test_the_table_is_read_once_and_memoised(tmp_path, monkeypatch):
    first = load_table("fr")
    assert load_table("fr") is first
```

- [ ] **Step 2: Lancer le test et vérifier qu'il échoue**

Run: `"<main>/.venv/Scripts/python.exe" -m pytest tests/api/test_seo_table.py -q`
Expected: FAIL — `ModuleNotFoundError: No module named 'animetix.seo.table'`

- [ ] **Step 3: Ajouter le setting**

Dans `backend/api/animetix_project/settings.py`, juste après `SITE_DOMAIN`
(ligne 243) :

```python
# Les chaînes SEO vivent dans les locales du frontend : une seule source pour
# Django et pour React. `frontend/public/` (la source) plutôt que
# `frontend/dist/` (le produit de build), pour que les tests tournent sans build.
SEO_LOCALES_DIR = env(
    "SEO_LOCALES_DIR",
    default=os.path.join(PROJECT_ROOT, "frontend", "public", "locales"),
)
```

- [ ] **Step 4: Écrire `table.py`**

```python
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
```

- [ ] **Step 5: Semer le namespace `seo` dans les deux locales**

Ajouter à la racine de `frontend/public/locales/fr/translation.json` :

```json
"seo": {
  "_fallback": {
    "default": "Animetix explore l'animation japonaise par le jeu, le graphe de connaissances et l'intelligence artificielle ouverte.",
    "lab": "Un laboratoire ouvert d'Animetix : une expérience d'intelligence artificielle appliquée à l'animation japonaise, utilisable directement dans le navigateur.",
    "game": "Un jeu Animetix autour de l'animation japonaise : devinez, comparez et affrontez la communauté sur un catalogue de plusieurs milliers d'œuvres.",
    "games": "Les jeux Animetix autour de l'animation japonaise : devinettes, duels et défis quotidiens sur un catalogue de plusieurs milliers d'œuvres.",
    "social": "L'espace communautaire d'Animetix : clubs, classements, mémoire partagée et transparence sur les modèles qui font tourner le site.",
    "explore": "Explorez le catalogue Animetix : animes, mangas et films, leurs studios, leurs thèmes et les liens qui les relient.",
    "search": "La recherche Animetix : interrogez le catalogue par titre, par thème ou en langage naturel, sur plusieurs milliers d'œuvres.",
    "graph": "Le graphe de connaissances Animetix : œuvres, personnages, studios et les relations qui les tiennent ensemble.",
    "research": "Les travaux publics d'Animetix : méthodes, mesures et jeux de données ouverts sur l'animation japonaise."
  },
  "/explore/": {
    "title": "Explorer le catalogue — Animetix",
    "description": "Parcourez des milliers d'animes, mangas et films : studios, thèmes, notes et œuvres reliées, sans compte ni installation."
  }
}
```

Et dans `frontend/public/locales/en/translation.json`, **les mêmes clés** :

```json
"seo": {
  "_fallback": {
    "default": "Animetix explores Japanese animation through games, a knowledge graph and open artificial intelligence.",
    "lab": "An open Animetix laboratory: an artificial intelligence experiment applied to Japanese animation, running straight in the browser.",
    "game": "An Animetix game about Japanese animation: guess, compare and take on the community across thousands of titles.",
    "games": "Animetix games about Japanese animation: guessing games, duels and daily challenges across thousands of titles.",
    "social": "The Animetix community space: clubs, leaderboards, shared memory and full transparency on the models behind the site.",
    "explore": "Explore the Animetix catalogue: anime, manga and films, their studios, their themes and the links between them.",
    "search": "Animetix search: query the catalogue by title, by theme or in plain language, across thousands of titles.",
    "graph": "The Animetix knowledge graph: works, characters, studios and the relationships that hold them together.",
    "research": "Animetix's public work: methods, measurements and open datasets on Japanese animation."
  },
  "/explore/": {
    "title": "Explore the catalogue — Animetix",
    "description": "Browse thousands of anime, manga and films: studios, themes, ratings and related works — no account, no install."
  }
}
```

- [ ] **Step 6: Lancer le test et vérifier qu'il passe**

Run: `"<main>/.venv/Scripts/python.exe" -m pytest tests/api/test_seo_table.py -q`
Expected: PASS (7 tests)

- [ ] **Step 7: Commit**

```bash
git add backend/api/animetix/seo/table.py backend/api/animetix_project/settings.py frontend/public/locales tests/api/test_seo_table.py
git -c core.autocrlf=false commit -m "feat(seo): table de locales et repli compose par section"
```

---

### Task 3: Le résolveur — chemins statiques, alias, liste blanche

**Files:**

- Create: `backend/api/animetix/seo/resolver.py`
- Modify: `backend/api/animetix/seo/__init__.py`
- Test: `tests/api/test_seo_resolver.py`

**Interfaces:**

- Consumes: `PageMetadata`, `absolute_url`, `LANGUAGES`, `DEFAULT_LANGUAGE`
  (Task 1) ; `lookup` (Task 2) ; `sitemaps.STATIC_PATHS`, `sitemaps.EXCLUDED_PATHS`.
- Produces: `resolve(path: str, lang: str) -> PageMetadata`,
  `split_language(path) -> tuple[str, str]`, `ALIASES: dict[str, str]`.

- [ ] **Step 1: Écrire le test qui échoue**

`tests/api/test_seo_resolver.py` :

```python
import pytest

from animetix.seo.resolver import ALIASES, resolve, split_language
from animetix.sitemaps import EXCLUDED_PATHS, STATIC_PATHS


@pytest.mark.parametrize(
    "given,expected",
    [
        ("/fr/explore/", ("fr", "/explore/")),
        ("/en/explore/", ("en", "/explore/")),
        ("/fr/", ("fr", "/")),
        ("/explore/", ("fr", "/explore/")),   # sans préfixe : langue par défaut
    ],
)
def test_the_language_prefix_is_split_off_the_path(given, expected):
    assert split_language(given) == expected


def test_a_declared_page_is_indexable_and_canonical_to_itself():
    meta = resolve("/fr/explore/", "fr")
    assert meta.robots == "index,follow"
    assert meta.canonical == "https://animetix.xyz/fr/explore/"


def test_both_languages_are_declared_as_alternates_with_x_default_on_french():
    meta = resolve("/en/explore/", "en")
    assert meta.alternates == {
        "fr": "https://animetix.xyz/fr/explore/",
        "en": "https://animetix.xyz/en/explore/",
        "x-default": "https://animetix.xyz/fr/explore/",
    }


def test_an_undeclared_path_is_noindex_by_default():
    # Liste blanche : ce qui n'est pas déclaré n'est pas indexé. Une page
    # ajoutée demain est privée tant que personne ne l'a déclarée.
    meta = resolve("/fr/notifications/", "fr")
    assert meta.robots == "noindex,follow"


def test_every_static_path_resolves_as_indexable():
    for path in STATIC_PATHS:
        assert resolve(f"/fr{path}", "fr").robots == "index,follow", path


def test_an_alias_points_its_canonical_at_the_real_page():
    meta = resolve("/fr/power-station/", "fr")
    assert meta.canonical == "https://animetix.xyz/fr/pricing/"
    # Un alias transfère le signal ; il ne le jette pas.
    assert meta.robots == "index,follow"


def test_alias_targets_are_real_pages_and_aliases_are_known_exclusions():
    for alias, target in ALIASES.items():
        assert target in STATIC_PATHS, alias
        assert alias in EXCLUDED_PATHS, alias


def test_an_unknown_path_still_returns_usable_metadata():
    meta = resolve("/fr/this/does/not/exist/", "fr")
    assert meta.title
    assert meta.description
    assert meta.robots == "noindex,follow"
```

- [ ] **Step 2: Lancer le test et vérifier qu'il échoue**

Run: `"<main>/.venv/Scripts/python.exe" -m pytest tests/api/test_seo_resolver.py -q`
Expected: FAIL — `ModuleNotFoundError: No module named 'animetix.seo.resolver'`

- [ ] **Step 3: Écrire `resolver.py`**

```python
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
```

- [ ] **Step 4: Étendre la façade**

Dans `backend/api/animetix/seo/__init__.py`, ajouter :

```python
from .resolver import ALIASES, resolve, split_language
```

et ajouter `"ALIASES"`, `"resolve"`, `"split_language"` à `__all__`.

- [ ] **Step 5: Lancer le test et vérifier qu'il passe**

Run: `"<main>/.venv/Scripts/python.exe" -m pytest tests/api/test_seo_resolver.py -q`
Expected: PASS (11 tests — le `parametrize` en compte 4)

- [ ] **Step 6: Commit**

```bash
git add backend/api/animetix/seo/ tests/api/test_seo_resolver.py
git -c core.autocrlf=false commit -m "feat(seo): resolveur de chemin, alias et liste blanche noindex"
```

---

### Task 4: Les fiches — lookup, nettoyage du synopsis, JSON-LD

**Files:**

- Create: `backend/api/animetix/seo/media.py`
- Test: `tests/api/test_seo_media.py`

**Interfaces:**

- Consumes: `PageMetadata`, `absolute_url` (Task 1) ; `MediaItem`
  (`animetix.models.catalog`).
- Produces: `resolve_media(canonical_path: str, lang: str) -> PageMetadata | None`
  (rend `None` si le chemin n'est pas une fiche), `clean_synopsis(raw, limit=155) -> str`,
  `MEDIA_PATH_RE`.

**Note :** `resolve_media` est écrite ici mais déjà importée par Task 3. Les deux
tâches se relisent ensemble ; si Task 3 est implémentée d'abord, ses tests
échouent tant que ce fichier n'existe pas.

- [ ] **Step 1: Écrire le test qui échoue**

`tests/api/test_seo_media.py` :

```python
import json

import pytest

from animetix.models.catalog import MediaItem
from animetix.seo.media import clean_synopsis, resolve_media


@pytest.fixture
def work(db):
    return MediaItem.objects.create(
        external_id="21",
        media_type="Anime",
        title="One Piece",
        title_english="One Piece",
        synopsis_fr="Gol D. Roger était connu comme le <b>Roi des Pirates</b>.",
        synopsis_en="Gol D. Roger was known as the <b>Pirate King</b>.",
        image_url="https://cdn.example.org/onepiece.jpg",
        release_year=1999,
        rating=87.0,
        popularity=1200.0,
        metadata={"genres": ["Action", "Adventure"]},
    )


def test_a_path_that_is_not_a_media_page_returns_none():
    assert resolve_media("/explore/", "fr") is None


def test_a_missing_work_returns_none_rather_than_raising(db):
    assert resolve_media("/media/Anime/999999/", "fr") is None


def test_the_title_and_synopsis_follow_the_requested_language(work):
    assert "Roi des Pirates" in resolve_media("/media/Anime/21/", "fr").description
    assert "Pirate King" in resolve_media("/media/Anime/21/", "en").description


def test_html_is_stripped_from_the_synopsis(work):
    assert "<b>" not in resolve_media("/media/Anime/21/", "fr").description


def test_the_description_is_truncated_on_a_word_boundary():
    cleaned = clean_synopsis("mot " * 100, limit=40)
    assert len(cleaned) <= 41          # 40 + le caractère de troncature
    assert not cleaned.rstrip("…").endswith("mo")


def test_the_cover_becomes_the_share_image(work):
    assert resolve_media("/media/Anime/21/", "fr").image == "https://cdn.example.org/onepiece.jpg"


def test_the_canonical_keeps_the_capitalised_type_the_app_produces(work):
    meta = resolve_media("/media/Anime/21/", "fr")
    assert meta.canonical == "https://animetix.xyz/fr/media/Anime/21/"


@pytest.mark.parametrize(
    "media_type,expected",
    [("Anime", "TVSeries"), ("Movie", "Movie"), ("Manga", "Book")],
)
def test_each_media_type_maps_to_its_schema_org_type(db, media_type, expected):
    MediaItem.objects.create(external_id="7", media_type=media_type, title="X")
    meta = resolve_media(f"/media/{media_type}/7/", "fr")
    types = [block["@type"] for block in meta.jsonld]
    assert expected in types
    assert "BreadcrumbList" in types


def test_no_aggregate_rating_is_ever_emitted(work):
    # MediaItem n'a AUCUN compteur de votes : `popularity` compte des favoris.
    # Publier une note agrégée sans ratingCount fabriquerait une donnée.
    payload = json.dumps(resolve_media("/media/Anime/21/", "fr").jsonld)
    assert "aggregateRating" not in payload
    assert "ratingValue" not in payload


def test_the_resolution_is_cached_per_path_and_language(work, django_assert_num_queries):
    resolve_media("/media/Anime/21/", "fr")
    with django_assert_num_queries(0):
        resolve_media("/media/Anime/21/", "fr")
```

- [ ] **Step 2: Lancer le test et vérifier qu'il échoue**

Run: `"<main>/.venv/Scripts/python.exe" -m pytest tests/api/test_seo_media.py -q`
Expected: FAIL — `ModuleNotFoundError: No module named 'animetix.seo.media'`

- [ ] **Step 3: Écrire `media.py`**

```python
"""Métadonnées d'une fiche d'œuvre, tirées de la base."""

import html
import re

from django.core.cache import cache

from .metadata import PageMetadata, absolute_url

MEDIA_PATH_RE = re.compile(r"^/media/(?P<media_type>[^/]+)/(?P<external_id>[^/]+)/$")

SCHEMA_TYPES = {"Anime": "TVSeries", "Movie": "Movie", "Manga": "Book"}
OG_TYPES = {"Anime": "video.tv_show", "Movie": "video.movie", "Manga": "book"}

TAG_RE = re.compile(r"<[^>]+>")
WHITESPACE_RE = re.compile(r"\s+")
CACHE_TTL = 3600


def clean_synopsis(raw: str, limit: int = 155) -> str:
    """Les synopsis AniList portent du HTML (`<br>`, `<i>`) et des entités."""
    if not raw:
        return ""
    text = WHITESPACE_RE.sub(" ", html.unescape(TAG_RE.sub(" ", raw))).strip()
    if len(text) <= limit:
        return text
    cut = text[:limit].rsplit(" ", 1)[0].rstrip(" ,;:.")
    return f"{cut}…"


def _titles(item, lang):
    if lang == "en":
        return item.title_english or item.title
    return item.title


def _descriptions(item, lang):
    if lang == "en":
        raw = item.synopsis_en or item.synopsis_fr or item.description
    else:
        raw = item.synopsis_fr or item.synopsis_en or item.description
    return clean_synopsis(raw or "")


def _jsonld(item, title, description, canonical, lang):
    schema_type = SCHEMA_TYPES.get(item.media_type, "CreativeWork")
    work = {
        "@context": "https://schema.org",
        "@type": schema_type,
        "name": title,
        "url": canonical,
    }
    if description:
        work["description"] = description
    if item.image_url:
        work["image"] = item.image_url
    if item.release_year:
        work["datePublished"] = str(item.release_year)
    genres = (item.metadata or {}).get("genres") or []
    if genres:
        work["genre"] = genres
    # Pas d'aggregateRating : aucun compteur d'avis n'existe dans le modèle.
    breadcrumb = {
        "@context": "https://schema.org",
        "@type": "BreadcrumbList",
        "itemListElement": [
            {
                "@type": "ListItem",
                "position": 1,
                "name": "Animetix",
                "item": absolute_url(f"/{lang}/"),
            },
            {
                "@type": "ListItem",
                "position": 2,
                "name": item.media_type,
                "item": absolute_url(f"/{lang}/explore/"),
            },
            {"@type": "ListItem", "position": 3, "name": title, "item": canonical},
        ],
    }
    return [work, breadcrumb]


def _build(media_type: str, external_id: str, lang: str):
    from animetix.models.catalog import MediaItem

    item = (
        MediaItem.objects.filter(media_type=media_type, external_id=external_id)
        .only(
            "external_id",
            "media_type",
            "title",
            "title_english",
            "synopsis_fr",
            "synopsis_en",
            "description",
            "image_url",
            "release_year",
            "metadata",
        )
        .first()
    )
    if item is None:
        return None

    title = _titles(item, lang)
    description = _descriptions(item, lang)
    path = f"/media/{media_type}/{external_id}/"
    canonical = absolute_url(f"/{lang}{path}")
    alternates = {
        "fr": absolute_url(f"/fr{path}"),
        "en": absolute_url(f"/en{path}"),
    }
    alternates["x-default"] = alternates["fr"]
    return PageMetadata(
        title=f"{title} — Animetix",
        description=description,
        canonical=canonical,
        alternates=alternates,
        image=item.image_url or "",
        og_type=OG_TYPES.get(media_type, "website"),
        jsonld=_jsonld(item, title, description, canonical, lang),
    )


def resolve_media(canonical_path: str, lang: str):
    """``PageMetadata`` d'une fiche, ou ``None`` si le chemin n'en est pas une."""
    match = MEDIA_PATH_RE.match(canonical_path)
    if not match:
        return None
    media_type = match.group("media_type")
    external_id = match.group("external_id")
    key = f"seo:media:{lang}:{media_type}:{external_id}"
    cached = cache.get(key)
    if cached is not None:
        return cached or None
    built = _build(media_type, external_id, lang)
    # On cache aussi l'absence : un identifiant inexistant ne doit pas rejouer
    # la requête à chaque passage de robot.
    cache.set(key, built or False, CACHE_TTL)
    return built
```

- [ ] **Step 4: Lancer le test et vérifier qu'il passe**

Run: `"<main>/.venv/Scripts/python.exe" -m pytest tests/api/test_seo_media.py -q`
Expected: PASS (12 tests)

- [ ] **Step 5: Vérifier que Task 3 passe désormais aussi**

Run: `"<main>/.venv/Scripts/python.exe" -m pytest tests/api/test_seo_resolver.py -q`
Expected: PASS

- [ ] **Step 6: Commit**

```bash
git add backend/api/animetix/seo/media.py tests/api/test_seo_media.py
git -c core.autocrlf=false commit -m "feat(seo): metadonnees de fiche, nettoyage du synopsis et JSON-LD sans note agregee"
```

---

### Task 5: L'injection dans `spa_view`

**Files:**

- Modify: `backend/api/animetix/seo/render.py`
- Modify: `backend/api/animetix/views/spa.py`
- Test: `tests/api/test_seo_injection.py`

**Interfaces:**

- Consumes: `render_head` (Task 1), `resolve` (Task 3).
- Produces: `inject(html: str, meta: PageMetadata, lang: str) -> str`.

- [ ] **Step 1: Écrire le test qui échoue**

`tests/api/test_seo_injection.py` :

```python
import copy

import pytest

from animetix.seo.metadata import PageMetadata
from animetix.seo.render import inject

SHELL = '<!DOCTYPE html>\n<html lang="fr">\n  <head>\n    <title>Animetix</title>\n  </head>\n  <body></body>\n</html>'


@pytest.fixture
def spa_shell(tmp_path, settings):
    """Fournit un `index.html` au chargeur de gabarits.

    `TEMPLATES[0]["DIRS"]` pointe sur `frontend/dist`, qui est un ARTEFACT DE
    BUILD : absent de tout checkout frais, donc de la CI comme d'un worktree.
    Sans cette fixture, tout test passant par `spa_view` lève
    `TemplateDoesNotExist` — un échec d'environnement qu'on prendrait pour un
    échec de code. Django réinitialise ses moteurs sur le signal
    `setting_changed`, il n'y a rien à vider à la main.
    """
    (tmp_path / "index.html").write_text(SHELL, encoding="utf-8")
    templates = copy.deepcopy(settings.TEMPLATES)
    templates[0]["DIRS"] = [str(tmp_path)]
    settings.TEMPLATES = templates


def _meta():
    return PageMetadata(
        title="T",
        description="D",
        canonical="https://animetix.xyz/en/explore/",
        alternates={},
    )


def test_the_block_lands_inside_the_head():
    out = inject(SHELL, _meta(), "en")
    assert out.index('data-seo="server"') < out.index("</head>")


def test_the_html_lang_attribute_follows_the_url_language():
    assert '<html lang="en">' in inject(SHELL, _meta(), "en")
    assert '<html lang="fr">' not in inject(SHELL, _meta(), "en")


def test_a_shell_without_a_head_marker_is_served_untouched():
    broken = "<html><body>no head here</body></html>"
    assert inject(broken, _meta(), "fr") == broken


def test_a_failure_inside_the_block_never_costs_the_page(monkeypatch):
    monkeypatch.setattr(
        "animetix.seo.render.render_head",
        lambda meta: (_ for _ in ()).throw(RuntimeError("boom")),
    )
    assert inject(SHELL, _meta(), "fr") == SHELL


@pytest.mark.django_db
def test_the_spa_response_carries_exactly_one_title(client, spa_shell):
    body = client.get("/fr/explore/").content.decode()
    assert body.count("<title") == 1


@pytest.mark.django_db
def test_a_private_route_is_served_noindex(client, spa_shell):
    body = client.get("/fr/notifications/").content.decode()
    assert 'name="robots" content="noindex,follow"' in body


@pytest.mark.django_db
def test_a_real_work_is_announced_with_its_own_title_and_cover(client, spa_shell):
    from animetix.models.catalog import MediaItem

    MediaItem.objects.create(
        external_id="21",
        media_type="Anime",
        title="One Piece",
        synopsis_fr="Un équipage de pirates.",
        image_url="https://cdn.example.org/onepiece.jpg",
    )
    body = client.get("/fr/media/Anime/21/").content.decode()
    assert 'property="og:title" content="One Piece — Animetix"' in body
    assert 'property="og:image" content="https://cdn.example.org/onepiece.jpg"' in body
```

- [ ] **Step 2: Lancer le test et vérifier qu'il échoue**

Run: `"<main>/.venv/Scripts/python.exe" -m pytest tests/api/test_seo_injection.py -q`
Expected: FAIL — `ImportError: cannot import name 'inject'`

- [ ] **Step 3: Ajouter `inject()` à `render.py`**

En tête du fichier :

```python
import logging

logger = logging.getLogger(__name__)

HTML_LANG_RE = re.compile(r"<html([^>]*?)\slang=\"[^\"]*\"")
```

(et `import re` avec les autres imports)

En fin de fichier :

```python
def inject(html_document: str, meta: PageMetadata, lang: str) -> str:
    """Réécrit ``<html lang>`` et insère le bloc avant ``</head>``.

    Si un marqueur manque ou si le rendu lève, le document part **inchangé** :
    un défaut de référencement ne doit jamais rendre une page blanche.
    """
    try:
        if "</head>" not in html_document:
            return html_document
        document = HTML_LANG_RE.sub(
            lambda match: f'<html{match.group(1)} lang="{lang}"', html_document, count=1
        )
        block = render_head(meta)
        return document.replace("</head>", f"    {block}\n  </head>", 1)
    except Exception:  # pragma: no cover - filet, testé par monkeypatch
        logger.exception("Injection SEO impossible, page servie sans métadonnées")
        return html_document
```

- [ ] **Step 4: Brancher `spa_view`**

Remplacer l'intégralité de `backend/api/animetix/views/spa.py` :

```python
import logging

from django.http import HttpResponse
from django.template import loader
from django.utils.translation import get_language

from ..seo import inject, resolve

logger = logging.getLogger(__name__)


def spa_view(request, path=None):
    """Sert l'application React, `<head>` renseigné pour les robots.

    Les robots de partage (Discord, Twitter, Facebook…) n'exécutent aucun
    JavaScript : sans cette injection ils ne voient qu'une coquille vide. Le
    client retire ensuite les nœuds `data-seo="server"` et pose les siens.
    """
    document = loader.render_to_string("index.html", request=request)
    language = get_language() or "fr"
    try:
        document = inject(document, resolve(request.path, language), language)
    except Exception:  # pragma: no cover - filet
        logger.exception("Résolution SEO impossible pour %s", request.path)
    return HttpResponse(document)
```

Puis ajouter `from .render import inject` dans `seo/__init__.py` et `"inject"`
dans son `__all__`.

- [ ] **Step 5: Lancer le test et vérifier qu'il passe**

Run: `"<main>/.venv/Scripts/python.exe" -m pytest tests/api/test_seo_injection.py -q`
Expected: PASS (7 tests)

- [ ] **Step 6: Vérifier que rien d'existant ne casse**

Run: `"<main>/.venv/Scripts/python.exe" -m pytest tests/api/test_sitemap.py tests/api/test_seo_render.py tests/api/test_seo_table.py tests/api/test_seo_resolver.py tests/api/test_seo_media.py -q`
Expected: PASS

- [ ] **Step 7: Commit**

```bash
git add backend/api/animetix/seo/ backend/api/animetix/views/spa.py tests/api/test_seo_injection.py
git -c core.autocrlf=false commit -m "feat(seo): injection du bloc <head> dans la coquille servie par Django"
```

---

### Task 6: Garde de couverture des clés et fixture partagée

**Files:**

- Create: `tests/fixtures/seo_expectations.json`
- Test: `tests/api/test_seo_coverage.py`

**Interfaces:**

- Consumes: `load_table` (Task 2), `resolve` (Task 3),
  `sitemaps.STATIC_PATHS`.
- Produces: `tests/fixtures/seo_expectations.json` — contrat commun aux deux
  suites, consommé côté TypeScript par Task 11.

- [ ] **Step 1: Écrire la fixture partagée**

`tests/fixtures/seo_expectations.json` — **aucun chemin du palier 1 n'y figure**,
pour que la rédaction de la copie (Task 12) ne la périme pas. Elle ne fixe que
ce qui est *calculé* : composition du repli, alias, liste blanche.

```json
{
  "_comment": "Contrat partage entre tests/api/test_seo_coverage.py et frontend/src/seo/__tests__/parity.test.ts. Ne contient QUE des chemins dont la sortie est calculee, jamais redigee.",
  "cases": [
    {
      "path": "/lab/liquid-neural-networks/",
      "lang": "fr",
      "title": "Liquid Neural Networks — Animetix",
      "robots": "index,follow"
    },
    {
      "path": "/lab/quantum/",
      "lang": "en",
      "title": "Quantum — Animetix",
      "robots": "index,follow"
    },
    {
      "path": "/notifications/",
      "lang": "fr",
      "title": "Notifications — Animetix",
      "robots": "noindex,follow"
    },
    {
      "path": "/power-station/",
      "lang": "fr",
      "canonical": "https://animetix.xyz/fr/pricing/",
      "robots": "index,follow"
    },
    {
      "path": "/this/does/not/exist/",
      "lang": "en",
      "title": "Exist — Animetix",
      "robots": "noindex,follow"
    }
  ]
}
```

- [ ] **Step 2: Écrire le test qui échoue**

`tests/api/test_seo_coverage.py` :

```python
import json
import pathlib

import pytest

from animetix.seo.resolver import resolve
from animetix.seo.table import load_table
from animetix.sitemaps import STATIC_PATHS

FIXTURE = pathlib.Path(__file__).resolve().parents[1] / "fixtures" / "seo_expectations.json"
CASES = json.loads(FIXTURE.read_text(encoding="utf-8"))["cases"]


@pytest.mark.parametrize("lang", ["fr", "en"])
def test_every_seo_key_is_a_declared_static_path(lang):
    # Sens 1 : pas de copie orpheline, qui ne s'afficherait nulle part.
    keys = {key for key in load_table(lang) if not key.startswith("_")}
    assert keys - set(STATIC_PATHS) == set()


@pytest.mark.parametrize("lang", ["fr", "en"])
def test_the_fallback_sections_are_declared_in_both_languages(lang):
    assert load_table(lang).get("_fallback", {}).get("default")


def test_the_two_languages_declare_exactly_the_same_keys():
    assert set(load_table("fr")) == set(load_table("en"))


@pytest.mark.parametrize("case", CASES, ids=[c["path"] for c in CASES])
def test_the_shared_fixture_matches_the_python_resolver(case):
    meta = resolve(f"/{case['lang']}{case['path']}", case["lang"])
    for field in ("title", "robots", "canonical"):
        if field in case:
            assert getattr(meta, field) == case[field], field
```

**Note sur le sens 2** (chaque `STATIC_PATHS` a une entrée) : il n'est
volontairement **pas** asserté — le repli couvre les 45 pages du palier 2 par
construction, et l'exiger rendrait le test rouge dès son introduction, ce qui ne
retient aucune régression. C'est le même arbitrage que `NAMESPACES` dans
`translationCompleteness.test.ts`.

- [ ] **Step 3: Lancer le test et vérifier qu'il échoue puis passe**

Run: `"<main>/.venv/Scripts/python.exe" -m pytest tests/api/test_seo_coverage.py -q`
Expected: PASS directement si Tasks 2-3 sont correctes. **Si un cas échoue**, ne
pas modifier la fixture pour la faire correspondre : corriger le résolveur, ou
constater que la fixture décrit un comportement qu'on ne veut pas.

- [ ] **Step 4: Vérifier la fixture par mutation**

Changer temporairement `_compose_title` dans `table.py` pour rendre `"X"`, relancer.
Expected: 5 cas rouges. Remettre.

- [ ] **Step 5: Commit**

```bash
git add tests/fixtures/seo_expectations.json tests/api/test_seo_coverage.py
git -c core.autocrlf=false commit -m "test(seo): garde de couverture des cles et fixture partagee"
```

---

### Task 7: Le détecteur de langue lit l'URL

**Files:**

- Create: `frontend/src/seo/path.ts`
- Create: `frontend/src/i18n/pathLanguageDetector.ts`
- Modify: `frontend/src/i18n/config.ts`
- Test: `frontend/src/seo/__tests__/path.test.ts`

**Interfaces:**

- Produces: `LANGUAGES`, `DEFAULT_LANGUAGE`, `languageFromPath(pathname) -> 'fr' | 'en' | undefined`,
  `stripLanguage(pathname) -> string`, `swapLanguage(pathname, code) -> string`,
  `pathLanguageDetector` (détecteur i18next nommé `appPath`).

- [ ] **Step 1: Écrire le test qui échoue**

`frontend/src/seo/__tests__/path.test.ts` :

```ts
import { describe, expect, it } from 'vitest';
import { DEFAULT_LANGUAGE, languageFromPath, stripLanguage, swapLanguage } from '../path';

describe('langue dans le chemin', () => {
  it.each([
    ['/fr/explore/', 'fr'],
    ['/en/explore/', 'en'],
    ['/fr', 'fr'],
    ['/static/fr/explore/', 'fr'],
    ['/static/en/', 'en'],
  ])('lit %s comme %s', (pathname, expected) => {
    expect(languageFromPath(pathname)).toBe(expected);
  });

  it.each(['/explore/', '/', '/frozen/tundra/', '/static/frozen/'])(
    'ne trouve aucune langue dans %s',
    (pathname) => {
      // `frozen` commence par `fr` : le motif doit exiger une frontière.
      expect(languageFromPath(pathname)).toBeUndefined();
    },
  );

  it('retire le prefixe pour rendre la forme canonique', () => {
    expect(stripLanguage('/fr/explore/')).toBe('/explore/');
    expect(stripLanguage('/static/en/explore/')).toBe('/explore/');
    expect(stripLanguage('/explore/')).toBe('/explore/');
    expect(stripLanguage('/fr')).toBe('/');
  });

  it('echange le prefixe en preservant le reste du chemin', () => {
    expect(swapLanguage('/fr/media/Anime/21/', 'en')).toBe('/en/media/Anime/21/');
    expect(swapLanguage('/static/fr/explore/', 'en')).toBe('/static/en/explore/');
    expect(swapLanguage('/explore/', 'en')).toBe('/en/explore/');
  });

  it('a le francais pour langue par defaut', () => {
    expect(DEFAULT_LANGUAGE).toBe('fr');
  });
});
```

- [ ] **Step 2: Lancer le test et vérifier qu'il échoue**

Run (depuis `frontend/`): `npx vitest run src/seo/__tests__/path.test.ts --project unit`
Expected: FAIL — `Failed to resolve import "../path"`

- [ ] **Step 3: Écrire `path.ts`**

```ts
/**
 * Où vit la langue dans une URL — définition unique.
 *
 * Le détecteur i18next intégré (`lookupFromPathIndex`) ne convient pas : il lit
 * le premier segment, or en développement le chemin est `/static/fr/…` et le
 * premier segment vaut `static`. Ce motif est le même que celui de
 * `getBasename()` dans AppRouter.
 */
export const LANGUAGES = ['fr', 'en'] as const;
export type Language = (typeof LANGUAGES)[number];
export const DEFAULT_LANGUAGE: Language = 'fr';

const PREFIX = /^(\/static)?\/(fr|en)(?=\/|$)/;

export const languageFromPath = (pathname: string): Language | undefined =>
  (PREFIX.exec(pathname)?.[2] as Language | undefined) ?? undefined;

export const stripLanguage = (pathname: string): string => {
  const match = PREFIX.exec(pathname);
  if (!match) return pathname || '/';
  return pathname.slice(match[0].length) || '/';
};

export const swapLanguage = (pathname: string, code: Language): string => {
  const match = PREFIX.exec(pathname);
  const base = match?.[1] ?? '';
  const rest = stripLanguage(pathname);
  return `${base}/${code}${rest === '/' ? '/' : rest}`;
};
```

- [ ] **Step 4: Lancer le test et vérifier qu'il passe**

Run: `npx vitest run src/seo/__tests__/path.test.ts --project unit`
Expected: PASS (12 assertions réparties sur 5 cas)

- [ ] **Step 5: Écrire le détecteur**

`frontend/src/i18n/pathLanguageDetector.ts` :

```ts
import type { CustomDetector } from 'i18next-browser-languagedetector';
import { languageFromPath } from '../seo/path';

/** L'URL fait foi : sans ce détecteur, `navigator` passe avant `path` dans
 *  l'ordre par défaut d'i18next, et `/fr/` comme `/en/` servent la langue du
 *  navigateur — ce qui rendrait tout `hreflang` mensonger. */
export const pathLanguageDetector: CustomDetector = {
  name: 'appPath',
  lookup: () => languageFromPath(window.location.pathname),
};
```

- [ ] **Step 6: Brancher la configuration**

Remplacer le corps de `frontend/src/i18n/config.ts` :

```ts
import i18n from 'i18next';
import { initReactI18next } from 'react-i18next';
import LanguageDetector from 'i18next-browser-languagedetector';
import HttpApi from 'i18next-http-backend';
import { pathLanguageDetector } from './pathLanguageDetector';
import { DEFAULT_LANGUAGE, LANGUAGES } from '../seo/path';

const detector = new LanguageDetector();
detector.addDetector(pathLanguageDetector);

i18n
  .use(HttpApi)
  .use(detector)
  .use(initReactI18next)
  .init({
    fallbackLng: DEFAULT_LANGUAGE,
    supportedLngs: [...LANGUAGES],
    load: 'languageOnly',
    debug: false,
    detection: {
      // `appPath` en tête : l'URL décide, le reste ne sert qu'à la racine.
      order: ['appPath', 'localStorage', 'navigator'],
      caches: ['localStorage'],
    },
    interpolation: {
      escapeValue: false,
    },
    backend: {
      loadPath: '/static/locales/{{lng}}/translation.json',
    },
  });

export default i18n;
```

- [ ] **Step 7: Lancer la suite i18n existante**

Run: `npx vitest run src/i18n --project unit`
Expected: PASS

- [ ] **Step 8: Commit**

```bash
git add frontend/src/seo/path.ts frontend/src/seo/__tests__/path.test.ts frontend/src/i18n/
git -c core.autocrlf=false commit -m "fix(i18n): l'URL decide de la langue, pas le navigateur"
```

---

### Task 8: Le sélecteur de langue navigue

**Files:**

- Modify: `frontend/src/store/uiStore.ts:57-63`
- Test: `frontend/src/store/__tests__/uiStoreLanguage.test.ts`

**Interfaces:**

- Consumes: `swapLanguage` (Task 7).
- Produces: `languageHref(location, code) -> string` exportée depuis
  `uiStore.ts`, pour être testable sans toucher à `window.location`.

- [ ] **Step 1: Écrire le test qui échoue**

`frontend/src/store/__tests__/uiStoreLanguage.test.ts` :

```ts
import { describe, expect, it, vi, beforeEach } from 'vitest';
import { languageHref, useUIStore } from '../uiStore';

describe('selecteur de langue', () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  it('construit l URL de l autre prefixe en gardant requete et ancre', () => {
    const href = languageHref(
      { pathname: '/fr/media/Anime/21/', search: '?tab=chapters', hash: '#top' },
      'en',
    );
    expect(href).toBe('/en/media/Anime/21/?tab=chapters#top');
  });

  it('recharge la page plutot que de naviguer cote client', () => {
    // AppRouter fige `basename` dans un useMemo a dependances vides : changer
    // de prefixe sans rechargement laisserait le routeur sur l'ancien basename.
    const assign = vi.fn();
    vi.stubGlobal('location', {
      pathname: '/fr/explore/',
      search: '',
      hash: '',
      assign,
    });

    useUIStore.getState().setCurrentLang('English');

    expect(assign).toHaveBeenCalledWith('/en/explore/');
  });

  it('reflete la langue choisie dans l etat avant de recharger', () => {
    vi.stubGlobal('location', { pathname: '/fr/', search: '', hash: '', assign: vi.fn() });
    useUIStore.getState().setCurrentLang('English');
    expect(useUIStore.getState().currentLang).toBe('English');
  });
});
```

- [ ] **Step 2: Lancer le test et vérifier qu'il échoue**

Run: `npx vitest run src/store/__tests__/uiStoreLanguage.test.ts --project unit`
Expected: FAIL — `languageHref is not exported`

- [ ] **Step 3: Modifier `uiStore.ts`**

Ajouter l'import en tête :

```ts
import { swapLanguage, type Language } from '../seo/path';
```

Ajouter avant `useUIStore` :

```ts
/** Extraite du store pour être testable sans manipuler `window.location`. */
export const languageHref = (
  loc: { pathname: string; search: string; hash: string },
  code: Language,
): string => `${swapLanguage(loc.pathname, code)}${loc.search}${loc.hash}`;
```

Remplacer `setCurrentLang` (lignes 57-63) :

```ts
  setCurrentLang: (lang) => {
    soundManager.play('click');
    const code: Language = lang === 'English' ? 'en' : 'fr';
    set({ currentLang: lang });
    // Rechargement, pas navigation : `AppRouter` calcule `basename` dans un
    // useMemo à dépendances vides, donc figé au montage. Changer de préfixe
    // sans recharger décalerait toutes les routes.
    window.location.assign(languageHref(window.location, code));
  },
```

`i18n.changeLanguage` disparaît : le rechargement repasse par le détecteur, qui
lit la nouvelle URL.

- [ ] **Step 4: Lancer le test et vérifier qu'il passe**

Run: `npx vitest run src/store/__tests__/uiStoreLanguage.test.ts --project unit`
Expected: PASS (3 tests)

- [ ] **Step 5: Vérifier que les consommateurs du store passent toujours**

Run: `npx vitest run src/components/__tests__ src/store --project unit`
Expected: PASS

- [ ] **Step 6: Commit**

```bash
git add frontend/src/store/uiStore.ts frontend/src/store/__tests__/uiStoreLanguage.test.ts
git -c core.autocrlf=false commit -m "fix(i18n): changer de langue change l'URL"
```

---

### Task 9: `PageMeta` — miroir client et retrait des balises serveur

**Files:**

- Create: `frontend/src/seo/table.ts`
- Create: `frontend/src/seo/resolve.ts`
- Create: `frontend/src/seo/serverTags.ts`
- Create: `frontend/src/seo/PageMeta.tsx`
- Modify: `frontend/src/components/Layout.tsx`
- Test: `frontend/src/seo/__tests__/PageMeta.test.tsx`

**Interfaces:**

- Consumes: `stripLanguage`, `DEFAULT_LANGUAGE`, `Language` (Task 7).
- Produces: `resolvePageMetadata(pathname, lang, table) -> ClientMetadata | null`
  (`null` = route à données dynamiques, la page possède ses balises),
  `removeServerTags()`, `<PageMeta />`.

- [ ] **Step 1: Écrire le test qui échoue**

`frontend/src/seo/__tests__/PageMeta.test.tsx` :

```tsx
import { describe, expect, it, beforeEach } from 'vitest';
import { render, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { PageMeta } from '../PageMeta';
import { resolvePageMetadata } from '../resolve';

const TABLE = {
  _fallback: { default: 'Description generique du site.', lab: 'Un laboratoire ouvert.' },
  '/explore/': { title: 'Explorer le catalogue — Animetix', description: 'Parcourez le catalogue.' },
};

const serverTitle = () => {
  const node = document.createElement('title');
  node.setAttribute('data-seo', 'server');
  node.textContent = 'Titre pose par Django';
  document.head.appendChild(node);
};

describe('resolvePageMetadata', () => {
  it('rend la copie ecrite quand la cle existe', () => {
    expect(resolvePageMetadata('/explore/', 'fr', TABLE)?.title).toBe(
      'Explorer le catalogue — Animetix',
    );
  });

  it('compose le titre depuis le dernier segment sinon', () => {
    expect(resolvePageMetadata('/lab/liquid-neural-networks/', 'fr', TABLE)?.title).toBe(
      'Liquid Neural Networks — Animetix',
    );
  });

  it('rend null sur une fiche : la page possede ses propres balises', () => {
    expect(resolvePageMetadata('/media/Anime/21/', 'fr', TABLE)).toBeNull();
    expect(resolvePageMetadata('/character/7/', 'fr', TABLE)).toBeNull();
    expect(resolvePageMetadata('/staff/9/', 'fr', TABLE)).toBeNull();
  });
});

describe('PageMeta', () => {
  beforeEach(() => {
    document.head.querySelectorAll('title, meta, link').forEach((n) => n.remove());
  });

  it('retire ce que le serveur a pose, sinon son titre serait ignore', async () => {
    serverTitle();
    render(
      <MemoryRouter initialEntries={['/explore/']}>
        <PageMeta table={TABLE} />
      </MemoryRouter>,
    );
    await waitFor(() => {
      expect(document.head.querySelectorAll('[data-seo="server"]')).toHaveLength(0);
    });
    // La verification qui compte : une seule <title>, et c'est celle du client.
    const titles = document.head.querySelectorAll('title');
    expect(titles).toHaveLength(1);
    expect(titles[0].textContent).toBe('Explorer le catalogue — Animetix');
  });

  it('ne touche pas aux balises serveur sur une fiche, dont elle ne sait rien', async () => {
    serverTitle();
    render(
      <MemoryRouter initialEntries={['/media/Anime/21/']}>
        <PageMeta table={TABLE} />
      </MemoryRouter>,
    );
    await waitFor(() => {
      expect(document.head.querySelectorAll('[data-seo="server"]')).toHaveLength(1);
    });
  });
});
```

- [ ] **Step 2: Lancer le test et vérifier qu'il échoue**

Run: `npx vitest run src/seo/__tests__/PageMeta.test.tsx --project unit`
Expected: FAIL — `Failed to resolve import "../PageMeta"`

- [ ] **Step 3: Écrire `table.ts` et `resolve.ts`**

`frontend/src/seo/table.ts` :

```ts
export interface SeoEntry {
  title: string;
  description: string;
}

export interface SeoTable {
  _fallback?: Record<string, string>;
  [path: string]: SeoEntry | Record<string, string> | undefined;
}

const FALLBACK_SECTIONS = [
  'lab', 'game', 'games', 'social', 'explore', 'search', 'graph', 'research',
];

export const composeTitle = (path: string): string => {
  const segments = path.split('/').filter(Boolean);
  if (segments.length === 0) return 'Animetix';
  const words = segments[segments.length - 1].replace(/-/g, ' ').split(' ');
  const label = words.map((w) => w.charAt(0).toUpperCase() + w.slice(1)).join(' ');
  return `${label} — Animetix`;
};

export const composeDescription = (path: string, table: SeoTable): string => {
  const fallback = (table._fallback ?? {}) as Record<string, string>;
  const section = path.split('/').filter(Boolean)[0] ?? '';
  if (FALLBACK_SECTIONS.includes(section)) {
    return fallback[section] ?? fallback.default ?? '';
  }
  return fallback.default ?? '';
};
```

`frontend/src/seo/resolve.ts` :

```ts
import { composeDescription, composeTitle, type SeoEntry, type SeoTable } from './table';

export interface ClientMetadata {
  title: string;
  description: string;
}

/** Routes dont les métadonnées viennent de données chargées : la page les
 *  possède, `PageMeta` s'efface. */
const DYNAMIC = [/^\/media\/[^/]+\/[^/]+\/$/, /^\/character\/[^/]+\/$/, /^\/staff\/[^/]+\/$/];

export const isDynamicRoute = (path: string): boolean => DYNAMIC.some((re) => re.test(path));

export const resolvePageMetadata = (
  path: string,
  _lang: string,
  table: SeoTable,
): ClientMetadata | null => {
  if (isDynamicRoute(path)) return null;
  const entry = table[path] as SeoEntry | undefined;
  if (entry?.title && entry?.description) {
    return { title: entry.title, description: entry.description };
  }
  return { title: composeTitle(path), description: composeDescription(path, table) };
};
```

- [ ] **Step 4: Écrire `serverTags.ts` et `PageMeta.tsx`**

`frontend/src/seo/serverTags.ts` :

```ts
/** React 19 hisse ce qu'il rend mais n'efface JAMAIS ce qu'il n'a pas produit :
 *  laisser les nœuds de Django en place donnerait deux `<title>`, et c'est le
 *  premier — celui du serveur — qui compte pour le navigateur et pour Google.
 *  Le titre client serait donc ignoré, sans le moindre symptôme. */
export const removeServerTags = (): void => {
  document.head.querySelectorAll('[data-seo="server"]').forEach((node) => node.remove());
};
```

`frontend/src/seo/PageMeta.tsx` :

```tsx
import { useEffect, type FC } from 'react';
import { useLocation } from 'react-router-dom';
import { useTranslation } from 'react-i18next';
import { DEFAULT_LANGUAGE } from './path';
import { resolvePageMetadata } from './resolve';
import { removeServerTags } from './serverTags';
import type { SeoTable } from './table';

/** `table` n'est injectée que par les tests ; en production elle vient d'i18next. */
export const PageMeta: FC<{ table?: SeoTable }> = ({ table }) => {
  const { pathname } = useLocation();
  const { i18n } = useTranslation();
  const lang = i18n.resolvedLanguage ?? DEFAULT_LANGUAGE;
  const resolved =
    table ?? ((i18n.getResourceBundle?.(lang, 'translation')?.seo ?? {}) as SeoTable);
  const meta = resolvePageMetadata(pathname, lang, resolved);

  useEffect(() => {
    document.documentElement.lang = lang;
  }, [lang]);

  useEffect(() => {
    // Après le rendu : nos balises sont posées avant que celles du serveur
    // ne partent, donc le document n'est jamais sans `<title>`.
    if (meta) removeServerTags();
  }, [meta, pathname]);

  if (!meta) return null;
  return (
    <>
      <title>{meta.title}</title>
      <meta name="description" content={meta.description} />
    </>
  );
};
```

- [ ] **Step 5: Monter dans `Layout`**

Dans `frontend/src/components/Layout.tsx`, ajouter l'import
`import { PageMeta } from '../seo/PageMeta';` et rendre `<PageMeta />` comme
premier enfant du fragment retourné par `LayoutContent`.

- [ ] **Step 6: Lancer le test et vérifier qu'il passe**

Run: `npx vitest run src/seo/__tests__/PageMeta.test.tsx --project unit`
Expected: PASS (5 tests)

- [ ] **Step 7: Vérifier le retrait par MUTATION, pas par confiance**

Commenter le corps de `removeServerTags`, relancer.
Expected: le test « retire ce que le serveur a pose » ÉCHOUE avec 2 `<title>`.
Si le test reste vert, il ne prouve rien — le réparer avant de continuer.
Remettre le corps.

- [ ] **Step 8: Commit**

```bash
git add frontend/src/seo/ frontend/src/components/Layout.tsx
git -c core.autocrlf=false commit -m "feat(seo): PageMeta cote client et retrait des balises serveur"
```

---

### Task 10: Fiche — `MediaMeta`, route morte retirée, lien réparé

**Files:**

- Create: `frontend/src/seo/MediaMeta.tsx`
- Modify: `frontend/src/pages/media/MediaDetailPage.tsx`
- Modify: `frontend/src/features/media/routes/MediaRoutes.tsx:13`
- Modify: `frontend/src/pages/explore/SeichijunreiMapPage.tsx:179`
- Test: `frontend/src/seo/__tests__/MediaMeta.test.tsx`

**Interfaces:**

- Consumes: `removeServerTags` (Task 9), `MediaDetail` (`frontend/src/types`).
- Produces: `<MediaMeta item={…} mediaType={…} itemId={…} />`.

- [ ] **Step 1: Écrire le test qui échoue**

`frontend/src/seo/__tests__/MediaMeta.test.tsx` :

```tsx
import { describe, expect, it, beforeEach } from 'vitest';
import { render, waitFor } from '@testing-library/react';
import { MediaMeta } from '../MediaMeta';

const ITEM = {
  title: 'One Piece',
  description: 'Gol D. Roger etait connu comme le Roi des Pirates.',
  image: 'https://cdn.example.org/onepiece.jpg',
  year: 1999,
  media_type: 'Anime',
} as never;

describe('MediaMeta', () => {
  beforeEach(() => {
    document.head.querySelectorAll('title, meta, script, link').forEach((n) => n.remove());
  });

  it('annonce le titre de l oeuvre', async () => {
    render(<MediaMeta item={ITEM} mediaType="Anime" itemId="21" />);
    await waitFor(() => expect(document.title).toBe('One Piece — Animetix'));
  });

  it('emet un JSON-LD TVSeries sans note agregee', async () => {
    render(<MediaMeta item={ITEM} mediaType="Anime" itemId="21" />);
    await waitFor(() => {
      const script = document.head.querySelector('script[type="application/ld+json"]');
      expect(script).not.toBeNull();
      const payload = JSON.parse(script!.textContent ?? '{}');
      expect(payload['@type']).toBe('TVSeries');
      // Le modele n'a aucun compteur d'avis : publier une note serait fabriquer.
      expect(payload.aggregateRating).toBeUndefined();
    });
  });

  it('ne retire les balises serveur qu une fois l oeuvre chargee', async () => {
    const node = document.createElement('title');
    node.setAttribute('data-seo', 'server');
    document.head.appendChild(node);

    const { rerender } = render(<MediaMeta item={undefined} mediaType="Anime" itemId="21" />);
    expect(document.head.querySelectorAll('[data-seo="server"]')).toHaveLength(1);

    rerender(<MediaMeta item={ITEM} mediaType="Anime" itemId="21" />);
    await waitFor(() =>
      expect(document.head.querySelectorAll('[data-seo="server"]')).toHaveLength(0),
    );
  });
});
```

- [ ] **Step 2: Lancer le test et vérifier qu'il échoue**

Run: `npx vitest run src/seo/__tests__/MediaMeta.test.tsx --project unit`
Expected: FAIL — `Failed to resolve import "../MediaMeta"`

- [ ] **Step 3: Écrire `MediaMeta.tsx`**

```tsx
import { useEffect, type FC } from 'react';
import { removeServerTags } from './serverTags';
import type { MediaDetail } from '../types';

const SCHEMA_TYPES: Record<string, string> = {
  Anime: 'TVSeries',
  Movie: 'Movie',
  Manga: 'Book',
};

interface Props {
  item?: MediaDetail;
  mediaType: string;
  itemId: string;
}

export const MediaMeta: FC<Props> = ({ item, mediaType, itemId }) => {
  useEffect(() => {
    // Tant que l'œuvre n'est pas chargée, les balises de Django sont les
    // seules correctes : on ne les retire qu'une fois de quoi les remplacer.
    if (item) removeServerTags();
  }, [item]);

  if (!item) return null;

  const title = `${item.title} — Animetix`;
  const description = (item.description ?? '').replace(/<[^>]+>/g, ' ').replace(/\s+/g, ' ').trim();
  const url = `https://animetix.xyz/media/${mediaType}/${itemId}/`;
  const payload: Record<string, unknown> = {
    '@context': 'https://schema.org',
    '@type': SCHEMA_TYPES[mediaType] ?? 'CreativeWork',
    name: item.title,
    url,
  };
  if (description) payload.description = description.slice(0, 155);
  if (item.image) payload.image = item.image;
  if (item.year) payload.datePublished = String(item.year);

  return (
    <>
      <title>{title}</title>
      <meta name="description" content={description.slice(0, 155)} />
      <meta property="og:title" content={title} />
      <meta property="og:description" content={description.slice(0, 155)} />
      {item.image ? <meta property="og:image" content={item.image} /> : null}
      <script type="application/ld+json">{JSON.stringify(payload).replace(/</g, '\\u003c')}</script>
    </>
  );
};
```

- [ ] **Step 4: Brancher sur la fiche**

Dans `frontend/src/pages/media/MediaDetailPage.tsx`, importer `MediaMeta` et le
rendre **dans les trois branches** (chargement, erreur, succès) — sinon la page
d'erreur laisserait les balises serveur en place, ce qui est correct, mais la
branche de succès doit toujours en poser :

```tsx
<MediaMeta item={item} mediaType={mediaType || 'Anime'} itemId={itemId || ''} />
```

placé juste à l'intérieur du `<AnimatedPage>` du rendu nominal.

- [ ] **Step 5: Retirer la route morte**

Dans `frontend/src/features/media/routes/MediaRoutes.tsx`, supprimer la ligne 13 :

```tsx
<Route path="/media/:mediaId/" element={<MediaDetailPage />} />
```

Elle rendait `MediaDetailPage` avec `mediaType` et `itemId` tous deux
`undefined` : `useMediaDetail` recevait `itemId=''`, son `enabled` était faux,
la requête ne partait jamais et la page affichait toujours « Œuvre introuvable ».

- [ ] **Step 6: Réparer le lien sans barre oblique**

Dans `frontend/src/pages/explore/SeichijunreiMapPage.tsx:179`, ajouter la barre
oblique finale manquante à la fin du gabarit de lien :

```tsx
to={`/media/${selectedLoc.media_type}/${selectedLoc.media_id}/`}
```

C'est le seul des sept sites de construction de lien média qui l'omet.

- [ ] **Step 7: Lancer les tests et vérifier qu'ils passent**

Run: `npx vitest run src/seo src/pages/media --project unit`
Expected: PASS

- [ ] **Step 8: Commit**

```bash
git add frontend/src/seo/MediaMeta.tsx frontend/src/seo/__tests__/MediaMeta.test.tsx frontend/src/pages/media/MediaDetailPage.tsx frontend/src/features/media/routes/MediaRoutes.tsx frontend/src/pages/explore/SeichijunreiMapPage.tsx
git -c core.autocrlf=false commit -m "feat(seo): metadonnees de fiche, retrait de la route morte /media/:mediaId/"
```

---

### Task 11: Parité des deux résolveurs

**Files:**

- Test: `frontend/src/seo/__tests__/parity.test.ts`

**Interfaces:**

- Consumes: `tests/fixtures/seo_expectations.json` (Task 6),
  `resolvePageMetadata`, `composeTitle` (Task 9).

- [ ] **Step 1: Écrire le test**

`frontend/src/seo/__tests__/parity.test.ts` :

```ts
import { describe, expect, it } from 'vitest';
import fs from 'node:fs';
import path from 'node:path';
import { resolvePageMetadata } from '../resolve';
import type { SeoTable } from '../table';

/** Le MÊME fichier que `tests/api/test_seo_coverage.py`. Sans ce contrat
 *  commun, les deux résolveurs peuvent diverger sans que rien ne rougisse :
 *  chacun a sa suite, chacune passe, et le serveur annonce autre chose que le
 *  client sur la même URL. */
const FIXTURE = path.resolve(__dirname, '../../../../tests/fixtures/seo_expectations.json');
const LOCALES = path.resolve(__dirname, '../../../public/locales');

const cases = JSON.parse(fs.readFileSync(FIXTURE, 'utf-8')).cases as Array<{
  path: string;
  lang: string;
  title?: string;
  robots?: string;
}>;

const tableFor = (lang: string): SeoTable =>
  JSON.parse(fs.readFileSync(path.join(LOCALES, lang, 'translation.json'), 'utf-8')).seo;

describe('parite des resolveurs', () => {
  const titled = cases.filter((c) => c.title);

  it.each(titled)('$path ($lang) rend le meme titre que Python', (testCase) => {
    const meta = resolvePageMetadata(testCase.path, testCase.lang, tableFor(testCase.lang));
    expect(meta?.title).toBe(testCase.title);
  });

  it('lit la copie ecrite depuis la meme table que Django', () => {
    const meta = resolvePageMetadata('/explore/', 'fr', tableFor('fr'));
    expect(meta?.title).toBe(tableFor('fr')['/explore/'].title);
    expect(meta?.title).not.toBe('Explore — Animetix'); // pas le repli
  });

  it('les deux langues ne rendent pas la meme copie', () => {
    const fr = resolvePageMetadata('/explore/', 'fr', tableFor('fr'));
    const en = resolvePageMetadata('/explore/', 'en', tableFor('en'));
    expect(fr?.title).not.toBe(en?.title);
  });
});
```

- [ ] **Step 2: Lancer le test**

Run: `npx vitest run src/seo/__tests__/parity.test.ts --project unit`
Expected: PASS. Un échec signale une **vraie** divergence : corriger le
résolveur fautif, jamais la fixture.

- [ ] **Step 3: Vérifier par mutation**

Changer `composeTitle` dans `table.ts` pour rendre `'X'`. Relancer.
Expected: les cas de repli rougissent. Remettre.

- [ ] **Step 4: Commit**

```bash
git add frontend/src/seo/__tests__/parity.test.ts
git -c core.autocrlf=false commit -m "test(seo): parite des deux resolveurs sur une fixture partagee"
```

---

### Task 12: La copie du palier 1 — 32 pages

**Files:**

- Modify: `frontend/public/locales/fr/translation.json`
- Modify: `frontend/public/locales/en/translation.json`
- Test: `tests/api/test_seo_copy.py`

**Interfaces:**

- Consumes: `load_table` (Task 2).

- [ ] **Step 1: Écrire le test qui échoue**

`tests/api/test_seo_copy.py` :

```python
import pytest

from animetix.seo.table import load_table

TIER_ONE = [
    "/", "/about/", "/contact/", "/privacy/", "/pricing/", "/sponsors/", "/support/",
    "/explore/", "/explore/market/", "/explore/seichijunrei/", "/search/", "/graph/",
    "/graph/map/", "/multiverse/catalog/", "/games/hub/", "/akinetix/", "/quiz-who/",
    "/blindtest/", "/covertest/", "/undercover/", "/codemanga/", "/emoji/",
    "/daily-challenge/", "/clubs/", "/leaderboard/", "/achievements/",
    "/social/transparency/", "/social/open-data/", "/lab/", "/research/papers/",
    "/guide/archetypes/", "/developer/",
]


@pytest.mark.parametrize("lang", ["fr", "en"])
@pytest.mark.parametrize("path", TIER_ONE)
def test_every_tier_one_page_has_written_copy(lang, path):
    entry = load_table(lang).get(path)
    assert entry, f"{path} ({lang}) n'a pas de copie écrite"
    assert entry["title"] and entry["description"]


@pytest.mark.parametrize("lang", ["fr", "en"])
@pytest.mark.parametrize("path", TIER_ONE)
def test_the_copy_respects_the_length_budget(lang, path):
    entry = load_table(lang)[path]
    assert len(entry["title"]) <= 60, entry["title"]
    assert 120 <= len(entry["description"]) <= 155, entry["description"]


@pytest.mark.parametrize("lang", ["fr", "en"])
def test_no_two_pages_share_a_title_or_a_description(lang):
    table = load_table(lang)
    titles = [table[p]["title"] for p in TIER_ONE]
    descriptions = [table[p]["description"] for p in TIER_ONE]
    assert len(set(titles)) == len(titles)
    assert len(set(descriptions)) == len(descriptions)
```

- [ ] **Step 2: Lancer le test et vérifier qu'il échoue**

Run: `"<main>/.venv/Scripts/python.exe" -m pytest tests/api/test_seo_copy.py -q`
Expected: FAIL — 31 des 32 chemins n'ont pas d'entrée (`/explore/` a la sienne).

- [ ] **Step 3: Rédiger la copie**

Ajouter une entrée par chemin dans **les deux** fichiers de locales, dans le
namespace `seo`. Contraintes, toutes vérifiées par le test :

- titre ≤ 60 caractères, suffixe ` — Animetix` compris ;
- description entre 120 et 155 caractères ;
- aucun titre ni aucune description répétés ;
- pas d'ouverture identique enchaînée (« Découvrez… » sur dix pages de suite est
  formellement autorisé par le test mais fait exactement l'effet qu'on cherche
  à éviter) ;
- décrire ce que la page **fait**, pas ce que le site est.

Quatre exemples, deux par langue, à suivre comme modèle :

```json
"/": {
  "title": "Animetix — Jeux, graphe et IA sur l'animation japonaise",
  "description": "Devinez des œuvres, explorez un graphe de milliers d'animes et de mangas, et testez des modèles d'IA ouverts. Sans compte pour commencer."
},
"/akinetix/": {
  "title": "Akinetix — Devinez l'œuvre en vingt questions",
  "description": "Pensez à un anime, un manga ou un jeu : le moteur pose les questions les plus informatives et resserre jusqu'à trouver le titre exact."
}
```

```json
"/": {
  "title": "Animetix — Games, graph and AI for Japanese animation",
  "description": "Guess titles, explore a graph of thousands of anime and manga, and put open AI models to the test. No account needed to start playing."
},
"/akinetix/": {
  "title": "Akinetix — Guess the title in twenty questions",
  "description": "Think of an anime, manga or game: the engine asks the most informative questions it can and narrows down to the exact title you had in mind."
}
```

- [ ] **Step 4: Lancer le test et vérifier qu'il passe**

Run: `"<main>/.venv/Scripts/python.exe" -m pytest tests/api/test_seo_copy.py -q`
Expected: PASS (130 tests)

- [ ] **Step 5: Vérifier que la garde de couverture tient toujours**

Run: `"<main>/.venv/Scripts/python.exe" -m pytest tests/api/test_seo_coverage.py -q`
Expected: PASS — sinon une clé de copie ne correspond à aucun `STATIC_PATHS`
(faute de frappe dans un chemin).

- [ ] **Step 6: Commit**

```bash
git add frontend/public/locales tests/api/test_seo_copy.py
git -c core.autocrlf=false commit -m "feat(seo): copie redigee pour les 32 pages du palier 1"
```

---

### Task 13: Vérification d'ensemble

**Files:** aucun fichier créé — cette tâche mesure ce que les douze précédentes
ont produit.

- [ ] **Step 1: Suite backend liée**

Run: `"<main>/.venv/Scripts/python.exe" -m pytest tests/api/ -q`
Expected: PASS. Comparer le nombre de tests au relevé d'avant chantier
(1058 passants) : il doit avoir augmenté, pas diminué.

- [ ] **Step 2: Suite frontend liée**

Run (depuis `frontend/`): `npx vitest run src/seo src/i18n src/store src/components --project unit`
Expected: PASS

- [ ] **Step 3: Lint et types**

```bash
"<main>/.venv-tools/Scripts/python.exe" scripts/run_in_venv.py --venv "<main>/.venv-tools" -- ruff check backend
cd frontend && npx tsc --noEmit && npx eslint src/seo src/i18n
```

Expected: aucune erreur.

- [ ] **Step 4: Vérifier à la main ce qu'un robot verra, sur la vraie coquille**

Les tests injectent une coquille minimale (fixture `spa_shell`) parce que
`frontend/dist/` est un artefact de build. Cette étape-ci vérifie sur la
**vraie** coquille produite par Vite, donc elle exige un build :

```bash
cd frontend && npm run build && cd ..
"<main>/.venv/Scripts/python.exe" backend/api/manage.py shell -c "
from django.test import Client
body = Client().get('/en/explore/').content.decode()
print(body.count('<title'), 'title(s)')
print([l.strip() for l in body.splitlines() if 'og:' in l][:4])
print('lang=en' if '<html lang=\"en\"' in body else 'LANG NON REECRIT')
"
```

Expected: `1 title(s)`, quatre lignes `og:` cohérentes en anglais, et `lang=en`.
C'est la seule étape du plan qui exerce l'insertion contre le HTML réel — celui
qui porte les balises de script Vite et le chargeur AdSense.

- [ ] **Step 5: Mettre le TODO à jour**

Dans `TODO.md`, section « SEO — le sitemap est livré, l'indexation ne l'est
pas » : cocher les quatre entrées couvertes (métadonnées par page, hreflang en
HTML, routes dupliquées, données structurées et cartes de partage) en renvoyant
au design et au plan. **Ne pas cocher** les deux entrées de déploiement ni celle
de la Search Console : elles restent bloquées par le 503 de production.

- [ ] **Step 6: Commit**

```bash
git add TODO.md
git -c core.autocrlf=false commit -m "docs(todo): les metadonnees de page sont livrees, le deploiement reste bloque"
```

---

## Ce que ce plan ne fait pas

- **Rien n'est déployé.** Le web se déploie par
  `gh workflow run ci.yml -f deploy_to_prod=true`, et la production répond 503
  depuis le 2026-08-03 (compte de facturation GCP fermé). Les vérifications
  `curl` de la spec ne sont exécutables qu'après réouverture.
- **La Search Console** n'est pas alimentée : action externe.
- **Le palier 2** (45 pages, dont les 27 labs) reste sur le repli composé. Ajouter
  une clé plus tard améliore une page sans rien casser.
- **Personnages et staff** n'ont pas de résolution serveur — aucun modèle Django
  ne les porte. Ils reçoivent le bloc générique puis les balises client.
