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
        tags.append(f'<script {MARKER} type="application/ld+json">{payload}</script>')
    return "\n    ".join(tags)
