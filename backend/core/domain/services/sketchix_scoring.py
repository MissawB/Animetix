"""Sketchix — noter un dessin par style.

Le pourcentage est une transformation affine bornée du cosinus entre
l'embedding du dessin et celui de l'image de référence du sujet. Chaque style
(`character`, `poster`, `manga`) a sa cible — encodeur, collection du vector
store, media_type — et SES bornes : celles de CCIP ne valent rien pour CLIP.
Les bornes viennent de `scripts/sketchix_calibrate.py --style …` (voir la
spec v2, section 5, et la v1, section 4.3) : un « faux » médian rend 0, une
autre image du MÊME sujet rend 100. Entre les deux, linéaire. Ces nombres
sont mesurés, jamais devinés — un style sans mesure est `None`, refusé par
la vue avant tout coût, et refusé ici par `score_drawing` si elle y arrive.
"""

import logging
import math
from dataclasses import dataclass
from typing import Callable, Dict, List, Optional, Sequence, Tuple

from core.domain.exceptions import InferenceError
from core.utils.model_registry import ANIME_CLIP_MODEL_ID
from core.utils.security import safe_http_request

from .visual_index import vector_key


@dataclass(frozen=True)
class Target:
    """Où vit la référence d'un style et avec quoi on l'encode.

    `collection is None` : pas de vector store pour ce style (la planche manga
    est ingérée hors index) — la référence vient toujours des octets et le
    rang de reconnaissance n'existe pas."""

    encoder: str  # "ccip" | "clip"
    collection: Optional[str]
    media_type: Optional[str]


TARGETS: Dict[str, Target] = {
    "character": Target("ccip", "character_ccip_space", "Character"),
    "poster": Target("clip", "unified_clip_space", "Anime"),
    "manga": Target("clip", None, None),
}

# Bornes (FLOOR, CEIL) par style ; `None` = non calibré.
#
# `character` : valeurs MESURÉES le 2026-09-11 par `scripts/sketchix_calibrate.py`
# sur un jeu One Piece (Luffy référence, 2 images alternatives, 5 autres
# personnages principaux) — voir la spec v1, section 4.3, pour le tableau
# complet et les URLs. Écart CEIL - FLOOR = 0.31, largement au-dessus du seuil
# d'arrêt de 0.15.
#
# Rejouée le 2026-09-12 (« Mesure 2 », spec v1 section 4.3) sur des croquis
# PROXY (cartes de contours générées depuis la référence, pas des dessins à
# la main). Le proxy le plus fidèle (contours complets) note SOUS le
# gribouillis aléatoire — la règle de relèvement de FLOOR ne s'est donc pas
# déclenchée et les deux constantes restent inchangées. Concern documenté :
# un vrai croquis de joueur pourrait aussi tomber sous FLOOR. Ne pas
# considérer ces bornes comme validées pour de vrais dessins avant une
# mesure sur de vrais exports de canvas (voir « Suivi » dans la spec).
#
# `poster` : MESURÉ le 2026-09-12 (spec v2, section 9, jaquettes One Piece —
# proxies, pas de vrais croquis) mais reste `None` : écart CEIL - FLOOR =
# -0.0012, très sous le seuil d'arrêt de 0.15. Le CLIP anime
# (`anime-style-tag-clip`) encode un style d'illustration générique, pas
# l'identité d'une œuvre — un canvas blanc et une jaquette d'un autre anime
# sont presque aussi « proches » l'une de l'autre qu'une vraie paire liée.
# Recalibrer avec un autre encodeur reste à discuter.
#
# `manga` : non mesuré — aucune case réelle de MangaZero disponible sur ce
# poste, et une jaquette ne doit pas se substituer à une case (mesurerait la
# couverture, pas la case). Reste `None` tant qu'une case réelle n'est pas
# ingérée. Renseigner un style ici, avec la date et le tableau dans la spec
# v2 section 9, est l'unique geste qui ouvre la note IA pour ce style.
# Mesure 3, le 2026-09-18 (spec v2, section 9, proxies de TRAIT sur Tanjirou,
# `scripts/sketchix_proxies.py`) : le canvas ne dessine qu'en noir
# (`INK = '#000000'`, sketchEngine.ts), et sur du trait CCIP ne sépare pas
# l'identité — croquis du bon personnage 0,46-0,61, croquis d'un AUTRE
# personnage 0,57, gribouillis 0,55 ; avec une ancre elle-même en trait, le
# gribouillis monte à 0,84 et les autres personnages à 0,63-0,77, au niveau
# du bon. Avec ces bornes, un bon croquis valait 19 %, un mauvais personnage
# 6 % : un pourcentage qui ne mesure rien ne se facture pas (6 Bx). Même règle
# que `poster` : `None`, le mode IA est refusé (409 avant tout coût), le vote
# reste ouvert. Ce qui rouvrirait la note : de la COULEUR sur le canvas —
# proxies coloriés : bon personnage 0,93 (aplats + contours) / 0,63 (aplats),
# autre personnage 0,35 / 0,47 — puis une remesure sur de vrais exports.
_CHARACTER_BOUNDS: Tuple[float, float] = (0.55, 0.86)
BOUNDS: Dict[str, Optional[Tuple[float, float]]] = {
    "character": None,
    "poster": None,
    "manga": None,
}

# Alias v1 : l'échelle CCIP mesurée sur des PHOTOS (2026-09-11) reste lisible
# sous ses noms historiques (script, tests, spec section 4.3) et servira de
# point de départ le jour où le canvas aura de la couleur ; elle n'ouvre plus
# la note IA (voir Mesure 3).
FLOOR, CEIL = _CHARACTER_BOUNDS


def is_calibrated(style: str) -> bool:
    return BOUNDS.get(style) is not None


def calibrated_styles() -> List[str]:
    """Lu à chaque appel (pas figé à l'import) : la table est la vérité."""
    return [s for s in TARGETS if is_calibrated(s)]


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
    """Une passe d'encodeur par dessin. Quand le style a une collection, la
    référence est lue dans le vector store (0 GPU) et n'est ré-encodée que si
    le sujet n'y est pas ; sans collection elle est encodée depuis les octets
    fournis (ou téléchargés)."""

    def __init__(
        self, inference_engine, vector_store, fetch: Callable = safe_http_request
    ):
        self.inference_engine = inference_engine
        self.vector_store = vector_store
        self._fetch = fetch

    @staticmethod
    def _target(style: str) -> Target:
        try:
            return TARGETS[style]
        except KeyError:
            raise ValueError(f"Style Sketchix inconnu : {style!r}") from None

    def _checked(self, vector: List[float], what: str) -> List[float]:
        if not vector:
            raise InferenceError(
                f"{what} a rendu un vecteur vide — refus de noter avec."
            )
        return list(vector)

    def _encode(self, style: str, data: bytes, what: str) -> List[float]:
        """Route sur l'encodeur du style : CCIP pour les personnages, le CLIP
        anime de la recherche visuelle pour les jaquettes et les planches."""
        target = self._target(style)
        if target.encoder == "ccip":
            vec = self.inference_engine.get_character_embedding(data)
        else:
            vec = self.inference_engine.get_image_embedding(
                data, model_id=ANIME_CLIP_MODEL_ID
            )
        return self._checked(vec, f"{target.encoder.upper()} ({what})")

    def reference_vector(
        self,
        style: str,
        external_id: str,
        image_url: Optional[str] = None,
        image_bytes: Optional[bytes] = None,
    ) -> List[float]:
        target = self._target(style)
        if target.collection:
            key = vector_key(target.media_type or "", external_id)
            stored = self.vector_store.get_vector(target.collection, key)
            if stored:
                return list(stored)
        if image_bytes is None:
            if not image_url:
                raise ValueError(
                    f"Référence {style}:{external_id} : ni octets ni URL fournis"
                )
            image_bytes = self._fetch("GET", image_url, timeout=15).content
        return self._encode(style, image_bytes, f"référence {style}:{external_id}")

    def score_drawing(
        self, style: str, png: bytes, reference_vec: List[float], external_id: str
    ) -> ScoreResult:
        target = self._target(style)
        bounds = BOUNDS.get(style)
        if bounds is None:
            # La vue refuse ce style en 409 bien avant : arriver ici est un
            # bug de câblage, pas une situation à rattraper par un score.
            raise ValueError(f"Style Sketchix non calibré : {style!r}")
        floor, ceil = bounds
        drawing = self._encode(style, png, "dessin")
        raw = cosine(drawing, reference_vec)
        rank: Optional[int] = None
        if target.collection:
            key = vector_key(target.media_type or "", external_id)
            try:
                top = self.vector_store.search_by_vector(
                    target.collection, drawing, limit=TOP_K
                )
                ids = [row.get("id") for row in top]
                if key in ids:
                    rank = ids.index(key) + 1
            except (
                Exception
            ) as e:  # le rang est un bonus : sa panne ne coûte pas la note
                logger.warning(f"Sketchix : recherche de voisins impossible ({e})")
        return ScoreResult(
            score=percent_from_cosine(raw, floor, ceil), raw=raw, recognized_rank=rank
        )
