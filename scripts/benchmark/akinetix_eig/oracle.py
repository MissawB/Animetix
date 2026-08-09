"""Regimes de reponse du joueur simule.

Trois regimes, dont deux sans aucun parametre invente :

- ``truthful`` : le catalogue EST la reponse. Mal specifie vis-a-vis du moteur,
  qui suppose 10 % d'erreur -- c'est justement ce qui en fait un test.
- ``noisy``    : exactement le modele que le moteur suppose (p_tp / p_fp). Le
  moteur corrige sa propre copie : a lire comme une borne haute.
- ``dont_know_rate`` : part des questions auxquelles le joueur ne sait pas
  repondre. Balaye sur une grille declaree plutot que fixe a un taux devine.

Spec : docs/specs/2026-08-09-akinetix-eig-prod-benchmark-design.md
"""

import random
from dataclasses import dataclass

from core.domain.services.akinetix import eig

YES = "OUI"
NO = "NON"
DONT_KNOW = "JE NE SAIS PAS"

REGIMES = ("truthful", "noisy")


@dataclass(frozen=True)
class OracleConfig:
    """Parametrage d'un joueur simule.

    ``p_tp`` / ``p_fp`` ne servent qu'au regime ``noisy`` ; leurs valeurs par
    defaut sont celles du moteur, pour que ce regime reste exactement le
    modele suppose et pas une variante.
    """

    regime: str = "truthful"
    dont_know_rate: float = 0.0
    p_tp: float = eig.P_TRUE_POSITIVE
    p_fp: float = eig.P_FALSE_POSITIVE

    def __post_init__(self) -> None:
        if self.regime not in REGIMES:
            raise ValueError(f"regime inconnu : {self.regime!r} (attendu {REGIMES})")
        if not 0.0 <= self.dont_know_rate <= 1.0:
            raise ValueError(f"dont_know_rate hors [0,1] : {self.dont_know_rate}")

    @property
    def label(self) -> str:
        return f"{self.regime}+dk{self.dont_know_rate:g}"


def answer(has_attr: bool, cfg: OracleConfig, rng: random.Random) -> str:
    """Reponse du joueur a une question dont la cible porte (ou non) l'attribut.

    Le tirage d'ignorance est consomme en premier et TOUJOURS, y compris quand
    le taux est nul : les regimes restent ainsi alignes sur le meme flux
    aleatoire, ce qui rend les grilles comparables entre elles.
    """
    if rng.random() < cfg.dont_know_rate:
        return DONT_KNOW
    if cfg.regime == "truthful":
        return YES if has_attr else NO
    p_yes = cfg.p_tp if has_attr else cfg.p_fp
    return YES if rng.random() < p_yes else NO
