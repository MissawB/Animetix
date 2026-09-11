"""Sketchix — noter un dessin par CCIP.

Le pourcentage est une transformation affine bornée du cosinus entre
l'embedding CCIP du dessin et celui de l'image de référence du personnage.
FLOOR et CEIL viennent de `scripts/sketchix_calibrate.py` (voir la spec,
section 4.3) : un « faux » médian rend 0, une autre image du MÊME personnage
rend 100. Entre les deux, linéaire. Ces deux nombres sont mesurés, jamais
devinés — un pourcentage qui a l'air juste sans l'être est exactement la
panne que ce projet refuse.
"""

import math
from typing import Sequence

# Valeurs MESURÉES le 2026-09-11 par `scripts/sketchix_calibrate.py` sur un
# jeu One Piece (Luffy référence, 2 images alternatives, 5 autres personnages
# principaux) — voir la spec, section 4.3, pour le tableau complet et les
# URLs. Écart CEIL - FLOOR = 0.31, largement au-dessus du seuil d'arrêt de 0.15.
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
