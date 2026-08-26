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

from evaluate_otaku_adapter import detect_corruption, verdict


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


def test_accepts_french_decimals_and_grouped_numbers():
    """Une decimale a la francaise est du vocabulaire courant pour un expert qui
    cite une note, un tirage ou une heure de diffusion. La branche `[:,;][0-9]`
    signalait les trois phrases ci-dessous, et `ft_bad > 0` declenchait NO-GO :
    la barriere refusait un adaptateur sain des qu'il citait un chiffre."""
    assert detect_corruption("Il obtient la note 8,5 sur 10 sur MyAnimeList.") == []
    assert detect_corruption("Le premier tome s'est vendu a 12,000 exemplaires.") == []
    assert detect_corruption("Il est diffuse a 23:30 sur Tokyo MX.") == []


def test_still_flags_punctuation_glued_digits_that_are_not_decimals():
    """L'exclusion vise les chiffres ENCADRES par des chiffres, pas la
    signature de juillet : « les suivantes :23 ans » reste de la corruption."""
    assert "digits_glued_to_words" in detect_corruption("les suivantes :23 ans")
    assert "digits_glued_to_words" in detect_corruption("le studio ,4 ans plus tard")


def test_the_corruption_verdict_is_comparative_like_the_accuracy_one():
    """`ft_bad > 0` rendait NO-GO des qu'une seule reponse portait un motif,
    meme si le stock en portait autant -- et `stock_bad` etait calcule sans
    jamais servir. La barriere ne pouvait pas constater que le mode d'echec
    vient de la BASE et non du fine-tune."""
    assert verdict(stock_ok=3, stock_bad=2, ft_ok=3, ft_bad=2)[0] == 0
    assert verdict(stock_ok=3, stock_bad=1, ft_ok=3, ft_bad=2)[0] == 1


def test_the_accuracy_verdict_stays_comparative():
    assert verdict(stock_ok=3, stock_bad=0, ft_ok=2, ft_bad=0)[0] == 1
    assert verdict(stock_ok=2, stock_bad=0, ft_ok=3, ft_bad=0)[0] == 0
