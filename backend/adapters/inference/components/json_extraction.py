"""Extraire le JSON d'une sortie de modèle, en un seul endroit.

Deux implémentations coexistaient. `UnifiedInferenceAdapter` avait
`_extract_json_object`, qui sait retirer une clôture ``` et le préfixe `json`.
`google_genai_adapter` faisait la même chose **six fois** par expression
régulière (`re.search(r"\\{.*\\}", ...)` et sa variante `[...]`), sans gérer les
clôtures — alors que Gemini encadre volontiers ses réponses.

**Deux fonctions, parce que les appelants n'ont pas le même contrat :**

- `extract_json_object` **lève** `InferenceError` : c'est ce dont
  `generate_structured` a besoin, où l'absence de JSON est une panne.
- `find_json` **ne lève jamais** et rend `None` : c'est ce dont les six sites
  Gemini ont besoin, qui font tous `if match:` puis retombent sur un défaut qui
  leur est propre (une liste vide, un dictionnaire de scores à zéro…).

Utiliser la variante levante partout aurait converti ces replis en exceptions —
et à l'un des sites, en `InferenceError`, via le `except` qui l'entoure. La
distinction n'est donc pas cosmétique : c'est elle qui rend le partage possible
à comportement constant.
"""

from __future__ import annotations

import json
from typing import Any, Dict, Optional

from core.domain.exceptions import InferenceError


def strip_code_fence(text: str) -> str:
    """Retire une clôture Markdown et le mot-clé `json` qui la suit parfois.

    Ce n'est pas de la coquetterie : sans cette étape, un texte de la forme
    ```` ```json {"a": 1} ``` et aussi {"b": 2} ```` fait porter la recherche
    jusqu'à la dernière accolade du second objet, et le tout n'est pas du JSON.
    """
    cleaned = text.strip()
    if not cleaned.startswith("```"):
        return cleaned
    fence = cleaned.split("```")
    if len(fence) >= 2:
        cleaned = fence[1]
    if cleaned.lstrip().lower().startswith("json"):
        cleaned = cleaned.lstrip()[4:]
    return cleaned


def _span(text: str, ouvrant: str, fermant: str) -> Optional[str]:
    """La plage la plus large entre le premier `ouvrant` et le dernier `fermant`."""
    debut = text.find(ouvrant)
    fin = text.rfind(fermant)
    if debut == -1 or fin == -1 or fin < debut:
        return None
    return text[debut : fin + 1]


def find_json(text: str, *, array: bool = False) -> Any:
    """Rend l'objet (ou le tableau si `array`) trouvé, ou `None`.

    **Ne lève jamais**, y compris sur du JSON malformé : les appelants qui
    utilisent cette variante ont tous un repli propre, et une exception les
    priverait de ce repli.
    """
    ouvrant, fermant = ("[", "]") if array else ("{", "}")
    brut = _span(strip_code_fence(text), ouvrant, fermant)
    if brut is None:
        return None
    try:
        return json.loads(brut)
    except (ValueError, TypeError):
        return None


def extract_json_object(text: str) -> Dict[str, Any]:
    """Rend l'objet JSON, ou lève `InferenceError`.

    Pour les appelants dont l'absence de JSON est une panne — la génération
    structurée, où rendre un vide déguiserait un échec en réponse.
    """
    brut = _span(strip_code_fence(text), "{", "}")
    if brut is None:
        raise InferenceError("Réponse LLM non-JSON")
    return json.loads(brut)
