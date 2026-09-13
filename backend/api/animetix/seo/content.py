"""Contenu de page rendu par le serveur, composé depuis les textes d'interface.

POURQUOI DES CLÉS ET NON DU TEXTE
---------------------------------
La tentation évidente était d'écrire les paragraphes directement dans le bloc
``seo`` de ``translation.json``. Ç'aurait été deux copies du même texte : celle
que React affiche, et celle que le serveur rend. Deux copies dérivent toujours —
et ici, la dérive porte un nom. Le jour où le serveur décrit une page que la page
ne dit plus, on ne sert plus un pré-rendu : on sert un contenu réservé aux robots.
C'est du cloaking, et ça coûte infiniment plus cher qu'un refus pour contenu pauvre.

Chaque valeur ci-dessous est donc une CLÉ vers un texte que la page affiche déjà.
Une seule source de vérité, la fidélité par construction plutôt que par vigilance.
``tests/api/test_seo_content.py`` vérifie que chaque clé déclarée existe dans les
deux langues : une clé renommée casse un test au lieu de vider une page en silence.

AJOUTER UNE PAGE
----------------
1. Repérer, dans ``translation.json``, les clés que la page affiche déjà.
2. Ajouter une entrée ici. Rien d'autre — ni code, ni gabarit.
3. Si la page n'a pas assez de texte, en ÉCRIRE dans son composant React d'abord.
   Écrire ici un texte absent de la page serait exactement ce qu'on s'interdit.
"""

import logging
from typing import TypedDict

from .table import load_document

logger = logging.getLogger(__name__)


class Recipe(TypedDict, total=False):
    """Une section, decrite par des CLES de traduction (jamais par du texte).

    ``items`` est une liste de GROUPES : les valeurs d'un groupe sont jointes par
    « — », ce qui donne « Titre — description » sans avoir a ecrire le tiret dans
    la locale. Les trois cles sont facultatives, d'ou ``total=False``.
    """

    heading: str
    paragraphs: list[str]
    items: list[list[str]]


class Section(TypedDict, total=False):
    """Une section RESOLUE : les memes champs, mais porteurs du texte final."""

    heading: str
    paragraphs: list[str]
    items: list[str]


PAGE_CONTENT: dict[str, list[Recipe]] = {
    "/": [
        {
            "paragraphs": [
                "home.hero_tagline",
                "home.description",
                "home.sub_description",
            ]
        },
        {
            "heading": "home.features.cognition.title",
            "paragraphs": ["home.features.cognition.desc"],
        },
        {
            "heading": "home.features.latent.title",
            "paragraphs": ["home.features.latent.desc"],
        },
        {
            "heading": "home.features.synthesis.title",
            "paragraphs": ["home.features.synthesis.desc"],
        },
        {
            "heading": "home.community_title",
            "paragraphs": ["home.world_boss_desc"],
        },
    ],
    "/about/": [
        {"paragraphs": ["legal.about.title", "legal.about.intro"]},
        {
            "heading": "legal.about.verbs.heading",
            "items": [
                ["legal.about.verbs.play.title", "legal.about.verbs.play.body"],
                ["legal.about.verbs.read.title", "legal.about.verbs.read.body"],
                ["legal.about.verbs.create.title", "legal.about.verbs.create.body"],
                ["legal.about.verbs.together.title", "legal.about.verbs.together.body"],
            ],
        },
        {
            "heading": "legal.about.money.heading",
            "paragraphs": ["legal.about.money.body"],
        },
        {
            "heading": "legal.about.data.heading",
            "paragraphs": ["legal.about.data.body"],
        },
        {
            "heading": "legal.about.author.heading",
            "paragraphs": ["legal.about.author.body", "legal.about.author.body2"],
        },
    ],
    "/pricing/": [
        {"paragraphs": ["billing.berrix.title", "billing.berrix.intro"]},
        {
            "heading": "billing.berrix.costs.heading",
            "paragraphs": ["billing.berrix.costs.lede"],
        },
    ],
    "/contact/": [
        {"paragraphs": ["legal.contact.title", "legal.contact.response"]},
        {
            "heading": "legal.contact.routes.heading",
            "items": [
                ["legal.contact.routes.bug.what", "legal.contact.routes.bug.support"],
                ["legal.contact.routes.data.what", "legal.contact.routes.data.where"],
                ["legal.contact.routes.press.what", "legal.contact.routes.press.where"],
            ],
        },
        {
            "heading": "legal.contact.useful.heading",
            "paragraphs": ["legal.contact.useful.body"],
        },
    ],
    "/privacy/": [
        {"paragraphs": ["legal.privacy.title", "legal.privacy.intro"]},
        {
            "heading": "legal.privacy.register.caption",
            "items": [
                [
                    "legal.privacy.register.rows.email.what",
                    "legal.privacy.register.rows.email.why",
                ],
                [
                    "legal.privacy.register.rows.profile.what",
                    "legal.privacy.register.rows.profile.why",
                ],
                [
                    "legal.privacy.register.rows.berrix.what",
                    "legal.privacy.register.rows.berrix.why",
                ],
                [
                    "legal.privacy.register.rows.creations.what",
                    "legal.privacy.register.rows.creations.why",
                ],
                [
                    "legal.privacy.register.rows.ip.what",
                    "legal.privacy.register.rows.ip.why",
                ],
                [
                    "legal.privacy.register.rows.crashes.what",
                    "legal.privacy.register.rows.crashes.why",
                ],
                [
                    "legal.privacy.register.rows.ads.what",
                    "legal.privacy.register.rows.ads.why",
                ],
            ],
        },
        {
            "heading": "legal.privacy.ads.heading",
            "paragraphs": ["legal.privacy.ads.p1"],
        },
        {
            "heading": "legal.privacy.hosting.heading",
            "paragraphs": ["legal.privacy.hosting.p1", "legal.privacy.hosting.p2"],
        },
        {
            "heading": "legal.privacy.rights.heading",
            "paragraphs": ["legal.privacy.rights.p1"],
        },
    ],
    "/games/hub/": [
        {
            "items": [
                [f"games.hub.list.{jeu}.desc"]
                for jeu in (
                    "akinetix",
                    "akinetix_expert",
                    "daily",
                    "duel",
                    "versus",
                    "blindtest",
                    "vision",
                    "emoji",
                    "codemanga",
                    "undercover",
                    "sketchix",
                    "paradox",
                    "forge",
                )
            ]
        },
        {
            "heading": "games.hub.leaderboard_title",
            "paragraphs": ["games.hub.leaderboard_desc"],
        },
    ],
    "/lab/": [
        {"paragraphs": ["lab_hub.intro"]},
        {
            "heading": "lab_hub.creation.heading",
            "paragraphs": ["lab_hub.creation.lede"],
        },
        {
            "heading": "lab_hub.research.heading",
            "paragraphs": ["lab_hub.research.lede"],
        },
        {
            "heading": "lab_hub.cognition.heading",
            "paragraphs": ["lab_hub.cognition.lede"],
        },
        {
            # Les 27 labs, dans l'ordre de la page (labHubData.ts, même source).
            "items": [
                [f"lab_hub.labs.{labo}.title", f"lab_hub.labs.{labo}.desc"]
                for labo in (
                    "manga",
                    "video",
                    "spatial",
                    "cinematic",
                    "visual-nexus",
                    "video-rag",
                    "manga-voice",
                    "audio",
                    "voice-lab",
                    "speech-to-speech",
                    "soundscape",
                    "seiyuu",
                    "quantum",
                    "swarm",
                    "plasticity",
                    "multiverse",
                    "compiler",
                    "liquid",
                    "diagnostics",
                    "tot",
                    "cove",
                    "archetype",
                    "latent",
                    "graph-map",
                    "simulator",
                    "debate",
                    "strategy",
                )
            ]
        },
        {"paragraphs": ["lab_hub.note"]},
    ],
    "/akinetix/": [
        {"paragraphs": ["games.akinetix.lobby.subtitle"]},
        {
            "heading": "games.akinetix.lobby.step_mode",
            "items": [
                [
                    "games.akinetix.lobby.mode_classic_label",
                    "games.akinetix.lobby.mode_classic_desc",
                ],
                [
                    "games.akinetix.lobby.mode_quiz_who_label",
                    "games.akinetix.lobby.mode_quiz_who_desc",
                ],
                ["games.akinetix.lobby.mode_animinator_sub"],
            ],
        },
        {
            "heading": "games.akinetix.lobby.step_difficulty",
            "items": [
                [f"games.akinetix.lobby.diff_{n}", f"games.akinetix.lobby.diff_{n}_sub"]
                for n in ("easy", "normal", "hard", "impossible")
            ],
        },
    ],
    "/game/classic/": [
        {"items": [[f"games.classic.game.how_to.step{n}.desc"] for n in (1, 2, 3, 4)]},
        {
            "items": [
                [f"games.classic.lobby.hints.{indice}.desc"]
                for indice in (
                    "year",
                    "genres",
                    "studio",
                    "origin",
                    "tags",
                    "letter",
                    "words",
                    "desc",
                )
            ]
        },
    ],
    "/social/nexus/": [
        {"paragraphs": ["social.aura.title", "social.aura.intro"]},
        {
            "items": [
                ["social.aura.tally.heading", "social.aura.tally.note"],
                ["social.aura.settings.heading", "social.aura.settings.lede"],
                ["social.aura.signals.heading", "social.aura.signals.none"],
            ]
        },
    ],
    "/search/": [
        {"paragraphs": ["search.hub.title", "search.hub.intro"]},
        {
            "items": [
                ["search.hub.mode_title", "search.hub.title_empty"],
                ["search.hub.mode_image", "search.hub.image_lede"],
                ["search.hub.mode_question", "search.hub.question_empty"],
            ]
        },
    ],
    "/developer/": [
        {"paragraphs": ["dev.portal.subtitle", "dev.portal.rag_desc"]},
        {
            "heading": "dev.portal.extended_limit_title",
            "paragraphs": ["dev.portal.extended_limit_desc"],
        },
        {"paragraphs": ["dev.portal.key_warning"]},
    ],
    "/guide/archetypes/": [
        {"paragraphs": ["guide.games.title", "guide.games.intro"]},
        {
            "items": [
                ["guide.games.akinetix.lede"],
                ["guide.games.expert.lede"],
                ["guide.games.daily.lede"],
                ["guide.games.paradox.lede"],
                ["guide.games.duel.lede"],
                ["guide.games.versus.lede"],
                ["guide.games.forge.lede"],
                ["guide.games.vision.lede"],
                ["guide.games.blindtest.lede"],
                ["guide.games.codemanga.lede"],
                ["guide.games.undercover.lede"],
                ["guide.games.emoji.lede"],
            ]
        },
        {
            "heading": "guide.games.unwired.heading",
            "paragraphs": [
                "guide.games.unwired.rl",
                "guide.games.unwired.z3",
                "guide.games.unwired.index",
            ],
        },
    ],
    "/social/open-data/": [
        {
            "paragraphs": [
                "social.opendata.title",
                "social.opendata.intro",
                "social.opendata.gold.lede",
                "social.opendata.expert.lede",
                "social.opendata.adapter_lead",
            ]
        },
    ],
    "/social/transparency/": [
        {"paragraphs": ["social.transparency.title", "social.transparency.intro"]},
        {
            "heading": "social.transparency.model.heading",
            "paragraphs": [
                "social.transparency.model.p1",
                "social.transparency.model.p2",
                "social.transparency.model.p3",
            ],
        },
        {
            "heading": "social.transparency.removed.heading",
            "paragraphs": [
                "social.transparency.removed.safety",
                "social.transparency.removed.benchmarks",
                "social.transparency.removed.ethics",
            ],
        },
    ],
    "/akinetix-expert/": [
        {"paragraphs": ["games.akinetix.rl.intro"]},
        {
            "heading": "games.akinetix.rl.objective",
            "paragraphs": ["games.akinetix.rl.objective_desc"],
        },
        {
            "heading": "games.akinetix.rl.progression",
            "paragraphs": ["games.akinetix.rl.progression_desc"],
        },
    ],
}


def translate(key: str, lang: str) -> str:
    """Résout une clé pointée. Chaîne vide si elle n'existe pas.

    ``translation.json`` mélange les deux formes : des dictionnaires imbriqués
    (``legal`` -> ``about`` -> ``mission``) et des clés plates entièrement
    pointées (``admin.cluster.api_fallback`` à la racine). Chercher une seule
    forme rendrait vide, sans erreur, la moitié du fichier.
    """
    document = load_document(lang)
    flat = document.get(key)
    if isinstance(flat, str):
        return flat
    current = document
    for segment in key.split("."):
        if not isinstance(current, dict) or segment not in current:
            return ""
        current = current[segment]
    return current if isinstance(current, str) else ""


def _resolve_section(recipe: Recipe, lang: str) -> Section:
    section: Section = {}

    heading = translate(recipe.get("heading", ""), lang)
    if heading:
        section["heading"] = heading

    paragraphs = [
        text
        for text in (translate(key, lang) for key in recipe.get("paragraphs", []))
        if text
    ]
    if paragraphs:
        section["paragraphs"] = paragraphs

    items: list[str] = []
    for group in recipe.get("items", []):
        parts = [text for text in (translate(key, lang) for key in group) if text]
        if parts:
            items.append(" — ".join(parts))
    if items:
        section["items"] = items

    return section


def sections_for(path: str, lang: str) -> list[Section]:
    """Sections d'une page statique, ou une liste vide si rien n'est déclaré.

    Une page sans entrée rend son titre, sa description et la navigation. C'est
    volontaire : composer un paragraphe de repli remplirait le site de texte de
    machine, c'est-à-dire le reproche même qu'on cherche à lever.
    """
    recipes = PAGE_CONTENT.get(path)
    if not recipes:
        return []
    sections = [_resolve_section(recipe, lang) for recipe in recipes]
    return [section for section in sections if section]
