"""La politique `known` : preferer les questions auxquelles le joueur repondra.

Seconde moitie du dispositif ouvert par l'ignorance par espace de noms. Le
moteur en service score par EIG pur ; `known` pondere ce score par la
probabilite que le joueur donne une reponse INFORMATIVE, espace de noms par
espace de noms -- exactement ce que le parametre ``p_answer``
d'``expected_information_gain`` attendait depuis le 2026-08-10 sans jamais
etre branche.

Elle vit dans le banc, PAS dans le moteur : on mesure avant de servir.

Le test qui compte est le premier -- une grille uniforme doit laisser les
choix rigoureusement identiques a `eig`. C'est la propriete que la docstring du
moteur annonce ; si elle tombe, la mesure qui suit ne veut plus rien dire.

Rapport : docs/analysis/2026-08-16-akinetix-turn-budget-and-p-answer.md
"""

import random
from unittest.mock import MagicMock

import numpy as np
import pytest
from core.domain.services.akinetix_engine import AkinetixEngine

from scripts.benchmark.akinetix_eig.policies import (
    ALL_POLICIES,
    DEFAULT_ANSWER_RATES,
    SUBSTITUTED_POLICIES,
    known_propose,
    make_policy,
)

ITEMS = [
    {"id": 1, "title": "A", "genres": ["Action"], "studios": ["Bones"]},
    {"id": 2, "title": "B", "genres": ["Action"], "studios": ["Madhouse"]},
    {"id": 3, "title": "C", "genres": ["Romance"], "studios": ["Bones"]},
    {"id": 4, "title": "D", "genres": ["Romance"], "studios": ["Madhouse"]},
]
ATTRIBUTES = ["genre:Action", "genre:Romance", "studio:Bones", "studio:Madhouse"]
UNIFORM = np.array([0.25, 0.25, 0.25, 0.25])


def engine(seed: int = 0) -> AkinetixEngine:
    return AkinetixEngine(MagicMock(), rng=random.Random(seed))


# --- La propriete qui valide le dispositif --------------------------------


@pytest.mark.parametrize("rate", [1.0, 0.6, 0.25])
def test_a_uniform_grid_chooses_exactly_like_the_engine(rate):
    """Un ``p_answer`` constant multiplie tous les scores : aucun choix ne bouge.

    Verifie sur plusieurs constantes, et sur la MEME graine des deux cotes --
    la bande de variete tire au hasard parmi les quasi-optimaux, donc comparer
    des graines differentes ne prouverait rien.
    """
    flat = {namespace: rate for namespace in ("genre", "studio")}
    for seed in range(25):
        native = engine(seed)._propose_classical_question(
            ITEMS, ATTRIBUTES, UNIFORM, set()
        )
        weighted = known_propose(
            engine(seed), ITEMS, ATTRIBUTES, UNIFORM, set(), answer_rates=flat
        )
        assert weighted == native


def test_a_namespace_the_player_never_answers_is_never_chosen():
    """Taux nul : la question ne rapporte rien, donc elle ne doit pas sortir."""
    grid = {"genre": 1.0, "studio": 0.0}
    chosen = {
        known_propose(engine(seed), ITEMS, ATTRIBUTES, UNIFORM, set(), grid)
        for seed in range(40)
    }
    assert chosen and all(attr.startswith("genre:") for attr in chosen)


def test_the_grid_shifts_the_choice_when_the_gap_is_wide_enough():
    """Le contrepoint : sans ecart suffisant, rien ne bouge -- avec, si."""
    penalised = {"genre": 1.0, "studio": 0.05}
    chosen = {
        known_propose(engine(seed), ITEMS, ATTRIBUTES, UNIFORM, set(), penalised)
        for seed in range(40)
    }
    assert not any(attr.startswith("studio:") for attr in chosen)


def test_an_unlisted_namespace_keeps_its_full_weight():
    """Rien d'invente : un espace hors grille est traite comme repondable."""
    grid = {"studio": 0.0}
    chosen = {
        known_propose(engine(seed), ITEMS, ATTRIBUTES, UNIFORM, set(), grid)
        for seed in range(40)
    }
    assert chosen == {"genre:Action", "genre:Romance"}


# --- Contrat commun aux politiques ----------------------------------------


def test_an_already_asked_attribute_is_not_proposed_again():
    asked = {"genre:Action", "genre:Romance"}
    chosen = known_propose(engine(1), ITEMS, ATTRIBUTES, UNIFORM, asked)
    assert chosen not in asked


def test_no_candidate_left_returns_none():
    assert known_propose(engine(1), ITEMS, ATTRIBUTES, UNIFORM, set(ATTRIBUTES)) is None


def test_an_empty_posterior_returns_none():
    assert known_propose(engine(1), ITEMS, ATTRIBUTES, np.array([]), set()) is None


def test_the_policy_is_registered_and_substitutable():
    """Sans enregistrement, `--arms known` leverait au parsing du bras."""
    assert "known" in ALL_POLICIES
    assert "known" in SUBSTITUTED_POLICIES
    policy = make_policy(engine(0), "known")
    assert policy(ITEMS, ATTRIBUTES, UNIFORM, set()) in ATTRIBUTES


# --- La grille declaree ---------------------------------------------------


def test_the_default_grid_is_a_valid_probability_per_namespace():
    assert DEFAULT_ANSWER_RATES
    assert all(0.0 <= rate <= 1.0 for rate in DEFAULT_ANSWER_RATES.values())


def test_the_default_grid_covers_every_namespace_the_engine_emits():
    """Un espace oublie serait traite comme parfaitement connu, en silence.

    C'est le mode de panne de ce dispositif : la grille se desynchronise des
    attributs emis, et la ponderation devient partielle sans que rien ne le
    signale -- ce qui est arrive a `theme:`.
    """
    from core.domain.services.akinetix.attributes import item_attribute_set

    rich = {
        "id": 1,
        "genres": ["Action"],
        "tags": ["Magic"],
        "studios": ["Bones"],
        "themes": ["Survie"],
        "source": "MANGA",
        "format": "TV",
        "episode_count": 12,
        "platforms": ["Nintendo Switch"],
        "year": 2015,
    }
    emitted = {
        attr.partition(":")[0]
        for attr in item_attribute_set(rich, {"1": {"porte_une_epee": True}})
    }
    assert emitted <= set(
        DEFAULT_ANSWER_RATES
    ), f"espaces sans taux declare : {sorted(emitted - set(DEFAULT_ANSWER_RATES))}"
