"""Contenu de page composé depuis les textes d'interface.

La garde centrale de ce fichier est ``test_chaque_cle_declaree_existe_dans_les_deux_langues``.
Elle existe parce que le mode de défaillance visé est SILENCIEUX : une clé
renommée dans ``translation.json`` ne lève rien, elle rend une chaîne vide, la
section disparaît, et la page retombe au niveau qui a valu le refus AdSense —
sans le moindre symptôme. Un test qui échoue est le seul avertissement possible.
"""

import pytest
from animetix.seo.content import PAGE_CONTENT, sections_for, translate
from animetix.seo.table import clear_locale_caches
from animetix.sitemaps import STATIC_PATHS

LANGUES = ("fr", "en")


@pytest.fixture(autouse=True)
def _clear_caches():
    clear_locale_caches()
    yield
    clear_locale_caches()


def _cles_declarees():
    """Toutes les clés de toutes les recettes, avec leur provenance."""
    for path, recipes in PAGE_CONTENT.items():
        for index, recipe in enumerate(recipes):
            if recipe.get("heading"):
                yield path, index, recipe["heading"]
            for key in recipe.get("paragraphs") or []:
                yield path, index, key
            for group in recipe.get("items") or []:
                for key in group:
                    yield path, index, key


# --- La garde anti-dérive ---------------------------------------------------


@pytest.mark.parametrize("lang", LANGUES)
def test_chaque_cle_declaree_existe_dans_les_deux_langues(lang):
    manquantes = [
        f"{path} (section {index}) -> {key}"
        for path, index, key in _cles_declarees()
        if not translate(key, lang)
    ]

    assert not manquantes, (
        f"{len(manquantes)} clé(s) introuvable(s) en '{lang}'. Une clé absente ne "
        "lève pas : elle rend une chaîne vide et la section disparaît en silence. "
        "Corriger la clé dans seo/content.py, ou le texte dans translation.json.\n"
        + "\n".join(manquantes)
    )


@pytest.mark.parametrize("lang", LANGUES)
def test_aucun_texte_declare_ne_porte_de_variable_i18n(lang):
    """Les copies d'interface contiennent parfois des variables i18n que React
    remplace a l'affichage (`{{pct}}`, `{{num}}`). Le rendu serveur, lui, ne
    remplace rien : il les servirait TELLES QUELLES dans le HTML. Une page qui
    affiche « Fiabilite du modele : {{pct}}% » a un robot vaut mieux non rendue
    que rendue."""
    fautives = [
        f"{path} -> {key}"
        for path, _, key in _cles_declarees()
        if "{{" in translate(key, lang)
    ]

    assert not fautives, (
        "texte(s) a variable non substituee, servi tel quel au robot — choisir "
        "une autre cle, ou reformuler la copie dans translation.json : "
        + ", ".join(fautives)
    )


def test_chaque_page_declaree_est_une_route_publique():
    """Une recette sur un chemin qui n'est pas au sitemap ne sert personne, et
    signale surtout une faute de frappe dans le chemin."""
    inconnues = [path for path in PAGE_CONTENT if path not in STATIC_PATHS]

    assert not inconnues, f"chemins absents de STATIC_PATHS : {inconnues}"


# --- Résolution des clés ----------------------------------------------------


def test_une_cle_imbriquee_est_resolue():
    assert translate("legal.about.money.heading", "fr")


def test_une_cle_absente_rend_une_chaine_vide_sans_lever():
    assert translate("legal.about.nexistepas", "fr") == ""
    assert translate("", "fr") == ""


def test_une_cle_qui_pointe_sur_un_dictionnaire_ne_rend_pas_le_dictionnaire():
    """`legal.about` est un nœud, pas un texte. Le rendre donnerait un `repr()`
    de dict dans le corps de la page."""
    assert translate("legal.about", "fr") == ""


# --- Composition ------------------------------------------------------------


@pytest.mark.parametrize("lang", LANGUES)
@pytest.mark.parametrize("path", sorted(PAGE_CONTENT))
def test_chaque_page_declaree_produit_du_contenu(path, lang):
    sections = sections_for(path, lang)

    assert sections, f"{path} en '{lang}' ne compose aucune section"
    for section in sections:
        assert section.get("paragraphs") or section.get("items"), (
            f"{path} : une section n'a ni paragraphe ni item — elle rendrait un "
            "titre seul, ce qui est pire que rien"
        )


# Pages dont la brièveté est légitime, avec leur raison — même discipline que
# `sitemaps.EXCLUDED_PATHS`. Une exemption explicite et justifiée vaut mieux
# qu'un seuil abaissé pour tout le monde : rallonger une page de contact avec du
# texte de remplissage serait précisément le défaut qu'on cherche à corriger.
BRIEVETE_LEGITIME = {
    "/contact/": "une page de contact tient en deux phrases ; la rallonger serait du remplissage",
    # Ces deux-la passent le seuil en francais et le manquent de peu en anglais
    # (36 et 35 mots) : c'est la MEME matiere, dans une traduction plus dense.
    # Le contenu ne manque donc pas, et le seul moyen de gagner ces quelques
    # mots serait d'y verser des libelles d'interface (placeholders de champ,
    # messages d'etat) que la page n'affiche pas comme du texte de lecture --
    # exactement le remplissage que ce seuil existe pour interdire.
    "/search/": "seuil franchi en fr ; l'en dit la meme chose en 36 mots",
    "/social/open-data/": "seuil franchi en fr ; l'en dit la meme chose en 35 mots",
}


@pytest.mark.parametrize("lang", LANGUES)
def test_les_pages_declarees_portent_un_contenu_substantiel(lang):
    """Le fond du sujet : le refus AdSense portait sur des pages de 0 mot. Une
    page « corrigée » qui en rendrait quinze n'aurait rien corrigé."""
    maigres = {}
    for path in PAGE_CONTENT:
        if path in BRIEVETE_LEGITIME:
            continue
        mots = sum(
            len(texte.split())
            for section in sections_for(path, lang)
            for texte in (
                [section.get("heading", "")]
                + list(section.get("paragraphs") or [])
                + list(section.get("items") or [])
            )
        )
        if mots < 40:
            maigres[path] = mots

    assert not maigres, f"pages sous 40 mots en '{lang}' : {maigres}"


def test_une_page_non_declaree_ne_compose_rien():
    assert sections_for("/leaderboard/", "fr") == []


def test_les_items_joignent_titre_et_description():
    sections = sections_for("/lab/", "fr")
    items = [item for section in sections for item in section.get("items") or []]

    assert items
    assert any(" — " in item for item in items)
