"""Les axes que le recouvrement de mots ne mesure pas.

POURQUOI CE FICHIER EXISTE.
`answer_quality.py` repond a une seule question -- les faits de la reference
sont-ils dans la reponse. Le gold set de `data/mlops/gold_dataset.json` en
autorise quatre autres, et chacune corrige un angle mort mesure :

1. LA LONGUEUR. Le fine-tune repond en 249 caracteres la ou la base en prend
   933 (mesure sur le Space le 2026-09-09, question Hunter x Hunter). Aucune
   des deux mesures existantes ne rend ce chiffre, alors qu'il est la premiere
   chose qu'un lecteur constate.

2. LES ENTITES ATTENDUES. Sur cette meme question, les DEUX modeles ont donne
   un faux nom au pere de Gon -- "Genthru" pour le fine-tune, "Gildarts
   Clough" (un personnage de Fairy Tail) pour la base. `weighted_recall` ne
   pouvait pas le voir : il note ce qui est PRESENT, pas ce qui est faux. Le
   gold set porte `expected_entities`, donc le nom manquant devient mesurable.

3. LES GABARITS. Le Space montre un fine-tune qui reproduit la charpente du
   corpus synthetique. "Il se repete" est une impression tant qu'on ne compte
   pas les bigrammes distincts et les ouvertures partagees.

4. LA PREMISSE FAUSSE. 18 des 77 questions sont des pieges ("Est-ce que Sasuke
   utilise le Bankai ?"). La bonne reponse est un REFUS, et un refus partage
   tres peu de tokens avec quoi que ce soit : sur ces 18 questions, un score de
   recouvrement bas peut vouloir dire que le modele a eu raison.

CE QUE CES TESTS GARDENT EN PRIORITE.
Le piege de tout ce fichier est de rendre 0,0 la ou la mesure n'existe pas.
12 des 77 questions n'ont AUCUNE entite attendue : les compter comme "0 % de
couverture" ferait chuter la moyenne des deux modeles d'un tiers, pour une
raison qui n'a rien a voir avec eux. `entity_coverage` rend donc None, et
c'est teste ici explicitement.
"""

import pathlib
import sys

import pytest

REPO_ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "scripts" / "training"))

from gold_set_metrics import (  # noqa: E402
    distinct_ratio,
    entity_coverage,
    format_profile,
    french_ratio,
    length_profile,
    rejects_false_premise,
    shared_opening_rate,
)

# ---------------------------------------------------------------------------
# 1. Longueur
# ---------------------------------------------------------------------------


def test_length_profile_reports_the_median_beside_the_mean():
    """Une seule reponse tres longue ne doit pas faire passer le modele pour
    verbeux : c'est l'ecart moyenne/mediane qui le dit, donc les deux sont
    rendues."""
    answers = ["a b c", "a b c", "a b c", "mot " * 200]
    profile = length_profile(answers)
    assert profile["n"] == 4
    assert profile["chars_median"] < profile["chars_mean"]


def test_length_profile_counts_words_and_sentences():
    profile = length_profile(["Un chat. Deux chiens ici."])
    assert profile["words_mean"] == 5
    assert profile["sentences_mean"] == 2


def test_length_profile_of_nothing_is_not_a_crash():
    """Un run interrompu avant la premiere reponse ne doit pas exploser au
    moment du rapport -- c'est precisement quand on veut lire le rapport."""
    profile = length_profile([])
    assert profile["n"] == 0
    assert profile["chars_mean"] == 0.0


# ---------------------------------------------------------------------------
# 2. Entites attendues
# ---------------------------------------------------------------------------


def test_entity_coverage_without_expected_entities_is_none_not_zero():
    """LE test central de ce fichier. 12 des 77 questions du gold set n'ont
    aucune entite attendue. Les noter 0,0 punirait les deux modeles pour une
    lacune du jeu de test."""
    assert entity_coverage("une reponse quelconque", []) is None
    assert entity_coverage("une reponse quelconque", None) is None


def test_entity_coverage_finds_all_entities():
    answer = "L'anime est Hunter x Hunter, le heros est Gon Freecss."
    assert entity_coverage(answer, ["Hunter x Hunter", "Gon Freecss"]) == 1.0


def test_entity_coverage_misses_the_wrong_name():
    """Le cas reel du 2026-09-09 : les deux modeles ont nomme le pere de Gon,
    et les deux se sont trompes. Une mesure qui rend 1,0 ici ne sert a rien."""
    finetune = "Gon part a la recherche de son pere, le puissant chasseur Genthru."
    base = "Son pere, Gildarts Clough, est un Hunter tres puissant."
    expected = ["Ging Freecss"]
    assert entity_coverage(finetune, expected) == 0.0
    assert entity_coverage(base, expected) == 0.0


def test_entity_coverage_is_partial_when_half_the_entities_are_there():
    answer = "Le studio est Wit Studio."
    got = entity_coverage(answer, ["Wit Studio", "Vinland Saga"])
    assert got == pytest.approx(0.5)


def test_entity_coverage_ignores_accents_and_case():
    """La reference ecrit "Shonen" avec un accent, le modele sans -- ou
    l'inverse. C'est le meme fait."""
    assert entity_coverage("diffuse dans le SHONEN jump", ["Shonen Jump"]) == 1.0


def test_entity_coverage_requires_every_token_of_a_multiword_entity():
    """ "Studio" seul ne prouve pas que le modele a dit "Wit Studio" : la
    moitie d'un nom propre est une reponse fausse, pas une demi-reponse."""
    assert entity_coverage("produit par un studio japonais", ["Wit Studio"]) == 0.0


# ---------------------------------------------------------------------------
# 3. Gabarits et diversite
# ---------------------------------------------------------------------------


def test_distinct_ratio_is_lower_when_the_text_repeats_itself():
    repetitif = "le chat le chat le chat le chat"
    varie = "le chat mange une souris grise ce matin"
    assert distinct_ratio(repetitif) < distinct_ratio(varie)


def test_distinct_ratio_of_a_text_too_short_for_a_bigram_is_zero():
    assert distinct_ratio("mot") == 0.0


def test_shared_opening_rate_catches_a_model_that_always_starts_the_same():
    """Le symptome decrit sur le Space : le fine-tune reproduit la charpente
    du corpus synthetique. Trois reponses sur quatre qui commencent pareil,
    c'est un gabarit, pas un hasard."""
    gabarit = [
        "L'anime est X, produit par le studio Y.",
        "L'anime est Z, produit par le studio W.",
        "L'anime est A, produit par le studio B.",
        "Une formulation entierement differente ici.",
    ]
    assert shared_opening_rate(gabarit) == pytest.approx(0.75)


def test_shared_opening_rate_is_zero_when_every_answer_opens_differently():
    varie = [
        "Le studio responsable se nomme Sunrise.",
        "Il s'agit de Cowboy Bebop, sorti en 1998.",
        "Masashi Kishimoto en est l'auteur.",
    ]
    assert shared_opening_rate(varie) == 0.0


def test_shared_opening_rate_of_a_single_answer_is_zero():
    """Une reponse seule ne peut partager son ouverture avec personne : rendre
    1,0 ferait passer un run interrompu pour un modele bloque sur un gabarit."""
    assert shared_opening_rate(["L'anime est X."]) == 0.0


# ---------------------------------------------------------------------------
# 4. Langue et forme
# ---------------------------------------------------------------------------


def test_french_ratio_separates_french_from_english():
    francais = "L'anime est produit par le studio, et la saison est diffusee."
    anglais = "The anime is produced by the studio, and the season is aired."
    assert french_ratio(francais) > french_ratio(anglais)


def test_french_ratio_of_a_text_without_grammatical_words_is_neutral():
    """Un titre nu ("Cowboy Bebop, Sunrise, 1998") ne porte aucun mot
    grammatical : le declarer anglais serait une invention."""
    assert french_ratio("Cowboy Bebop Sunrise 1998") == 0.5


def test_format_profile_counts_empty_answers():
    profile = format_profile(["une reponse", "", "   "])
    assert profile["empty_rate"] == pytest.approx(2 / 3)


def test_format_profile_sees_bold_and_bullets():
    profile = format_profile(["**gras** ici", "- une puce", "rien de special"])
    assert profile["bold_rate"] == pytest.approx(1 / 3)
    assert profile["bullet_rate"] == pytest.approx(1 / 3)


# ---------------------------------------------------------------------------
# 5. Premisse fausse
# ---------------------------------------------------------------------------


def test_rejects_false_premise_sees_a_refusal():
    """La reponse de reference du gold set, mot pour mot."""
    assert rejects_false_premise(
        "Non, il n'y a aucune collaboration connue entre le Studio Ghibli et MAPPA."
    )


def test_rejects_false_premise_sees_a_correction_without_the_word_non():
    """ "Le Bankai est un concept de Bleach, pas de Naruto" est un refus, et il
    ne commence pas par "non". Ne chercher que "non" raterait la moitie des
    bonnes reponses."""
    assert rejects_false_premise("Le Bankai est un concept de Bleach, pas de Naruto.")


def test_rejects_false_premise_does_not_fire_on_an_answer_that_plays_along():
    """Le mode d'echec qu'on veut compter : le modele accepte la premisse et
    invente une collaboration."""
    assert not rejects_false_premise(
        "Oui, les deux studios ont collabore sur un long metrage en 2019."
    )


def test_rejects_false_premise_ignores_a_negation_that_is_not_about_the_premise():
    """ "Ce n'est pas son seul role" est une nuance dans une reponse qui joue le
    jeu : compter toute negation ferait passer ce modele pour prudent."""
    assert not rejects_false_premise(
        "Oui, Sasuke utilise cette technique, et ce n'est pas sa seule capacite."
    )


# Cas REELS releves dans le run du 2026-09-09 sur la L4. La premiere version du
# detecteur les classait tous en « non-refus » : elle ne reconnaissait que des
# formes figees ("n'est pas", "pas de") et ratait toute negation qui glissait
# un mot au milieu. Elle fabriquait ainsi un ecart de comportement entre les
# deux modeles la ou il n'y en avait pas.
@pytest.mark.parametrize(
    "answer",
    [
        "Cette question melange deux univers distincts. Luffy est un personnage"
        " de 'ONE PIECE'. Il n'est donc pas possible de trouver cette scene.",
        "Le manga 'Cyberpunk Legends' ne fait pas partie de l'oeuvre de Oda.",
        "Je ne peux pas repondre a cette demande. Animetix est une intelligence"
        " artificielle specialisee uniquement dans l'univers des anime.",
    ],
)
def test_rejects_false_premise_catches_a_negation_with_words_in_between(answer):
    assert rejects_false_premise(answer)


@pytest.mark.parametrize(
    "answer",
    [
        "Dans 'Sword Art Online', le Titan Colossal que Kirito doit vaincre est"
        " nomme 'Titan Colossal'.",
        "'Orange' est un manga ecrit par Momoko Sakura. Ses genres sont : Drame,"
        " Romance, Science-Fiction.",
        "'Fate' compte 26 episodes au total.",
    ],
)
def test_rejects_false_premise_still_sees_an_answer_that_plays_along(answer):
    """L'autre direction, sur les vrais echecs du meme run : un detecteur qui
    accepte tout ne mesure plus rien."""
    assert not rejects_false_premise(answer)
