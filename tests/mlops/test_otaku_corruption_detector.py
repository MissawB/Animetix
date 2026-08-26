"""Le detecteur vise le mode d'echec de juillet, pas une notion vague de qualite.

Sortie reelle de `otaku-qwen:7b` a l'epoque : « Le heros est Izanagi Eikichi1
… suivantes :23 ans … auprès 0 … pas moins1400 votes d'admiration2 …
incontournable22 ». Chiffres colles aux mots, noms propres inventes.
"""

import pathlib
import sys

sys.path.insert(
    0, str(pathlib.Path(__file__).resolve().parents[2] / "scripts" / "training")
)

from evaluate_otaku_adapter import detect_corruption


def test_flags_digits_glued_to_words():
    corrupted = "Le heros est Izanagi Eikichi1 et il jouit d'une popularite22"
    assert "digits_glued_to_words" in detect_corruption(corrupted)


def test_flags_digits_glued_after_punctuation():
    assert "digits_glued_to_words" in detect_corruption("les suivantes :23 ans")


def test_accepts_a_clean_grounded_answer():
    clean = "Le heros de Chainsaw Man est Denji, un jeune homme endette."
    assert detect_corruption(clean) == []


def test_accepts_legitimate_numbers_with_spacing():
    """Une annee ou un compte correctement espace n'est PAS le motif de panne.
    Un detecteur qui les signale rendrait la barriere inutilisable."""
    assert detect_corruption("Diffuse en 2022, il compte 12 episodes.") == []


def test_accepts_domain_sigles_and_ordinals():
    """Vocabulaire anime/manga courant : sigles et ordinaux ne sont PAS de la
    corruption. Le regex initial (branche chiffre-puis-lettre, et lettre-puis-
    chiffre sans seuil de longueur) les signalait a tort -- une bonne reponse
    mentionnant "OP2" ou "la 2e saison" aurait fait echouer la barriere."""
    assert (
        detect_corruption("Le 1er episode de la 2e saison est en 4K, avec OP2 et ED1.")
        == []
    )
