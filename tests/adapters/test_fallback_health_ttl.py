"""TTL cache for FallbackInferenceAdapter health checks.

Health is re-probed at most once per TTL window. Routing (`_route`)
and the public `health_check()` both read the cached state. Uses real
InferencePort subclasses (not mocks) and an injectable monotonic clock.
"""

from adapters.inference.fallback_adapter import FallbackInferenceAdapter
from core.domain.entities.ai_schemas import InferenceResponse
from core.ports.inference_port import InferencePort


class FakeClock:
    def __init__(self, t=0.0):
        self.t = t

    def __call__(self):
        return self.t

    def advance(self, dt):
        self.t += dt


class SpyAdapter(InferencePort):
    """Real InferencePort subclass that counts health probes and can flip
    online/offline between probes."""

    def __init__(self, name="Spy", online=True):
        super().__init__()
        self._name = name
        self._online = online
        self.health_calls = 0

    def health_check(self) -> dict:
        self.health_calls += 1
        return {"status": "online" if self._online else "offline"}

    def generate(self, prompt, system_prompt="sys", **kwargs):  # pragma: no cover
        return InferenceResponse(text="ok")

    def stream_generate(
        self, prompt, system_prompt="sys", **kwargs
    ):  # pragma: no cover
        raise NotImplementedError

    def get_text_embedding(self, text):  # pragma: no cover
        raise NotImplementedError


def test_construction_probes_nothing():
    """Construire l'orchestrateur ne doit sonder AUCUN moteur.

    Mesuré en prod le 2026-08-11 : le sondage au constructeur réveillait le
    service GPU `animetix-brain` ~35 fois par jour, chaque réveil chargeant
    deux modèles sur un L4 pour ~5 min 30 s facturées — y compris depuis des
    jobs planifiés qui ne faisaient ensuite aucune inférence. La santé se
    sonde au premier usage réel, pas à la construction.
    """
    a = SpyAdapter("A", online=True)
    b = SpyAdapter("B", online=True)

    FallbackInferenceAdapter([a, b], health_ttl=30.0, clock=FakeClock())

    assert a.health_calls == 0
    assert b.health_calls == 0


def test_first_routing_probes_lazily():
    """Le premier appel qui a besoin de la santé la sonde, une seule fois."""
    clock = FakeClock()
    a = SpyAdapter("A", online=True)
    fb = FallbackInferenceAdapter([a], health_ttl=30.0, clock=clock)
    assert a.health_calls == 0

    assert fb._route("generate") == ([a], False)
    assert a.health_calls == 1

    # Toujours dans la fenêtre TTL : pas de nouvelle sonde.
    fb._route("generate")
    assert a.health_calls == 1


def test_first_public_health_check_probes_lazily():
    """`health_check()` public sonde aussi au premier appel, pas avant."""
    a = SpyAdapter("A", online=True)
    fb = FallbackInferenceAdapter([a], health_ttl=30.0, clock=FakeClock())
    assert a.health_calls == 0

    assert fb.health_check()["status"] == "online"
    assert a.health_calls == 1


def test_refresh_is_cached_within_ttl():
    clock = FakeClock()
    a = SpyAdapter("A", online=True)
    fb = FallbackInferenceAdapter([a], health_ttl=30.0, clock=clock)
    # Première sonde : c'est elle qui ouvre la fenêtre TTL.
    fb._refresh_health_if_stale()
    assert a.health_calls == 1
    # Within TTL: no re-probe.
    fb._refresh_health_if_stale()
    assert a.health_calls == 1


def test_refresh_reprobes_after_ttl():
    clock = FakeClock()
    a = SpyAdapter("A", online=True)
    fb = FallbackInferenceAdapter([a], health_ttl=30.0, clock=clock)
    fb._refresh_health_if_stale()  # amorce
    clock.advance(31.0)
    fb._refresh_health_if_stale()
    assert a.health_calls == 2


def test_health_ttl_defaults_to_10_without_env(monkeypatch):
    monkeypatch.delenv("FALLBACK_HEALTH_TTL_SECONDS", raising=False)
    fb = FallbackInferenceAdapter([SpyAdapter("A")])
    assert fb._health_ttl == 10.0


def test_health_ttl_reads_env(monkeypatch):
    monkeypatch.setenv("FALLBACK_HEALTH_TTL_SECONDS", "5")
    fb = FallbackInferenceAdapter([SpyAdapter("A")])
    assert fb._health_ttl == 5.0


def test_all_offline_allows_all_adapters():
    clock = FakeClock()
    a = SpyAdapter("A", online=False)
    b = SpyAdapter("B", online=False)
    fb = FallbackInferenceAdapter([a, b], health_ttl=30.0, clock=clock)
    fb._refresh_health_if_stale()
    # Safety net: every adapter offline -> all kept online for routing.
    assert fb._online_adapters == {a, b}


def test_recovered_adapter_rejoins_online_segment_after_ttl():
    clock = FakeClock()
    a = SpyAdapter("A", online=True)
    b = SpyAdapter("B", online=False)  # offline at init
    fb = FallbackInferenceAdapter([a, b], health_ttl=30.0, clock=clock)
    # At init, only A is healthy -> B is out of rotation entirely.
    assert fb._route("generate") == ([a], False)
    assert b not in fb._online_adapters

    b._online = True  # B recovers
    clock.advance(31.0)  # cross the TTL boundary
    adapters, degraded = fb._route("generate")
    assert set(adapters) == {a, b}  # both online now
    assert degraded is False
    assert b in fb._online_adapters


def test_failed_adapter_is_dropped_from_routing_after_ttl():
    """Changement délibéré du 2026-08-10 : un moteur malade ne reçoit plus de
    trafic tant qu'un moteur sain sert la même méthode. Avant, l'ordre
    `online + offline` le mettait simplement en dernier."""
    clock = FakeClock()
    a = SpyAdapter("A", online=True)
    b = SpyAdapter("B", online=True)
    fb = FallbackInferenceAdapter([a, b], health_ttl=30.0, clock=clock)
    fb._refresh_health_if_stale()  # amorce
    assert b in fb._online_adapters

    b._online = False  # B dies
    clock.advance(31.0)
    assert fb._route("generate") == ([a], False)
    assert b not in fb._online_adapters


def test_public_health_check_is_cached_within_ttl():
    clock = FakeClock()
    a = SpyAdapter("A", online=True)
    fb = FallbackInferenceAdapter([a], health_ttl=30.0, clock=clock)
    result = fb.health_check()
    assert result["status"] == "online"
    assert result["adapters"] == [{"status": "online"}]
    assert a.health_calls == 1  # sondé par ce premier appel
    # No extra probe within TTL.
    fb.health_check()
    assert a.health_calls == 1


def test_public_health_check_reports_offline_when_all_offline():
    clock = FakeClock()
    a = SpyAdapter("A", online=False)
    fb = FallbackInferenceAdapter([a], health_ttl=30.0, clock=clock)
    result = fb.health_check()
    # Routing keeps A (safety net) but reported health is offline.
    assert result["status"] == "offline"
    assert a in fb._online_adapters
    # Cache holds within TTL: second call must not increase the probe count.
    probes_after_first_call = a.health_calls
    fb.health_check()
    assert a.health_calls == probes_after_first_call
    # The returned adapters list reflects the cached offline status.
    assert result["adapters"] == [{"status": "offline"}]
