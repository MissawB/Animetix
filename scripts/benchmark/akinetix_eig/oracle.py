"""Regimes de reponse du joueur simule.

Trois regimes, dont deux sans aucun parametre invente :

- ``truthful`` : le catalogue EST la reponse. Mal specifie vis-a-vis du moteur,
  qui suppose 10 % d'erreur -- c'est justement ce qui en fait un test.
- ``noisy``    : exactement le modele que le moteur suppose (p_tp / p_fp). Le
  moteur corrige sa propre copie : a lire comme une borne haute.
- ``dont_know_rate`` : part des questions auxquelles le joueur ne sait pas
  repondre. Balaye sur une grille declaree plutot que fixe a un taux devine.
- ``dont_know_by_namespace`` : le meme, mais **par espace de noms**. Un joueur
  connait le genre de son oeuvre et rarement son studio ; un taux uniforme ne
  peut pas representer cela, et sans cet ecart le ``p_answer`` du moteur n'a
  rien a exploiter -- multiplie par une constante, il ne change aucun choix
  (cf. la docstring d'``expected_information_gain``).

Spec : docs/specs/2026-08-09-akinetix-eig-prod-benchmark-design.md
"""

import random
from dataclasses import dataclass, field
from typing import Dict, Mapping, Optional, Tuple

from core.domain.services.akinetix import eig

YES = "OUI"
NO = "NON"
DONT_KNOW = "JE NE SAIS PAS"

REGIMES = ("truthful", "noisy")


def namespace_of(attribute: str) -> Optional[str]:
    """Espace de noms d'un attribut : le prefixe avant le PREMIER deux-points.

    Le premier seulement -- un theme peut en contenir (« theme:Space: The Final
    Frontier »), et couper au dernier lui inventerait un espace de noms.
    """
    head, separator, _ = str(attribute).partition(":")
    return head if separator else None


@dataclass(frozen=True)
class OracleConfig:
    """Parametrage d'un joueur simule.

    ``p_tp`` / ``p_fp`` ne servent qu'au regime ``noisy`` ; leurs valeurs par
    defaut sont celles du moteur, pour que ce regime reste exactement le
    modele suppose et pas une variante.

    ``dont_know_by_namespace`` est stocke en tuple trie plutot qu'en dict :
    ``frozen=True`` promet une configuration immuable et hachable, et un dict
    la rendrait silencieusement ni l'un ni l'autre. La grille se lit par la
    propriete ``namespace_rates``.
    """

    regime: str = "truthful"
    dont_know_rate: float = 0.0
    p_tp: float = eig.P_TRUE_POSITIVE
    p_fp: float = eig.P_FALSE_POSITIVE
    dont_know_by_namespace: Tuple[Tuple[str, float], ...] = field(default=())

    def __init__(
        self,
        regime: str = "truthful",
        dont_know_rate: float = 0.0,
        p_tp: float = eig.P_TRUE_POSITIVE,
        p_fp: float = eig.P_FALSE_POSITIVE,
        dont_know_by_namespace: Optional[Mapping[str, float]] = None,
    ) -> None:
        # `__init__` explicite pour accepter un mapping a l'appel tout en
        # stockant un tuple : l'appelant ecrit une grille lisible, la config
        # reste immuable.
        object.__setattr__(self, "regime", regime)
        object.__setattr__(self, "dont_know_rate", dont_know_rate)
        object.__setattr__(self, "p_tp", p_tp)
        object.__setattr__(self, "p_fp", p_fp)
        object.__setattr__(
            self,
            "dont_know_by_namespace",
            tuple(sorted((dont_know_by_namespace or {}).items())),
        )
        self.__post_init__()

    def __post_init__(self) -> None:
        if self.regime not in REGIMES:
            raise ValueError(f"regime inconnu : {self.regime!r} (attendu {REGIMES})")
        if not 0.0 <= self.dont_know_rate <= 1.0:
            raise ValueError(f"dont_know_rate hors [0,1] : {self.dont_know_rate}")
        for name, rate in self.dont_know_by_namespace:
            if not 0.0 <= rate <= 1.0:
                raise ValueError(f"taux hors [0,1] pour {name!r} : {rate}")

    @property
    def namespace_rates(self) -> Dict[str, float]:
        return dict(self.dont_know_by_namespace)

    def ignorance_for(self, attribute: Optional[str]) -> float:
        """Taux d'ignorance applicable a une question donnee.

        Un espace de noms absent de la grille garde le taux uniforme : la
        grille declare ce qu'on sait, elle n'invente rien pour le reste.
        """
        if not self.dont_know_by_namespace or attribute is None:
            return self.dont_know_rate
        namespace = namespace_of(attribute)
        return self.namespace_rates.get(namespace, self.dont_know_rate)

    @property
    def label(self) -> str:
        """Nom porte par les resultats. Il DOIT distinguer deux grilles.

        Deux mesures inconciliables sous un meme label se liraient comme deux
        repetitions d'une meme mesure.
        """
        base = f"{self.regime}+dk{self.dont_know_rate:g}"
        if not self.dont_know_by_namespace:
            return base
        grid = ",".join(f"{name}{rate:g}" for name, rate in self.dont_know_by_namespace)
        return f"{base}+ns[{grid}]"


def answer(
    has_attr: bool,
    cfg: OracleConfig,
    rng: random.Random,
    attribute: Optional[str] = None,
) -> str:
    """Reponse du joueur a une question dont la cible porte (ou non) l'attribut.

    Le tirage d'ignorance est consomme en premier et TOUJOURS, y compris quand
    le taux est nul : les regimes restent ainsi alignes sur le meme flux
    aleatoire, ce qui rend les grilles comparables entre elles. ``attribute``
    ne change QUE la probabilite de ce tirage, jamais leur nombre -- sans quoi
    une grille decalerait toutes les parties et rendrait les mesures
    anterieures incomparables.
    """
    if rng.random() < cfg.ignorance_for(attribute):
        return DONT_KNOW
    if cfg.regime == "truthful":
        return YES if has_attr else NO
    p_yes = cfg.p_tp if has_attr else cfg.p_fp
    return YES if rng.random() < p_yes else NO
