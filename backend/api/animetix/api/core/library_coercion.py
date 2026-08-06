"""Coercions défensives sur les valeurs d'un fichier de bibliothèque importé.

Module feuille, sans dépendance Django : partagé par l'import de
bibliothèque, la migration entre sources, et tout futur code qui reçoit des
valeurs de progression/position depuis une entrée utilisateur non fiable.
"""

import math

# Borne d'un IntegerField sur Postgres (32 bits signé). sqlite, utilisé en
# test, n'a pas cette contrainte et ne verrait jamais le dépassement.
_MAX_INT32 = 2_147_483_647

# Borne de bon sens sur un numéro de chapitre : très largement au-delà de
# n'importe quelle œuvre réelle (les séries les plus longues plafonnent à
# quelques milliers), pour laisser toute marge légitime tout en excluant un
# `1e300` qui, une fois écrit via `max()`, y resterait pour toujours.
_MAX_CHAPTER_NUMBER = 100_000.0


def _as_bool(value):
    """Rend `True` UNIQUEMENT si `value` est littéralement le booléen `True` ;
    tout le reste (`"false"`, `"no"`, `"0"`, `1`, `None`...) est traité comme
    `False` plutôt que comme un signal ambigu. `bool("false")` vaut `True` en
    Python — sans ce garde, un fichier bricolé à la main marquerait un
    chapitre lu, et le `or` de « ne recule jamais » rendrait ce mensonge
    définitif. Même famille que le hors-bornes de `_to_int` (P1) : une valeur
    douteuse est absente, jamais fabriquée."""
    return value is True


def _to_float(value):
    """Convertit vers un float FINI, ou `None` si impossible — jamais
    d'exception. Une valeur numérique illisible dans un fichier importé est
    traitée comme absente, pas comme une erreur fatale : c'est ce qui évite
    qu'un `"number": "abc"` ou un `"last_page_read": {}"` fasse planter la vue.

    JSON n'a pas de borne d'entier : `float(10**400)` lève `OverflowError`, et
    `float("1e400")` rend `inf` SANS lever (c'est `int(inf)` en aval qui
    planterait) — les deux sont couverts ici, pas seulement le cas `ValueError`
    d'une chaîne non numérique.
    """
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        try:
            result = float(value)
        except OverflowError:
            return None
        return result if math.isfinite(result) else None
    if isinstance(value, str):
        try:
            result = float(value)
        except ValueError:
            return None
        return result if math.isfinite(result) else None
    return None


def _to_int(value):
    """Comme `_to_float`, pour les compteurs entiers (pages lues, position).

    Hors de l'intervalle d'un `IntegerField` Postgres, la valeur est rendue
    ABSENTE (`None`), jamais fabriquée par troncature : la règle centrale de
    l'import est que rien ne recule (`max()` sur `last_page_read`), donc une
    valeur bidon tronquée à la borne (un octet corrompu qui donne
    `3_000_000_000`) s'y écrirait une bonne fois pour toutes — réimporter
    ensuite un fichier correct ne pourrait plus jamais corriger la valeur
    inventée. Illisible et hors bornes sont donc traités pareil : une
    progression absente, pas une progression fausse.

    Le plancher à 0 sert aussi `MangaCategory.position`, qui est un
    `IntegerField` et non un `PositiveIntegerField` : l'app n'écrit
    aujourd'hui aucune position négative (`enumerate`, `max_position + 1`),
    donc ce n'est pas un bug actuel — mais si l'ordonnancement adopte un jour
    des positions négatives (« épingler en tête »), l'import les ignorerait
    silencieusement plutôt que de les recaler à 0.
    """
    as_float = _to_float(value)
    if as_float is None:
        return None
    as_int = int(as_float)
    return as_int if 0 <= as_int <= _MAX_INT32 else None


def _split_external_id(external_id):
    """`suwayomi:<sourceId>:<mangaId>` -> `(sourceId, mangaId)`, sinon
    `(None, None)`. Une œuvre venue d'ailleurs n'a pas d'identité portable ;
    elle reste exportable, mais ne se restaurera que sur cette instance.

    Contrat STRICT et partagé (export/import, détection d'orphelines, sonde
    de source, migration) : exactement 3 segments, `mangaId` numérique rendu
    en `int`. C'est ce qui ferme la porte à un id malformé (`suwayomi:1:abc`)
    qui, sans ce garde, remonterait un `ValueError` brut jusqu'à l'appelant —
    la sonde de source fait `int(suwayomi_manga_id)` sans le protéger
    elle-même.

    `isinstance(external_id, str)` AVANT tout : partout ailleurs, cette
    fonction ne reçoit que des query params (toujours des chaînes). La
    migration (Task 4) est la première route à la nourrir directement avec
    un corps JSON désérialisé — un entier, un flottant, un booléen ou un
    objet y sont des valeurs TRUTHY mais n'ont pas de `.split()`. Sans ce
    garde, `(external_id or "").split(":")` laisse passer ces valeurs et
    lève `AttributeError` (500) au lieu de rendre `(None, None)` (400) ;
    seules les valeurs FALSY (`None`, `""`, `0`...) tombaient proprement.
    """
    if not isinstance(external_id, str):
        return None, None
    parts = external_id.split(":")
    if len(parts) != 3 or parts[0] != "suwayomi":
        return None, None
    try:
        return parts[1], int(parts[2])
    except (TypeError, ValueError):
        return None, None


def _to_chapter_number(value):
    """Comme `_to_int`, mais pour `last_read_chapter` : hors bornes = absent,
    jamais fabriqué. `_to_float` seule n'exclut que le non-fini — un
    `"last_read_chapter": 1e300` la traverserait, s'écrirait via `max()` (qui
    ne recule jamais), et resterait planté là pour toujours. Même
    raisonnement que `_to_int` (P1), qui s'applique mot pour mot ici : un
    `FloatField` n'est pas borné par Postgres comme un `IntegerField`, mais
    « ne recule jamais » rend la fabrication tout aussi irréversible."""
    as_float = _to_float(value)
    if as_float is None:
        return None
    return as_float if 0 <= as_float <= _MAX_CHAPTER_NUMBER else None
