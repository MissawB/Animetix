"""Correspondance des titres entre le catalogue et les sources Suwayomi.

C'est la SEULE partie de cette fonctionnalite ou une erreur est invisible : une
regle trop laxiste lie la mauvaise oeuvre sans rien signaler, et personne ne s'en
apercoit avant d'ouvrir un chapitre. D'ou une fonction pure, testee en table.
"""

import pytest
from core.domain.title_matching import normalize_title, titles_match


@pytest.mark.parametrize(
    "brut,attendu",
    [
        ("One Piece", "one piece"),
        ("ONE PIECE", "one piece"),
        ("  One   Piece  ", "one piece"),
        ("L'Attaque des Titans", "lattaque des titans"),
        ("Fullmetal Alchemist: Brotherhood", "fullmetal alchemist brotherhood"),
        ("Re:Zero", "rezero"),
        ("Démon Slayer", "demon slayer"),
        ("", ""),
    ],
)
def test_normalisation(brut, attendu):
    assert normalize_title(brut) == attendu


def test_correspondance_exacte_apres_normalisation():
    assert titles_match("ONE PIECE", ["One Piece"]) is True
    assert titles_match("one   piece", ["One Piece"]) is True


def test_correspondance_sur_un_titre_alternatif():
    assert (
        titles_match(
            "L'Attaque des Titans", ["Shingeki no Kyojin", "L'Attaque des Titans"]
        )
        is True
    )


def test_un_sur_titre_n_est_PAS_une_correspondance():
    """Le piege central. « One Piece Digital Colored Comics » commence par
    « One Piece » : l'accepter lierait la fiche a une autre oeuvre, et ca ne se
    verrait qu'en ouvrant un chapitre."""
    assert titles_match("One Piece Digital Colored Comics", ["One Piece"]) is False


def test_un_sous_titre_n_est_PAS_une_correspondance():
    assert titles_match("One", ["One Piece"]) is False


def test_aucun_titre_connu_ne_correspond_jamais():
    assert titles_match("One Piece", []) is False


def test_les_titres_vides_ne_correspondent_a_rien():
    """Sans ce garde, un `title_native` nul normalise en chaine vide ferait
    correspondre TOUTE source qui rend un titre vide."""
    assert titles_match("", ["One Piece", ""]) is False
    assert titles_match("One Piece", ["", None]) is False


def test_les_valeurs_nulles_sont_tolerees():
    """`title_english` et `title_native` sont nullables : les recevoir tels
    quels ne doit pas lever."""
    assert titles_match("One Piece", [None, "One Piece"]) is True
