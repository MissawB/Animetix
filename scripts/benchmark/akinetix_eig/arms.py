"""Un bras du banc : une politique de question ET un reglage d'arret.

Le banc a d'abord compare des politiques de SELECTION. La mesure a montre que
la selection n'est plus le facteur limitant : les defaites sont des devinettes
fausses et des epuisements de tours, qui relevent de la REGLE D'ARRET. Un bras
porte donc quatre choses, pas une :

- la politique de question (``legacy`` / ``full`` / ``eig`` / ``known``) ;
- la poursuite apres une proposition refusee (``+resume``) ;
- le seuil de confiance qui declenche une proposition (``@0.8``) ;
- le nombre minimal de questions avant la premiere (``:5``) ;
- le budget total de questions (``!25``), qui sans cela est derive du vivier.

Le budget est entre dans le bras le 2026-08-16, quand il a cesse d'etre une
constante : mesurer ce que son extension rapporte exige de rejouer l'ANCIEN
budget sur les memes cibles, donc de pouvoir le forcer.

Les trois derniers sont indissociables du premier pour comparer : livrer la
poursuite a rendu une devinette fausse BON MARCHE, donc le seuil regle avant
elle n'a plus de raison d'etre optimal. C'est ce que ces bras permettent de
mesurer au lieu de le supposer.

Syntaxe : ``<politique>[+resume][@<seuil>][:<min_questions>][!<budget>]``
Exemples : ``eig``, ``eig+resume``, ``eig+resume@0.6``, ``legacy@0.9:8``,
``eig+resume!25``
"""

from dataclasses import dataclass
from typing import Optional

from scripts.benchmark.akinetix_eig.policies import ALL_POLICIES


@dataclass(frozen=True)
class Arm:
    """Un bras comparable. ``label`` est la forme canonique, re-parsable."""

    policy: str
    resume: bool = False
    threshold: Optional[float] = None  # None = valeur du moteur
    min_steps: Optional[int] = None  # None = valeur du moteur
    max_steps: Optional[int] = None  # None = budget derive du vivier

    @property
    def label(self) -> str:
        label = self.policy
        if self.resume:
            label += "+resume"
        if self.threshold is not None:
            label += f"@{self.threshold:g}"
        if self.min_steps is not None:
            label += f":{self.min_steps}"
        if self.max_steps is not None:
            label += f"!{self.max_steps}"
        return label


def parse_arm(label: str) -> Arm:
    """Lit un bras depuis sa forme textuelle. Leve sur toute forme inconnue."""
    rest = label.strip()
    min_steps: Optional[int] = None
    threshold: Optional[float] = None
    max_steps: Optional[int] = None

    # Lu en PREMIER, donc en dernier dans l'etiquette : le budget suit tous les
    # autres reglages, et le decouper d'abord evite qu'un `!` se retrouve dans
    # ce que `@` ou `:` interpretent.
    if "!" in rest:
        rest, raw_max = rest.rsplit("!", 1)
        try:
            max_steps = int(raw_max)
        except ValueError:
            raise ValueError(f"budget invalide dans {label!r}") from None
        if max_steps < 1:
            raise ValueError(f"budget non strictement positif dans {label!r}")

    if ":" in rest:
        rest, raw_min = rest.rsplit(":", 1)
        try:
            min_steps = int(raw_min)
        except ValueError:
            raise ValueError(f"min_questions invalide dans {label!r}") from None
        if min_steps < 0:
            raise ValueError(f"min_questions negatif dans {label!r}")

    if "@" in rest:
        rest, raw_threshold = rest.rsplit("@", 1)
        try:
            threshold = float(raw_threshold)
        except ValueError:
            raise ValueError(f"seuil invalide dans {label!r}") from None
        if not 0.0 < threshold <= 1.0:
            raise ValueError(f"seuil hors ]0,1] dans {label!r}")

    resume = rest.endswith("+resume")
    if resume:
        rest = rest[: -len("+resume")]

    if rest not in ALL_POLICIES:
        raise ValueError(f"politique inconnue : {rest!r} (attendu {ALL_POLICIES})")

    return Arm(
        policy=rest,
        resume=resume,
        threshold=threshold,
        min_steps=min_steps,
        max_steps=max_steps,
    )
