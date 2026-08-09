from dataclasses import dataclass
from typing import Literal, Optional

Band = Literal["clear", "escalate", "block"]


@dataclass(frozen=True)
class BandPolicy:
    """Traduit un score de classifieur en bande, pour UN chemin donne.

    ``block_at`` est inclusif, ``clear_below`` est exclusif : un score
    exactement egal a ``clear_below`` escalade. Ce choix va dans le sens
    prudent des deux cotes — on n'elargit ni la bande qui bloque sans second
    avis, ni celle qui saute le controle modele.

    ``clear_below=None`` decrit le chemin recherche, qui n'a aucun LLM vers
    qui escalader (cf. design section 4.4) : la bande d'escalade y est vide.
    """

    block_at: float
    clear_below: Optional[float] = None

    def __post_init__(self) -> None:
        for name, value in (
            ("block_at", self.block_at),
            ("clear_below", self.clear_below),
        ):
            if value is None:
                continue
            if not 0.0 <= value <= 1.0:
                raise ValueError(f"{name} must lie in [0, 1], got {value!r}")

        if self.clear_below is not None and self.clear_below > self.block_at:
            raise ValueError(
                f"clear_below ({self.clear_below}) must not exceed "
                f"block_at ({self.block_at})"
            )

    def decide(self, score: float) -> Band:
        if score >= self.block_at:
            return "block"
        if self.clear_below is None or score < self.clear_below:
            return "clear"
        return "escalate"
