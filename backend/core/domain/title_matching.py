"""Correspondance de titres entre le catalogue et une source Suwayomi.

Fonctions pures, sans dépendance : la table de tests EST la spécification.
"""

import re
import unicodedata
from typing import Iterable, Optional

# Tout ce qui n'est ni lettre, ni chiffre, ni espace. Les sources ponctuent au
# petit bonheur (`Re:Zero`, `Re-Zero`) sans que ce soit une œuvre différente :
# la ponctuation est RETIRÉE, elles s'unifient donc en `rezero`.
# L'espace, lui, n'est jamais supprimé — seulement compacté. `Re Zero` reste
# `re zero` et ne correspond PAS à `rezero`. C'est un faux négatif assumé : il
# laisse une liaison absente, ce qui se voit, là où l'inverse laisserait une
# liaison fausse, qui se lit.
_NON_ALNUM = re.compile(r"[^\w\s]", re.UNICODE)
_SPACES = re.compile(r"\s+")


def normalize_title(raw: Optional[str]) -> str:
    """Minuscules, accents et ponctuation retirés, espaces compactés."""
    if not raw:
        return ""
    # NFKD sépare la lettre de son accent ; le filtre retire les accents seuls.
    decomposed = unicodedata.normalize("NFKD", raw)
    without_accents = "".join(c for c in decomposed if not unicodedata.combining(c))
    stripped = _NON_ALNUM.sub("", without_accents.lower())
    return _SPACES.sub(" ", stripped).strip()


def titles_match(
    candidate: Optional[str], known_titles: Iterable[Optional[str]]
) -> bool:
    """Correspondance EXACTE après normalisation, jamais approximative.

    Volontairement strict. Accepter un sur-titre lierait la fiche « One Piece »
    à « One Piece Digital Colored Comics » sans que rien ne le signale — et une
    liaison fausse est pire qu'une liaison absente : l'absence se voit, l'erreur
    se lit.

    Un titre vide ne correspond à rien : sans ce garde, un `title_native` nul
    ferait correspondre toute source rendant un titre vide.
    """
    normalized_candidate = normalize_title(candidate)
    if not normalized_candidate:
        return False
    return any(
        normalize_title(known) == normalized_candidate
        for known in known_titles
        if normalize_title(known)
    )
