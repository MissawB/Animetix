"""Le routage : un seul chemin, et le dégradé hors rotation.

`_get_ordered_adapters` faisait `online + offline` — il réordonnait sans
jamais exclure, contre ce qu'affirmait le docstring de
`UnifiedInferenceAdapter._downgrade_if_model_unserved`.
"""

from adapters.inference.fallback_adapter import FallbackInferenceAdapter
from core.domain.entities.ai_schemas import InferenceResponse
from core.ports.inference_port import InferencePort


class BaseFake(InferencePort):
    def __init__(self, name="Fake", online=True):
        super().__init__()
        self._name = name
        self._online = online
        self.calls = []

    def health_check(self) -> dict:
        return {"status": "online" if self._online else "offline"}

    def generate(self, prompt, system_prompt="sys", **kwargs):
        self.calls.append(prompt)
        return InferenceResponse(text=f"from {self._name}")

    def stream_generate(self, prompt, system_prompt="sys", **kwargs):  # noqa
        raise NotImplementedError

    def get_text_embedding(self, text):
        self.calls.append(text)
        return [1.0]


def test_degraded_engine_gets_no_traffic_while_a_healthy_one_serves():
    healthy = BaseFake("healthy", online=True)
    degraded = BaseFake("degraded", online=False)
    fb = FallbackInferenceAdapter([healthy, degraded])

    adapters, is_degraded = fb._route("generate")

    assert adapters == [healthy]
    assert is_degraded is False


def test_degraded_engine_still_serves_a_capability_no_healthy_engine_has():
    """Le filtrage est PAR APPEL. Un moteur sain qui n'implémente pas la
    méthode demandée ne doit pas faire disparaître le seul qui l'implémente."""

    class NoEmbeddings(BaseFake):
        pass

    class WithClip(BaseFake):
        def get_text_embedding_clip(self, text, model_id):
            return [0.5]

    healthy = NoEmbeddings("healthy", online=True)
    degraded = WithClip("degraded", online=False)
    fb = FallbackInferenceAdapter([healthy, degraded])

    adapters, is_degraded = fb._route("get_text_embedding_clip")

    assert adapters == [degraded]
    assert is_degraded is True


def test_all_degraded_still_serves_but_says_so():
    a = BaseFake("A", online=False)
    b = BaseFake("B", online=False)
    fb = FallbackInferenceAdapter([a, b])

    adapters, is_degraded = fb._route("generate")

    assert adapters == [a, b]
    assert is_degraded is True


def test_generate_marks_the_response_when_served_by_a_degraded_engine():
    fb = FallbackInferenceAdapter([BaseFake("only", online=False)])
    assert fb.generate("Q").metadata.degraded is True


def test_generate_does_not_mark_a_healthy_response():
    fb = FallbackInferenceAdapter([BaseFake("only", online=True)])
    assert fb.generate("Q").metadata.degraded is False


def test_degraded_routing_is_reported_to_observability():
    class _Obs:
        def __init__(self):
            self.errors = []
            self.inference_logs = []

        def log_error(self, error_type, message):
            self.errors.append({"type": error_type, "message": message})

        def log_inference(self, model_id, latency, tokens, metadata=None):
            self.inference_logs.append({"model_id": model_id})

    obs = _Obs()
    fb = FallbackInferenceAdapter([BaseFake("only", online=False)], obs_service=obs)
    fb.get_text_embedding("hi")
    assert any(e["type"] == "DegradedRouting" for e in obs.errors)


class _ObsCompteur:
    def __init__(self):
        self.errors = []

    def log_error(self, error_type, message):
        self.errors.append({"type": error_type, "message": message})

    def log_inference(self, model_id, latency, tokens, metadata=None):
        pass


def _degradations(obs):
    return [e for e in obs.errors if e["type"] == "DegradedRouting"]


def test_le_degrade_est_signale_a_la_transition_pas_a_chaque_appel():
    """Sinon c'est une ligne d'erreur par appel d'inference.

    Dans tout environnement ou aucun moteur ne se declare sain — dev local, CI,
    credentials absents — l'etat degrade est PERMANENT. Journaliser a chaque
    appel produit exactement le bruit que ce cycle existait pour retirer, et
    noie la transition, qui est le seul evenement interessant.
    """
    obs = _ObsCompteur()
    fb = FallbackInferenceAdapter([BaseFake("seul", online=False)], obs_service=obs)

    for _ in range(5):
        fb.get_text_embedding("hi")

    assert len(_degradations(obs)) == 1


def test_une_nouvelle_degradation_est_signalee_apres_un_retablissement():
    """La transition doit rester detectable : signaler une fois, pas une seule fois."""
    moteur = BaseFake("seul", online=False)
    obs = _ObsCompteur()
    fb = FallbackInferenceAdapter([moteur], obs_service=obs)

    fb.get_text_embedding("hi")
    assert len(_degradations(obs)) == 1

    moteur._online = True
    fb._last_health_ts = None  # force une nouvelle sonde
    fb.get_text_embedding("hi")
    assert len(_degradations(obs)) == 1  # sain : rien de neuf a dire

    moteur._online = False
    fb._last_health_ts = None
    fb.get_text_embedding("hi")
    assert len(_degradations(obs)) == 2


def test_rerank_documents_goes_through_the_capability_registry():
    """`rerank_documents` itérait `self.adapters` brut, sans passer par
    `_capabilities.for_method` — deux politiques de routage dans la même
    classe."""

    class NoRerank(BaseFake):
        pass

    class WithRerank(BaseFake):
        def rerank_documents(self, query, documents):
            self.calls.append(query)
            return [0.9, 0.1]

    silent = NoRerank("silent", online=True)
    ranker = WithRerank("ranker", online=True)
    fb = FallbackInferenceAdapter([silent, ranker])

    assert fb.rerank_documents("q", ["d1", "d2"]) == [0.9, 0.1]
    # Le moteur qui n'implémente pas la méthode n'a jamais été appelé.
    assert silent.calls == []


def test_call_failure_invalidates_the_health_cache():
    """L'exclusion est stricte : un moteur `degraded` ne reprend pas de
    trafic tant qu'un autre se déclare sain, même si ce sain vient
    d'échouer À CET APPEL. `_report_failure` rembourse cette fenêtre
    d'aveuglement en invalidant le cache de santé, pour que `_route` ne
    continue pas d'exclure le moteur dégradé jusqu'à la fin du TTL."""

    class FlakyGenerate(BaseFake):
        def generate(self, prompt, system_prompt="sys", **kwargs):
            self.calls.append(prompt)
            raise RuntimeError("le moteur ment sur sa propre sonde")

    flaky = FlakyGenerate("flaky", online=True)
    # TTL volontairement très long : sans l'invalidation de _report_failure,
    # la sonde suivante ne se produirait jamais dans ce test.
    fb = FallbackInferenceAdapter([flaky], health_ttl=999.0)

    adapters, degraded = fb._route("generate")
    assert adapters == [flaky]
    assert degraded is False

    result = fb.generate("Q")  # échoue à l'appel -> invalide le cache
    assert result.is_error

    flaky._online = False  # le moteur admet enfin ce que l'appel a prouvé
    adapters, degraded = fb._route("generate")
    assert degraded is True  # la resonde a eu lieu malgré le TTL de 999s
    assert adapters == [flaky]


def test_soft_failure_also_invalidates_the_health_cache():
    """`_report_failure` est l'entonnoir des échecs À L'APPEL, exception OU
    résultat vide/`is_error` : l'invalidation ne doit pas se limiter au
    chemin `except`."""

    class SoftFailGenerate(BaseFake):
        def generate(self, prompt, system_prompt="sys", **kwargs):
            self.calls.append(prompt)
            return InferenceResponse.failure("panne douce, pas d'exception")

    soft = SoftFailGenerate("soft", online=True)
    fb = FallbackInferenceAdapter([soft], health_ttl=999.0)

    fb.generate("Q")  # échec doux, aucune exception levée

    soft._online = False
    adapters, degraded = fb._route("generate")
    assert degraded is True
    assert adapters == [soft]


def test_health_ttl_default_is_10s_and_env_still_wins(monkeypatch):
    monkeypatch.delenv("FALLBACK_HEALTH_TTL_SECONDS", raising=False)
    fb = FallbackInferenceAdapter([BaseFake("only")])
    assert fb._health_ttl == 10.0

    monkeypatch.setenv("FALLBACK_HEALTH_TTL_SECONDS", "42")
    fb2 = FallbackInferenceAdapter([BaseFake("only")])
    assert fb2._health_ttl == 42.0
