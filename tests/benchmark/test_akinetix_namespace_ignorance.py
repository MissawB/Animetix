"""Ignorance par espace de noms : la moitie que le banc n'avait pas.

``expected_information_gain`` accepte un ``p_answer`` depuis le 2026-08-10, mais
sa docstring pose la condition qui rend le parametre utile : un ``p_answer``
IDENTIQUE pour tous les attributs multiplie tous les scores par la meme
constante et ne change aucun choix. Il ne sert que s'il **varie** d'un attribut
a l'autre.

Or l'oracle du banc n'avait qu'un taux d'ignorance uniforme. Il n'existait donc
rien a mesurer : ni joueur qui connait son genre mieux que son studio, ni
moteur capable d'en tenir compte. Ces tests couvrent la premiere moitie -- un
joueur simule dont l'ignorance depend de ce qu'on lui demande.

Rapport : docs/analysis/2026-08-16-akinetix-turn-budget-and-p-answer.md
"""

import random

import pytest

from scripts.benchmark.akinetix_eig.oracle import (
    DONT_KNOW,
    NO,
    YES,
    OracleConfig,
    answer,
    namespace_of,
)

# Un joueur plausible : il sait le genre de son oeuvre, rarement son studio.
GRID = {"genre": 0.02, "studio": 0.70, "tag": 0.25}


def config(**kwargs) -> OracleConfig:
    return OracleConfig(regime="truthful", dont_know_by_namespace=GRID, **kwargs)


# --- L'espace de noms d'un attribut ---------------------------------------


@pytest.mark.parametrize(
    "attribute,expected",
    [
        ("genre:Action", "genre"),
        ("studio:Bones", "studio"),
        ("fine:porte_une_epee", "fine"),
        ("era:dans les annees 2000", "era"),
        # Un theme peut contenir un deux-points : seul le PREMIER separe.
        ("theme:Space: The Final Frontier", "theme"),
    ],
)
def test_namespace_is_the_prefix_before_the_first_colon(attribute, expected):
    assert namespace_of(attribute) == expected


def test_an_attribute_without_a_colon_has_no_namespace():
    assert namespace_of("Action") is None


# --- L'ignorance suit ce qu'on demande ------------------------------------


def test_a_known_namespace_is_almost_always_answered():
    """Le genre : 2 % d'ignorance, donc le joueur repond presque toujours."""
    rng = random.Random(11)
    answers = [answer(True, config(), rng, "genre:Action") for _ in range(4000)]
    assert answers.count(DONT_KNOW) / 4000 == pytest.approx(0.02, abs=0.01)


def test_an_obscure_namespace_is_usually_not_answered():
    """Le studio : 70 %. C'est tout l'interet du parametre -- l'ecart."""
    rng = random.Random(11)
    answers = [answer(True, config(), rng, "studio:Bones") for _ in range(4000)]
    assert answers.count(DONT_KNOW) / 4000 == pytest.approx(0.70, abs=0.02)


def test_a_namespace_outside_the_grid_falls_back_to_the_flat_rate():
    """Rien d'invente : un espace non declare garde le taux uniforme."""
    rng = random.Random(5)
    cfg = config(dont_know_rate=0.4)
    answers = [answer(True, cfg, rng, "platform:Nintendo") for _ in range(4000)]
    assert answers.count(DONT_KNOW) / 4000 == pytest.approx(0.4, abs=0.02)


def test_the_answer_itself_is_unchanged_when_the_player_does_answer():
    """L'ignorance filtre les questions ; elle ne fausse pas les reponses."""
    rng = random.Random(2)
    cfg = OracleConfig(regime="truthful", dont_know_by_namespace={"genre": 0.0})
    assert answer(True, cfg, rng, "genre:Action") == YES
    assert answer(False, cfg, rng, "genre:Action") == NO


# --- Non-regression : l'ancien comportement doit etre intact --------------


def test_without_a_grid_the_oracle_is_bit_for_bit_the_old_one():
    """Aucune grille : meme reponses ET meme consommation d'aleatoire.

    Le flux aleatoire compte autant que les reponses -- le banc s'appuie sur
    des graines appariees, donc un tirage de plus decalerait toutes les parties
    et rendrait les comparaisons anterieures incomparables.
    """
    cfg = OracleConfig(regime="noisy", dont_know_rate=0.2)
    left = random.Random(123)
    right = random.Random(123)
    for _ in range(500):
        assert answer(True, cfg, left) == answer(True, cfg, right, "genre:Action")
    assert left.random() == right.random()


def test_a_grid_consumes_the_same_single_draw():
    """La grille change la PROBABILITE du tirage, jamais leur nombre."""
    cfg = config()
    with_grid = random.Random(77)
    without = random.Random(77)
    for _ in range(500):
        answer(True, cfg, with_grid, "studio:Bones")
        answer(True, OracleConfig(regime="truthful"), without)
    assert with_grid.random() == without.random()


# --- Le label doit distinguer les grilles ---------------------------------


def test_the_label_carries_the_grid():
    """Deux grilles differentes ne doivent pas porter le meme nom.

    Sans cela, deux lignes de resultat inconciliables se liraient comme des
    repetitions d'une meme mesure -- exactement le mode de panne silencieuse
    qui a laisse l'espace `theme:` vide pendant des mois.
    """
    flat = OracleConfig(regime="truthful", dont_know_rate=0.2)
    graded = OracleConfig(regime="truthful", dont_know_by_namespace=GRID)
    other = OracleConfig(regime="truthful", dont_know_by_namespace={"genre": 0.9})
    assert flat.label != graded.label
    assert graded.label != other.label


def test_the_flat_label_is_untouched():
    """Les labels deja publies ne bougent pas : les rapports restent lisibles."""
    assert OracleConfig(regime="noisy", dont_know_rate=0.2).label == "noisy+dk0.2"


# --- Validation -----------------------------------------------------------


def test_a_rate_outside_the_unit_interval_is_rejected():
    with pytest.raises(ValueError, match="studio"):
        OracleConfig(regime="truthful", dont_know_by_namespace={"studio": 1.4})


def test_the_config_stays_hashable():
    """`frozen=True` promet l'immuabilite : une grille ne doit pas la casser."""
    assert hash(config()) == hash(config())
