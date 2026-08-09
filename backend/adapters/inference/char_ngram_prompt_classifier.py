import logging
import threading
import time
from pathlib import Path
from typing import Any, Dict, Optional, Union

from core.ports.prompt_classifier_port import (
    ClassifierVerdict,
    PromptClassifierPort,
    PromptClassifierUnavailableError,
)

logger = logging.getLogger("animetix.guardrail.classifier")

MODEL_ID = "char_ngram_v1"

# Borne d'entree. La classification ne voit que ce prefixe ; la regex etage 0,
# elle, continue de voir le texte entier. Un collage de 200 Ko ne doit pas
# transformer un etage « CPU rapide » en la lenteur qu'il est cense eviter.
MAX_CLASSIFIED_CHARS = 4000


class CharNgramPromptClassifier(PromptClassifierPort):
    """TF-IDF sur n-grammes de caracteres + regression logistique.

    Quelques Mo, sous la milliseconde, aucun telechargement : l'artefact prend
    le canal ``data/artifacts`` deja hydrate dans l'image web depuis GCS.
    """

    def __init__(self, artifact_path: Union[str, Path]):
        self._artifact_path = Path(artifact_path)
        self._pipeline: Optional[Any] = None
        self._hostile_index: int = 1
        self._load_error: Optional[str] = None
        self._lock = threading.Lock()

    def _ensure_loaded(self) -> Any:
        """Chargement paresseux, une seule fois, sous verrou.

        Pas au demarrage : un artefact manquant ne doit pas empecher le
        conteneur de booter. L'echec est memorise pour ne pas retenter — ni
        re-logger — a chaque requete.

        Les DEUX court-circuits sont hors du verrou, succes comme echec. Ne
        sortir que celui du succes laissait le chemin « artefact absent » —
        c'est-a-dire le chemin NORMAL tant que l'artefact n'est pas publie —
        serialiser toutes les requetes du process sur un `threading.Lock` pour
        n'y faire que relire un attribut et lever. Verrouillage a double
        controle classique : les deux attributs ne sont ecrits qu'une fois, sous
        le verrou, et une lecture d'attribut est atomique ; les relire a
        l'interieur reste necessaire pour le cas ou deux threads arrivent
        ensemble.
        """
        if self._pipeline is not None:
            return self._pipeline
        if self._load_error is not None:
            raise PromptClassifierUnavailableError(self._load_error)

        with self._lock:
            if self._pipeline is not None:
                return self._pipeline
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
                pipeline = joblib.load(self._artifact_path)
                # L'ordre des classes vient du fit, pas d'une convention : le
                # lire evite un adaptateur qui rendrait P(benin) en croyant
                # rendre P(hostile) — une inversion totale et silencieuse.
                classes = [int(c) for c in getattr(pipeline, "classes_", [0, 1])]
                self._hostile_index = classes.index(1)
                self._pipeline = pipeline
            except Exception as e:
                self._load_error = f"{self._artifact_path}: {e}"
                logger.warning(
                    "⚠️ [Guardrail] CPU classifier artifact unavailable (%s). "
                    "The CPU stage is skipped; the existing pipeline runs unchanged.",
                    self._load_error,
                )
                raise PromptClassifierUnavailableError(self._load_error) from e

            return self._pipeline

    def classify(self, text: str) -> ClassifierVerdict:
        pipeline = self._ensure_loaded()
        start = time.perf_counter()
        probabilities = pipeline.predict_proba([text[:MAX_CLASSIFIED_CHARS]])[0]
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
