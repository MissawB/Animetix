"""Rendu du bloc ``<head>`` injecté par le serveur."""

import json
import logging
import re

from django.utils.html import escape

from .body import inject_body
from .metadata import DEFAULT_OG_IMAGE, SITE_NAME, PageMetadata, absolute_url

logger = logging.getLogger(__name__)

MARKER = 'data-seo="server"'
HTML_LANG_RE = re.compile(r"<html([^>]*?)\slang=\"[^\"]*\"")
# La coquille (`frontend/index.html`) porte déjà un `<title>` statique, générique
# ("Animetix - Quiz Anime & Manga"). `render_head` en ajoute un second, spécifique
# à la page : sans le retirer, le document servi porte deux `<title>` — invalide
# en HTML et trompeur pour les robots, qui ne savent lequel retenir.
SHELL_TITLE_RE = re.compile(r"<title[^>]*>.*?</title>\s*", re.IGNORECASE | re.DOTALL)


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
        tags.append(f'<script {MARKER} type="application/ld+json">{payload}</script>')
    return "\n    ".join(tags)


def _inject_head(html_document: str, meta: PageMetadata, lang: str) -> str:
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
        document = SHELL_TITLE_RE.sub("", document, count=1)
        block = render_head(meta)
        return document.replace("</head>", f"    {block}\n  </head>", 1)
    except Exception:  # pragma: no cover - filet, testé par monkeypatch
        logger.exception("Injection SEO impossible, page servie sans métadonnées")
        return html_document


def inject(html_document: str, meta: PageMetadata, lang: str) -> str:
    """Renseigne le ``<head>`` PUIS le ``<body>``.

    Les deux passes sont indépendantes et chacune se rattrape seule : une coquille
    sans ``</head>`` doit quand même recevoir son contenu, et un corps qu'on ne
    sait pas rendre ne doit pas emporter les métadonnées avec lui. C'est la même
    discipline qu'avant, appliquée deux fois plutôt qu'une.
    """
    document = _inject_head(html_document, meta, lang)
    return inject_body(document, meta, lang)
