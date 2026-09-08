"""Mesurer la CONNAISSANCE, et pas la longueur des phrases.

POURQUOI CET AXE EXISTE.
La barriere notait les faits sur TROIS sondes, par sous-chaine. Le verdict du
2026-09-08 en a montre la limite : stock 3/3, fine-tune 3/3, et l'une des
"bonnes" reponses du fine-tune esquivait la question ("on trouve plusieurs
personnages principaux : Denji, Power, Makima...") en passant parce que le mot
attendu s'y trouvait quand meme.

Or le jeu retenu porte 788 exemples AVEC leur reponse de reference, et la
barriere n'en lisait que les questions.

CE QUE CE FICHIER GARDE, ET C'EST LE PIEGE PRINCIPAL DE CET AXE.
Le stock est verbeux et se fait couper a 200 jetons ; le fine-tune est bref.
Une mesure sensible a la longueur departagerait les deux modeles sur leur
STYLE en pretendant mesurer leur savoir. `weighted_recall` doit donc etre
insensible a la verbosite -- c'est teste ici explicitement.
"""

import pathlib
import sys

import pytest

REPO_ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "scripts" / "training"))

from answer_quality import (  # noqa: E402
    inverse_document_frequency,
    paired_comparison,
    sign_test_p_value,
    token_f1,
    tokens,
    weighted_recall,
)

CORPUS = [
    "Fremy Speeddraw is a figure of Rokka no Yuusha, saint of gunpowder.",
    "Denji is the hero of Chainsaw Man, he merged with Pochita.",
    "Cowboy Bebop was produced by the studio Sunrise in 1998.",
    "Naruto was created by Masashi Kishimoto for Weekly Shonen Jump.",
]
IDF = inverse_document_frequency(CORPUS)


# --- La normalisation -------------------------------------------------------


def test_accents_and_case_do_not_separate_the_same_fact():
    """Un modele qui ecrit "Shonen" et une reference qui l'accentue portent le
    MEME fait. Les separer ferait compter une difference d'orthographe comme
    une difference de savoir."""
    assert tokens("Shônen JUMP") == tokens("shonen jump")


def test_short_tokens_are_dropped():
    """Les mots de 1 ou 2 lettres ne portent pas de fait et gonflent le
    denominateur : avec eux, deux reponses sans aucun nom propre commun
    affichent un recouvrement flatteur."""
    assert "de" not in tokens("le film de Sunrise")
    assert "sunrise" in tokens("le film de Sunrise")


# --- L'IDF ------------------------------------------------------------------


def test_common_words_weigh_less_than_proper_nouns():
    """Tout l'axe repose la-dessus : "the" ne doit pas peser autant que
    "Pochita", sinon la mesure recompense le remplissage."""
    assert IDF["pochita"] > IDF["the"]


def test_every_token_keeps_a_strictly_positive_weight():
    """Un token present dans TOUTES les references doit peser peu, pas zero.
    A zero il disparaitrait de la mesure au lieu d'y compter faiblement -- et
    une reference composee de mots communs aurait un denominateur nul."""
    assert min(IDF.values()) > 0


def test_an_empty_corpus_does_not_explode():
    assert inverse_document_frequency([]) == {}


# --- Le rappel pondere : LA mesure de connaissance ---------------------------


def test_a_reference_recalls_itself_perfectly():
    reference = CORPUS[0]
    assert weighted_recall(reference, reference, IDF) == pytest.approx(1.0)


def test_an_unrelated_answer_recalls_almost_nothing():
    assert weighted_recall(CORPUS[1], CORPUS[0], IDF) < 0.2


def test_verbosity_is_NOT_rewarded_and_NOT_punished():
    """LE TEST QUI JUSTIFIE CETTE MESURE.

    Le stock est verbeux, le fine-tune est bref. Une mesure sensible a la
    longueur les departagerait sur le STYLE en pretendant mesurer le savoir.

    Les deux reponses ci-dessous portent EXACTEMENT les memes faits ; l'une est
    noyee dans du remplissage sans rapport. Le rappel doit etre identique.

    Une premiere version de ce test comparait deux reponses qui ne citaient PAS
    les memes faits -- la verbeuse en mentionnait davantage. Elle mesurait donc
    le contenu, pas la longueur, et echouait pour la bonne raison.
    """
    reference = "Cowboy Bebop was produced by the studio Sunrise in 1998."
    faits = "Cowboy Bebop was produced by the studio Sunrise in 1998"
    remplissage = (
        " Let me give you a comprehensive answer about this absolute landmark, "
        "which many enthusiasts consider among the finest achievements ever "
        "committed to celluloid, and whose reputation remains undiminished."
    )
    assert weighted_recall(faits, reference, IDF) == pytest.approx(
        weighted_recall(faits + remplissage, reference, IDF)
    )


def test_token_f1_DOES_punish_verbosity_and_that_is_why_it_is_secondary():
    """Contre-mesure sur la MEME paire : le F1 les separe, parce que le
    remplissage effondre la precision. C'est exactement le biais qu'on refuse
    pour l'axe principal -- et la raison pour laquelle le F1 n'est rapporte
    qu'a titre indicatif."""
    reference = "Cowboy Bebop was produced by the studio Sunrise in 1998."
    faits = "Cowboy Bebop was produced by the studio Sunrise in 1998"
    remplissage = (
        " Let me give you a comprehensive answer about this absolute landmark, "
        "which many enthusiasts consider among the finest achievements ever "
        "committed to celluloid, and whose reputation remains undiminished."
    )
    assert token_f1(faits, reference) > token_f1(faits + remplissage, reference)


def test_a_richer_answer_DOES_recall_more():
    """Anti-vacuite : si le rappel etait insensible AU CONTENU aussi, il ne
    mesurerait rien du tout. Citer plus de faits doit rapporter plus."""
    reference = "Cowboy Bebop was produced by the studio Sunrise in 1998."
    assert weighted_recall("Sunrise.", reference, IDF) < weighted_recall(
        "Cowboy Bebop, studio Sunrise, 1998.", reference, IDF
    )


def test_an_empty_answer_recalls_nothing():
    """Le piege du temoin muet, un etage plus bas : une reponse vide ne doit
    pas obtenir un score par defaut flatteur."""
    assert weighted_recall("", CORPUS[0], IDF) == 0.0
    assert token_f1("", CORPUS[0]) == 0.0


def test_a_token_never_seen_in_the_corpus_weighs_the_maximum():
    """Un mot que seule cette reference porte est le plus discriminant qui
    soit. Lui donner un poids faible reviendrait a ignorer les faits rares --
    ceux qui distinguent vraiment deux modeles.

    Trouve par mutation, DEUX FOIS. La premiere version comparait
    `weighted_recall(x, x)` a 1.0 : le poids de repli apparait au numerateur ET
    au denominateur, il se simplifie, le test valait pour n'importe quelle
    valeur. La deuxieme posait un seuil de 0,8, arbitraire et faux sur un
    corpus de quatre documents.

    Celle-ci compare les DEUX regimes explicitement, sans seuil magique : le
    rappel obtenu doit depasser celui qu'on aurait si l'inconnu pesait le
    minimum du corpus.
    """
    # Le corpus doit VARIER, sinon tous les IDF valent pareil et les deux
    # regimes deviennent indiscernables -- une premiere version de ce test
    # utilisait un corpus ou chaque mot figurait partout, et comparait 0,5 a
    # 0,5. "commun" est ici dans les huit documents (poids minimal), chaque
    # "rareN" dans un seul.
    corpus = [f"commun rare{n}" for n in range(8)]
    idf = inverse_document_frequency(corpus)
    assert min(idf.values()) < max(idf.values()), "corpus degenere : IDF constant"
    reference = "Zzzyx commun"

    obtenu = weighted_recall("Zzzyx", reference, idf)
    minimum = min(idf.values())
    si_poids_minimal = minimum / (minimum + idf["commun"])

    assert obtenu > si_poids_minimal, (
        f"un fait inconnu du corpus pese {obtenu:.3f}, pas plus qu'un mot "
        f"banal ({si_poids_minimal:.3f}) : les faits rares ne comptent plus."
    )


def test_an_empty_reference_scores_zero_not_one():
    """Une reference vide n'est pas une reponse parfaite.

    Trouve par mutation : la branche `if not want` pouvait rendre 1.0 sans
    qu'aucun test ne bronche -- et une ligne du jeu retenu sans reponse
    exploitable aurait alors donne un score maximal AUX DEUX modeles,
    diluant l'ecart qu'on mesure.
    """
    assert weighted_recall("une reponse quelconque", "", IDF) == 0.0
    assert weighted_recall("", "", IDF) == 0.0


def test_repeating_one_right_word_does_not_buy_a_score():
    """Le F1 compte avec MULTIPLICITE. Sans ca, une reponse qui martele
    "Sunrise" vingt fois obtiendrait le rappel d'une reponse qui cite vingt
    faits differents."""
    reference = "Cowboy Bebop was produced by the studio Sunrise in 1998."
    martelage = " ".join(["Sunrise"] * 20)
    assert token_f1(martelage, reference) < token_f1("Sunrise", reference)


# --- La comparaison appariee ------------------------------------------------


def test_the_pairing_refuses_lists_of_different_lengths():
    """Des scores non apparies ne portent pas sur les memes questions : les
    comparer rendrait un verdict sur deux echantillons differents."""
    with pytest.raises(ValueError):
        paired_comparison([0.1, 0.2], [0.1])


def test_wins_losses_and_ties_add_up():
    result = paired_comparison([0.1, 0.5, 0.3], [0.2, 0.4, 0.3])
    assert (result["wins"], result["losses"], result["ties"]) == (1, 1, 1)
    assert result["wins"] + result["losses"] + result["ties"] == result["n"]


def test_two_identical_models_are_not_declared_different():
    """Zero paire discriminante = aucune information. Rendre p < 1 la-dessus
    ferait refuser un adaptateur sur du neant."""
    scores = [0.3, 0.4, 0.5]
    assert paired_comparison(scores, scores)["p_value"] == 1.0


# --- Le test des signes -----------------------------------------------------


def test_a_clean_sweep_is_significant():
    assert sign_test_p_value(wins=20, losses=0) < 0.001


def test_a_coin_flip_is_not():
    assert sign_test_p_value(wins=10, losses=10) == pytest.approx(1.0)


def test_no_discriminating_pair_is_never_a_proof_of_equality():
    """Aucune information n'est aucune preuve. Rendre 0.0 ici ferait conclure
    a une difference certaine a partir de zero observation."""
    assert sign_test_p_value(wins=0, losses=0) == 1.0


def test_the_p_value_is_symmetric():
    """Bilaterale : perdre 15-3 est aussi improbable que gagner 15-3."""
    assert sign_test_p_value(15, 3) == pytest.approx(sign_test_p_value(3, 15))


def test_the_p_value_is_exact_not_a_normal_approximation():
    """Sur 40 questions l'approximation normale derape, et ce verdict tombe
    apres 35 h de GPU. Valeurs binomiales exactes : 2 x P(X <= 2) sur 12
    tirages a p=0,5 vaut 2 x (1+12+66)/4096."""
    assert sign_test_p_value(10, 2) == pytest.approx(2 * (1 + 12 + 66) / 4096)


def test_a_small_but_consistent_edge_is_detected():
    """Le cas qui compte : un ecart modeste mais systematique, invisible sur
    des moyennes, que le test doit voir sur 120 questions."""
    assert sign_test_p_value(wins=75, losses=45) < 0.01
