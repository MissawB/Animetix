"""Validation d'une sélection de filtres de source Suwayomi.

Le format est celui de `FilterChangeInput` (GraphQL Suwayomi), mais il vient du
client : il est validé, jamais transmis tel quel.
"""

import hashlib
import json
from typing import Any, Dict, List, Optional

TRI_STATES = frozenset({"IGNORE", "INCLUDE", "EXCLUDE"})
STATE_KEYS = (
    "checkBoxState",
    "triState",
    "selectState",
    "textState",
    "sortState",
    "groupChange",
)
# Aucune source connue n'imbrique des groupes ; la borne existe pour qu'un
# `groupChange` récursif malveillant ne fasse pas exploser la pile.
MAX_DEPTH = 3


class FilterFormatError(ValueError):
    """Sélection mal formée. Le message est destiné à l'appelant HTTP."""


def _is_index(value: Any) -> bool:
    # `bool` hérite de `int` : sans ce garde, `{"position": true}` désignerait
    # la position 1 et filtrerait sur un nœud que personne n'a choisi.
    return isinstance(value, int) and not isinstance(value, bool) and value >= 0


def _clean_change(raw: Any, depth: int = 0) -> Dict[str, Any]:
    if depth > MAX_DEPTH:
        raise FilterFormatError("filter changes are nested too deeply")
    if not isinstance(raw, dict):
        raise FilterFormatError("each filter change must be an object")
    if not _is_index(raw.get("position")):
        raise FilterFormatError("position must be a non-negative integer")

    present = [key for key in STATE_KEYS if key in raw]
    if len(present) != 1:
        raise FilterFormatError("each filter change needs exactly one state key")
    unknown = set(raw) - {"position"} - set(STATE_KEYS)
    if unknown:
        raise FilterFormatError(f"unknown key in filter change: {sorted(unknown)[0]}")

    key = present[0]
    value = raw[key]
    cleaned: Dict[str, Any] = {"position": raw["position"]}

    if key == "checkBoxState":
        if not isinstance(value, bool):
            raise FilterFormatError("checkBoxState must be a boolean")
        cleaned[key] = value
    elif key == "triState":
        if value not in TRI_STATES:
            raise FilterFormatError("triState must be IGNORE, INCLUDE or EXCLUDE")
        cleaned[key] = value
    elif key == "selectState":
        if not _is_index(value):
            raise FilterFormatError("selectState must be a non-negative integer")
        cleaned[key] = value
    elif key == "textState":
        if not isinstance(value, str):
            raise FilterFormatError("textState must be a string")
        cleaned[key] = value
    elif key == "sortState":
        if not isinstance(value, dict) or set(value) != {"index", "ascending"}:
            raise FilterFormatError("sortState must be {index, ascending}")
        if not _is_index(value["index"]) or not isinstance(value["ascending"], bool):
            raise FilterFormatError("sortState must be {index: int, ascending: bool}")
        cleaned[key] = {"index": value["index"], "ascending": value["ascending"]}
    else:  # groupChange
        cleaned[key] = _clean_change(value, depth + 1)

    return cleaned


def parse_filter_changes(raw_param: Optional[str]) -> List[Dict[str, Any]]:
    """Décode le paramètre `filters` (JSON) et le valide. `[]` si absent."""
    if not raw_param:
        return []
    try:
        parsed = json.loads(raw_param)
    except (TypeError, ValueError) as exc:
        raise FilterFormatError("filters must be valid JSON") from exc
    if not isinstance(parsed, list):
        raise FilterFormatError("filters must be a list")
    # Les doublons de `position` sont LÉGITIMES (un par enfant de groupe
    # modifié) : on ne déduplique pas.
    return [_clean_change(item) for item in parsed]


def filters_fingerprint(changes: List[Dict[str, Any]]) -> str:
    """Empreinte stable d'une sélection, pour la clé de cache.

    Une sélection vide rend la chaîne vide, si bien que la clé retombe
    exactement sur celle d'avant les filtres : les entrées déjà en cache
    restent valides.
    """
    if not changes:
        return ""
    canonical = json.dumps(changes, sort_keys=True, separators=(",", ":"))
    return hashlib.sha1(canonical.encode("utf-8"), usedforsecurity=False).hexdigest()[
        :16
    ]
