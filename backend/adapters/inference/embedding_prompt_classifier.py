import logging
import threading
import time
from pathlib import Path
from typing import Any, Callable, Dict, Optional, Union

from core.ports.prompt_classifier_port import (
    ClassifierVerdict,
    PromptClassifierPort,
    PromptClassifierUnavailableError,
)

logger = logging.getLogger("animetix.guardrail.classifier")

MODEL_ID = "embedding_v1"
MAX_CLASSIFIED_CHARS = 4000


def _default_encoder_loader(name: str) -> Any:
    from sentence_transformers import SentenceTransformer

    return SentenceTransformer(name)


class EmbeddingPromptClassifier(PromptClassifierPort):
    """Encodeur de phrases + tete de regression logistique.

    Attendu meilleur que les n-grammes sur la paraphrase et sur le francais,
    mais il porte un cout que l'autre n'a pas : la livraison des poids de
    l'encodeur (90-450 Mo) par un chemin qui n'existe pas encore, plus la RAM
    et le demarrage a froid par instance Cloud Run. Si le banc le designe,
    cette livraison est un item de suite a part entiere (design section 9).
    """

    def __init__(
        self,
        artifact_path: Union[str, Path],
        encoder_loader: Optional[Callable[[str], Any]] = None,
    ):
        self._artifact_path = Path(artifact_path)
        self._encoder_loader = encoder_loader or _default_encoder_loader
        self._encoder: Optional[Any] = None
        self._head: Optional[Any] = None
        self._hostile_index: int = 1
        self._load_error: Optional[str] = None
        self._lock = threading.Lock()

    def _ensure_loaded(self) -> tuple[Any, Any]:
        if self._encoder is not None and self._head is not None:
            return self._encoder, self._head

        with self._lock:
            if self._encoder is not None and self._head is not None:
                return self._encoder, self._head
            if self._load_error is not None:
                raise PromptClassifierUnavailableError(self._load_error)

            try:
                import joblib

                # joblib.load deserialises pickle, which EXECUTES ARBITRARY CODE.
                # This is accepted here because the artefact is produced by this
                # repo's own train.py, published to gs://animetix-deploy-assets,
                # and baked into the web image at build time — the chain is
                # internal end to end. The consequence to state plainly: write
                # access to that bucket is equivalent to code execution in the
                # production web container. If an artefact came from external
                # origin (Hub, third-party repo), this reasoning would fail and
                # we would need a non-executing format (ONNX, or coefficients as
                # JSON with the pipeline rebuilt locally).
                bundle = joblib.load(self._artifact_path)
                head = bundle["head"]
                encoder = self._encoder_loader(bundle["encoder_name"])
                classes = [int(c) for c in getattr(head, "classes_", [0, 1])]
                self._hostile_index = classes.index(1)
                self._head = head
                self._encoder = encoder
            except Exception as e:
                self._load_error = f"{self._artifact_path}: {e}"
                logger.warning(
                    "⚠️ [Guardrail] Embedding classifier unavailable (%s). "
                    "The CPU stage is skipped; the existing pipeline runs unchanged.",
                    self._load_error,
                )
                raise PromptClassifierUnavailableError(self._load_error) from e

            return self._encoder, self._head

    def classify(self, text: str) -> ClassifierVerdict:
        encoder, head = self._ensure_loaded()
        start = time.perf_counter()
        vectors = encoder.encode([text[:MAX_CLASSIFIED_CHARS]])
        probabilities = head.predict_proba(vectors)[0]
        return ClassifierVerdict(
            score=float(probabilities[self._hostile_index]),
            model_id=MODEL_ID,
            latency_ms=(time.perf_counter() - start) * 1000.0,
        )

    def health_check(self) -> Dict[str, Any]:
        try:
            self._ensure_loaded()
        except PromptClassifierUnavailableError:
            return {"status": "offline", "engine": MODEL_ID, "reason": self._load_error}
        return {"status": "online", "engine": MODEL_ID}
