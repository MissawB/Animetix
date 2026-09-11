"""Sketchix — noter un dessin par CCIP.

Le pourcentage est une transformation affine bornée du cosinus entre
l'embedding CCIP du dessin et celui de l'image de référence du personnage.
FLOOR et CEIL viennent de `scripts/sketchix_calibrate.py` (voir la spec,
section 4.3) : un « faux » médian rend 0, une autre image du MÊME personnage
rend 100. Entre les deux, linéaire. Ces deux nombres sont mesurés, jamais
devinés — un pourcentage qui a l'air juste sans l'être est exactement la
panne que ce projet refuse.
"""

import logging
import math
from dataclasses import dataclass
from typing import Callable, List, Optional, Sequence

from core.domain.exceptions import InferenceError
from core.utils.security import safe_http_request

from .visual_index import vector_key

# Valeurs MESURÉES le 2026-09-11 par `scripts/sketchix_calibrate.py` sur un
# jeu One Piece (Luffy référence, 2 images alternatives, 5 autres personnages
# principaux) — voir la spec, section 4.3, pour le tableau complet et les
# URLs. Écart CEIL - FLOOR = 0.31, largement au-dessus du seuil d'arrêt de 0.15.
#
# Rejouée le 2026-09-12 (« Mesure 2 », spec section 4.3) sur des croquis
# PROXY (cartes de contours générées depuis la référence, pas des dessins à
# la main). Le proxy le plus fidèle (contours complets) note SOUS le
# gribouillis aléatoire — la règle de relèvement de FLOOR ne s'est donc pas
# déclenchée et les deux constantes restent inchangées. Concern documenté :
# un vrai croquis de joueur pourrait aussi tomber sous FLOOR. Ne pas
# considérer ces bornes comme validées pour de vrais dessins avant une
# mesure sur de vrais exports de canvas (voir « Suivi » dans la spec).
FLOOR = 0.55
CEIL = 0.86


def cosine(a: Sequence[float], b: Sequence[float]) -> float:
    if len(a) != len(b):
        raise ValueError(f"Dimensions différentes : {len(a)} vs {len(b)}")
    dot = sum(x * y for x, y in zip(a, b, strict=True))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    if na == 0.0 or nb == 0.0:
        raise ValueError("Cosinus d'un vecteur nul : indéfini")
    return dot / (na * nb)


def percent_from_cosine(raw: float, floor: float = FLOOR, ceil: float = CEIL) -> int:
    if math.isnan(raw):
        raise ValueError("Cosinus NaN : pas un résultat")
    if ceil <= floor:
        raise ValueError("Calibration invalide : CEIL doit dépasser FLOOR")
    t = (raw - floor) / (ceil - floor)
    t = max(0.0, min(1.0, t))
    return int(round(t * 100))


logger = logging.getLogger("animetix.sketchix")

TOP_K = 10


@dataclass(frozen=True)
class ScoreResult:
    score: int
    raw: float
    recognized_rank: Optional[int]


class SketchixScoringService:
    """Une passe CCIP par dessin. La référence est lue dans le vector store
    (0 GPU) et n'est ré-encodée que si le personnage n'y est pas."""

    COLLECTION = "character_ccip_space"
    MEDIA_TYPE = "Character"

    def __init__(
        self, inference_engine, vector_store, fetch: Callable = safe_http_request
    ):
        self.inference_engine = inference_engine
        self.vector_store = vector_store
        self._fetch = fetch

    def _checked(self, vector: List[float], what: str) -> List[float]:
        if not vector:
            raise InferenceError(
                f"{what} a rendu un vecteur vide — refus de noter avec."
            )
        return list(vector)

    def reference_vector(self, external_id: str, image_url: str) -> List[float]:
        key = vector_key(self.MEDIA_TYPE, external_id)
        stored = self.vector_store.get_vector(self.COLLECTION, key)
        if stored:
            return list(stored)
        response = self._fetch("GET", image_url, timeout=15)
        return self._checked(
            self.inference_engine.get_character_embedding(response.content),
            f"CCIP (référence {key})",
        )

    def score_drawing(
        self, png: bytes, reference_vec: List[float], external_id: str
    ) -> ScoreResult:
        drawing = self._checked(
            self.inference_engine.get_character_embedding(png), "CCIP (dessin)"
        )
        raw = cosine(drawing, reference_vec)
        target = vector_key(self.MEDIA_TYPE, external_id)
        rank: Optional[int] = None
        try:
            top = self.vector_store.search_by_vector(
                self.COLLECTION, drawing, limit=TOP_K
            )
            ids = [row.get("id") for row in top]
            if target in ids:
                rank = ids.index(target) + 1
        except Exception as e:  # le rang est un bonus : sa panne ne coûte pas la note
            logger.warning(f"Sketchix : recherche de voisins impossible ({e})")
        return ScoreResult(
            score=percent_from_cosine(raw), raw=raw, recognized_rank=rank
        )
