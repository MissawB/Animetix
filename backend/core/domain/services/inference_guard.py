"""Une réponse du moteur marquée en échec n'est pas une réponse.

`FallbackInferenceAdapter.generate` rend `InferenceResponse.failure(...)`
(`is_error=True`, le texte est le message d'échec) quand tous les moteurs ont
échoué. Les services qui appellent `inference_engine.generate` en direct et
lisent `.text` prenaient ce message pour la réponse : le contrefactuel a rendu
« Échec critique : tous les moteurs LLM ont échoué » comme trajectoire
alternative, avec un regret calculé dessus, et a facturé 10 Bx (prod,
2026-09-19, deux appels au 27B expirés à 180 s). `LLMService.generate` fait
déjà ce contrôle ; ceci est le même pour les appels directs.
"""

from __future__ import annotations

from typing import Any

from core.domain.entities.exceptions import InferenceError


def answer_or_raise(response: Any) -> Any:
    """Rend la réponse telle quelle si le moteur a répondu, lève sinon."""
    if response is None:
        raise InferenceError("Le moteur n'a rien rendu")
    if getattr(response, "is_error", False):
        raise InferenceError(
            getattr(response, "text", "") or "Engine reported a failure"
        )
    return response
