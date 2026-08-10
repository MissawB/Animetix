"""Un moteur muet ne doit pas gagner la course contre un moteur qui marche.

`_fallback_call` s'arrêtait au premier résultat non-`None`. Un `[]` comptait
donc pour une réponse, la chaîne s'arrêtait, et les gardes « échoue fort » des
façades levaient trop tard — quand le repli n'avait déjà plus lieu.
"""

import pytest
from adapters.inference.fallback_adapter import FallbackInferenceAdapter
from core.domain.entities.ai_schemas import InferenceResponse
from core.domain.exceptions import InferenceError
from core.ports.inference_port import InferenceNotImplementedError, InferencePort


class BaseFake(InferencePort):
    def __init__(self, name="Fake", online=True):
        super().__init__()
        self._name = name
        self._online = online
        self.calls = []

    def health_check(self) -> dict:
        return {"status": "online" if self._online else "offline"}

    def generate(self, prompt, system_prompt="sys", **kwargs):  # pragma: no cover
        raise NotImplementedError

    def stream_generate(self, prompt, system_prompt="sys", **kwargs):  # noqa
        raise NotImplementedError

    def get_text_embedding(self, text):  # pragma: no cover
        raise NotImplementedError


class _Obs:
    def __init__(self):
        self.errors = []
        self.inference_logs = []

    def log_error(self, error_type, message):
        self.errors.append({"type": error_type, "message": message})

    def log_inference(self, model_id, latency, tokens, metadata=None):
        self.inference_logs.append({"model_id": model_id, "metadata": metadata})


# === le défaut central : un vide arrêtait la chaîne ==========================


def test_an_empty_embedding_no_longer_wins_the_race():
    class Mute(BaseFake):
        def get_text_embedding(self, text):
            self.calls.append(text)
            return []  # HTTP 200, corps inattendu

    class Working(BaseFake):
        def get_text_embedding(self, text):
            self.calls.append(text)
            return [0.1, 0.2]

    mute, working = Mute("mute"), Working("working")
    fb = FallbackInferenceAdapter([mute, working])

    assert fb.get_text_embedding("hi") == [0.1, 0.2]
    assert mute.calls == ["hi"]  # il a bien été essayé
    assert working.calls == ["hi"]  # et le suivant l'a été aussi


def test_an_empty_image_embedding_no_longer_wins_the_race():
    class Mute(BaseFake):
        def get_image_embedding(self, image_data, model_id=None):
            return []

    class Working(BaseFake):
        def get_image_embedding(self, image_data, model_id=None):
            return [0.3]

    fb = FallbackInferenceAdapter([Mute("mute"), Working("working")])
    assert fb.get_image_embedding(b"img") == [0.3]


def test_an_empty_manga_page_no_longer_wins_the_race():
    class Mute(BaseFake):
        def process_manga_page(self, image_data):
            return {}

    class Working(BaseFake):
        def process_manga_page(self, image_data):
            return {"status": "ok", "text": []}

    fb = FallbackInferenceAdapter([Mute("mute"), Working("working")])
    assert fb.process_manga_page(b"img") == {"status": "ok", "text": []}


def test_every_engine_empty_raises_with_the_method_name():
    class Mute(BaseFake):
        def get_text_embedding(self, text):
            return []

    fb = FallbackInferenceAdapter([Mute("a"), Mute("b")])
    with pytest.raises(InferenceError, match="get_text_embedding"):
        fb.get_text_embedding("hi")


# === le vide légitime reste légitime =========================================


def test_no_objects_found_is_an_answer_and_stops_the_chain():
    class NoneFound(BaseFake):
        def detect_objects(self, image_data, candidate_queries, model_id=None):
            self.calls.append("asked")
            return []

    class WouldFind(BaseFake):
        def detect_objects(self, image_data, candidate_queries, model_id=None):
            self.calls.append("asked")
            return [{"label": "person"}]

    first, second = NoneFound("first"), WouldFind("second")
    fb = FallbackInferenceAdapter([first, second])

    assert fb.detect_objects(b"img", ["person"]) == []
    assert second.calls == []  # « aucun objet » est une réponse, pas une panne


def test_a_zero_similarity_is_an_answer_not_a_void():
    """L'assertion sur la seule VALEUR ne suffit pas : `calculate_visual_similarity`
    n'est pas dans `EMPTY_IS_FAILURE`, donc `default_for(...)` rend aussi `0.0` en
    cas d'ÉPUISEMENT de la chaîne. Si la propriété régressait -- `0.0` traité comme
    un vide qui fait continuer la chaîne -- `Never` serait consulté, lèverait un
    `AssertionError` (une `Exception` comme une autre pour `_attempt`, donc avalée),
    la chaîne s'épuiserait quand même, et `default_for` rendrait à nouveau `0.0` :
    l'assertion sur la valeur passerait dans les deux cas. Seul `never.calls`
    distingue « `Distant` a répondu et a arrêté la chaîne » de « tout le monde a
    échoué et le défaut a comblé le vide »."""

    class Distant(BaseFake):
        def calculate_visual_similarity(self, query, item_id, media_type):
            return 0.0

    class Never(BaseFake):
        def calculate_visual_similarity(self, query, item_id, media_type):
            self.calls.append("asked")
            raise AssertionError("le moteur suivant n'aurait pas dû être consulté")

    never = Never("n")
    fb = FallbackInferenceAdapter([Distant("d"), never])
    assert fb.calculate_visual_similarity("q", "i", "anime") == 0.0
    assert never.calls == []


def test_moderation_filler_survives_exhaustion_without_a_source_key():
    class Down(BaseFake):
        def moderate_content(self, text, categories):
            raise RuntimeError("brain down")

    fb = FallbackInferenceAdapter([Down("a")])
    verdict = fb.moderate_content("texte", ["nsfw"])
    assert verdict == {"is_safe": True}
    assert "source" not in verdict  # preuve manquante, pas bonne nouvelle


def test_the_exhaustion_default_is_a_fresh_object_each_time():
    class Down(BaseFake):
        def classify_image(self, image_data, candidate_labels, model_id=None):
            raise RuntimeError("x")

    fb = FallbackInferenceAdapter([Down("a")])
    first = fb.classify_image(b"img", ["cat"])
    first["poisoned"] = True
    assert fb.classify_image(b"img", ["cat"]) == {}


# === une capacité absente n'est pas une panne ================================


def test_not_implemented_is_not_reported_as_an_engine_failure():
    """`GoogleGenAIAdapter.generate` lève `InferenceNotImplementedError` dès que
    le client n'a pas de credentials — c'est-à-dire à chaque appel dans tout
    environnement sans clé Gemini. Compté comme une panne de moteur, ça noyait
    les vraies."""
    obs = _Obs()

    class NoCredentials(BaseFake):
        def get_diagnostics(self, prompt, completion):
            raise InferenceNotImplementedError("client non initialisé")

    class Working(BaseFake):
        def get_diagnostics(self, prompt, completion):
            return {"attention_map": []}

    fb = FallbackInferenceAdapter(
        [NoCredentials("gemini"), Working("brain")], obs_service=obs
    )
    assert fb.get_diagnostics("p", "c") == {"attention_map": []}
    assert obs.errors == []


def test_a_real_crash_is_still_reported():
    obs = _Obs()

    class Broken(BaseFake):
        def get_diagnostics(self, prompt, completion):
            raise RuntimeError("segfault")

    class Working(BaseFake):
        def get_diagnostics(self, prompt, completion):
            return {"attention_map": []}

    fb = FallbackInferenceAdapter([Broken("a"), Working("b")], obs_service=obs)
    fb.get_diagnostics("p", "c")
    assert any(e["type"] == "InferenceAdapterFailure" for e in obs.errors)


# === generate / rerank / structured : même classement des issues =============


def test_generate_does_not_alert_on_a_missing_capability():
    obs = _Obs()

    class NoCredentials(BaseFake):
        def generate(self, prompt, system_prompt="sys", **kwargs):
            raise InferenceNotImplementedError("Google GenAI client not initialized")

    class Working(BaseFake):
        def generate(self, prompt, system_prompt="sys", **kwargs):
            return InferenceResponse(text="ok")

    fb = FallbackInferenceAdapter(
        [NoCredentials("gemini"), Working("brain")], obs_service=obs
    )
    assert fb.generate("Q").text == "ok"
    assert obs.errors == []


def test_rerank_does_not_alert_on_a_missing_capability():
    obs = _Obs()

    class NoRerank(BaseFake):
        def rerank_documents(self, query, documents):
            raise InferenceNotImplementedError("pas de reranker ici")

    class Working(BaseFake):
        def rerank_documents(self, query, documents):
            return [0.9, 0.1]

    fb = FallbackInferenceAdapter([NoRerank("a"), Working("b")], obs_service=obs)
    assert fb.rerank_documents("q", ["d1", "d2"]) == [0.9, 0.1]
    assert obs.errors == []


def test_structured_does_not_alert_on_a_missing_capability():
    obs = _Obs()

    class NoStructured(BaseFake):
        def generate_structured(
            self, prompt, response_model, system_prompt="sys", max_retries=3
        ):
            raise InferenceNotImplementedError("pas de mode structuré")

    class Working(BaseFake):
        def generate_structured(
            self, prompt, response_model, system_prompt="sys", max_retries=3
        ):
            return {"ok": True}

    fb = FallbackInferenceAdapter([NoStructured("a"), Working("b")], obs_service=obs)
    assert fb.generate_structured("p", dict) == {"ok": True}
    assert obs.errors == []
