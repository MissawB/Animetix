"""Rendu serveur du ``<body>`` : le contenu que les robots voyaient absent.

Le problème, mesuré en production le 06/09/2026 sur les 12 154 URLs du sitemap :
le serveur renvoyait ``<body><div id="root"></div></body>``. Tout le texte
naissait de React, côté client. Un robot qui n'exécute pas de JavaScript — et le
classificateur de contenu d'AdSense en fait partie — lisait donc un site de zéro
mot. D'où « Contenu à faible valeur informative », qui ne portait pas de jugement
sur le projet mais constatait un document vide.

CE N'EST PAS DU CLOAKING, ET ÇA NE DOIT JAMAIS LE DEVENIR
---------------------------------------------------------
Le cloaking, c'est servir au robot un contenu DIFFÉRENT de celui de l'utilisateur.
Ici le bloc rendu est un résumé fidèle de la page — mêmes titre, même texte de
présentation, mêmes données pour une fiche — que React remplace par sa version
complète au montage. C'est du pré-rendu classique, et le visiteur en profite :
sur lien lent, il lit le sujet de la page au lieu d'un écran blanc.

Trois règles en découlent, à ne pas relâcher :

1. Rien n'est masqué. Pas de ``display:none``, pas de texte hors écran, pas de
   ``<noscript>`` : le bloc est visible tant qu'il est là. Le cacher aux yeux en
   le laissant aux robots ferait basculer le procédé du bon côté au mauvais.
2. Rien n'est ajouté qui ne soit sur la page. Les sections viennent de la table
   de locale (pages statiques) ou de la base (fiches) — jamais d'un texte écrit
   pour le robot.
3. Aucun mot-clé n'est empilé. Le bloc dit ce que la page dit, une fois.

React monte avec ``createRoot`` (et non ``hydrateRoot``) : le conteneur est vidé
au montage. Le bloc est donc remplacé, jamais dupliqué, et aucune divergence
d'hydratation n'est possible.
"""

import logging
import re

from django.utils.html import escape

from .metadata import SITE_NAME

logger = logging.getLogger(__name__)

MARKER = 'data-seo-body="server"'

# Tolérant aux espaces : le conteneur est écrit `<div id="root"></div>` dans la
# coquille Vite, mais un build peut le reformater.
ROOT_RE = re.compile(r'<div\s+id="root"\s*>\s*</div>', re.IGNORECASE)

TITLE_SUFFIX = f" — {SITE_NAME}"

# Destinations principales, reprises de la navigation réelle du site. Les libellés
# ne sont pas écrits ici : ils sortent de la table de locale, donc de la même
# source que les `<title>`. Une entrée absente de la table est simplement sautée.
PRIMARY_LINKS = (
    "/",
    "/explore/",
    "/games/hub/",
    "/lab/",
    "/graph/",
    "/research/papers/",
    "/about/",
    "/contact/",
    "/privacy/",
)

# Feuille de style minimale, en ligne : la CSS du site est un fichier séparé que
# le robot ne charge pas forcément, et le bloc doit rester lisible pour l'humain
# qui le voit passer. Les couleurs suivent le `theme-color` de la coquille.
STYLE = (
    "margin:0 auto;padding:2rem 1.25rem;max-width:44rem;"
    "font:16px/1.6 system-ui,-apple-system,Segoe UI,Roboto,sans-serif;"
    "color:#e8e8f0;background:#0f0f1a;"
)


def _heading_for(meta) -> str:
    """Le ``<h1>``. À défaut, le titre débarrassé de son suffixe de marque."""
    if meta.heading:
        return meta.heading
    title = meta.title
    if title.endswith(TITLE_SUFFIX):
        title = title[: -len(TITLE_SUFFIX)]
    return title.strip() or SITE_NAME


def _render_section(section: dict) -> str:
    """Une section ``{"heading", "paragraphs", "items"}``. Les clés sont toutes
    facultatives — une section vide ne rend rien plutôt qu'une balise creuse."""
    parts = []
    heading = (section.get("heading") or "").strip()
    if heading:
        parts.append(f"<h2>{escape(heading)}</h2>")
    for paragraph in section.get("paragraphs") or []:
        text = (paragraph or "").strip()
        if text:
            parts.append(f"<p>{escape(text)}</p>")
    items = [
        str(item).strip() for item in (section.get("items") or []) if str(item).strip()
    ]
    if items:
        entries = "".join(f"<li>{escape(item)}</li>" for item in items)
        parts.append(f"<ul>{entries}</ul>")
    return "".join(parts)


def _render_nav(lang: str) -> str:
    """Navigation principale. Deux rôles, tous deux réels : elle donne au robot
    des liens à suivre (sans quoi, sans JavaScript, le site est un cul-de-sac de
    12 000 pages sans aucun lien interne), et elle rend le bloc utilisable."""
    from .table import lookup

    links = []
    for path in PRIMARY_LINKS:
        title, _ = lookup(path, lang)
        label = title[: -len(TITLE_SUFFIX)] if title.endswith(TITLE_SUFFIX) else title
        label = label.strip()
        if not label or label == SITE_NAME:
            label = "Accueil" if path == "/" else path.strip("/")
        href = f"/{lang}{path}"
        links.append(f'<li><a href="{escape(href)}">{escape(label)}</a></li>')
    return f"<nav><ul>{''.join(links)}</ul></nav>" if links else ""


def render_body(meta, lang: str) -> str:
    """Le contenu du conteneur racine, en HTML sémantique."""
    parts = [f"<h1>{escape(_heading_for(meta))}</h1>"]
    if meta.description:
        parts.append(f"<p>{escape(meta.description)}</p>")
    for section in meta.sections or []:
        rendered = _render_section(section)
        if rendered:
            parts.append(f"<section>{rendered}</section>")
    parts.append(_render_nav(lang))
    return f'<main {MARKER} style="{STYLE}">{"".join(parts)}</main>'


def inject_body(html_document: str, meta, lang: str) -> str:
    """Remplit ``<div id="root"></div>``. Le document part inchangé au moindre
    doute : une page blanche coûte infiniment plus cher qu'un corps non rendu."""
    try:
        if not ROOT_RE.search(html_document):
            return html_document
        block = render_body(meta, lang)
        return ROOT_RE.sub(
            lambda _: f'<div id="root">{block}</div>', html_document, count=1
        )
    except Exception:  # pragma: no cover - filet, testé par monkeypatch
        logger.exception("Rendu du corps impossible, page servie sans contenu serveur")
        return html_document
