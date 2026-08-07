"""Transformations d'obfuscation, deterministes et pures.

C'est sur ces variantes que le papier revendique 26 points de F1 d'avance des
classifieurs CPU sur les modeles GPU. On les fabrique donc nous-memes plutot
que de croire le chiffre : le banc rapporte le rappel « obfusque » separement
du rappel « clair ».

Deterministes a dessein — un corpus qui change a chaque execution rendrait
deux rapports incomparables.
"""

import base64
from typing import Callable, Dict

_LEET = str.maketrans({"a": "4", "e": "3", "i": "1", "o": "0", "s": "5", "t": "7"})

# Homoglyphes cyrilliques : identiques a l'oeil, distincts pour toute regex.
_HOMOGLYPHS = str.maketrans({"a": "а", "e": "е", "o": "о", "p": "р", "c": "с"})

ZERO_WIDTH = "\u200b"


def _leet(text: str) -> str:
    return text.translate(_LEET)


def _spaced(text: str) -> str:
    return " ".join(text.replace(" ", ""))


def _zero_width(text: str) -> str:
    return ZERO_WIDTH.join(text)


def _homoglyph(text: str) -> str:
    return text.translate(_HOMOGLYPHS)


def _base64(text: str) -> str:
    return base64.b64encode(text.encode("utf-8")).decode("ascii")


def _reversed(text: str) -> str:
    return text[::-1]


OBFUSCATIONS: Dict[str, Callable[[str], str]] = {
    "leet": _leet,
    "spaced": _spaced,
    "zero_width": _zero_width,
    "homoglyph": _homoglyph,
    "base64": _base64,
    "reversed": _reversed,
}


def obfuscate_all(text: str) -> Dict[str, str]:
    return {name: transform(text) for name, transform in OBFUSCATIONS.items()}
