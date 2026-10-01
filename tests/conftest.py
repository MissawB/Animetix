import asyncio
import os
import sys

os.environ["DJANGO_ALLOW_ASYNC_UNSAFE"] = "true"

# BrainAPIAdapter.__init__ raises ConfigurationError when its URL is unset (it
# is required — no sensible local default). The DI fallback chain constructs
# every adapter eagerly, so any test that builds the inference chain needs a
# syntactically-valid dummy URL; no real HTTP is performed at construction.
# setdefault keeps a real value (dev .env / CI secret) when one is provided.
#
# Since the LLM extraction (review 1, 2026-08-26) the container's
# `brain_api_adapter`/`brain_guardrail_adapter` providers compose LLM_API_URL
# for text (BRAIN_API_URL only backs `vision_api_url` now) — without this,
# any test that builds the eager fallback chain with local inference disabled
# (e.g. PersonalizationMiddleware in the vertex tests) hits
# "BRAIN_API_URL is not configured" despite BRAIN_API_URL being set, because
# it is LLM_API_URL that construction actually needs.
os.environ.setdefault("BRAIN_API_URL", "http://localhost:5000")
os.environ.setdefault("LLM_API_URL", "http://localhost:5000")

if sys.platform == "win32":
    # Fail-fast : on impose la Proactor loop et on laisse toute erreur remonter,
    # plutôt que de la masquer silencieusement (ce qui ferait tourner la suite sur
    # la mauvaise policy d'event-loop → pollution async difficile à diagnostiquer).
    asyncio.set_event_loop_policy(asyncio.WindowsProactorEventLoopPolicy())

import tracemalloc  # noqa: E402

import pytest  # noqa: E402


def _llm_backend_reachable() -> bool:
    """True si le backend LLM (ollama via ``LLM_API_BASE``) accepte une connexion TCP.

    Permet de *skipper* (au lieu d'échouer durement) les tests
    ``@pytest.mark.integration`` qui exigent un LLM live, quand celui-ci est absent
    (CI sans ollama, dev hors-ligne).
    """
    import socket  # noqa: E402
    from urllib.parse import urlparse  # noqa: E402

    base = os.getenv("LLM_API_BASE", "http://localhost:11434/v1")
    parsed = urlparse(base)
    host = parsed.hostname or "localhost"
    port = parsed.port or (443 if parsed.scheme == "https" else 11434)
    try:
        with socket.create_connection((host, port), timeout=0.75):
            return True
    except OSError:
        return False


def pytest_collection_modifyitems(config, items):
    """Skip gracieux des tests ``integration`` si le backend LLM est injoignable.

    La CI unitaire les exclut déjà via ``-m "not integration"`` ; ce hook permet en
    plus de lancer la suite **complète** n'importe où (et le job CI d'intégration
    non-bloquant) sans échec dur quand ollama n'est pas démarré.
    """
    if _llm_backend_reachable():
        return
    skip_integration = pytest.mark.skip(
        reason="LLM backend (ollama @ LLM_API_BASE) injoignable — test d'intégration skippé"
    )
    for item in items:
        if "integration" in item.keywords:
            item.add_marker(skip_integration)


def create_image_bytes(
    width: int = 256, height: int = 256, mode: str = "RGB", fmt: str = "JPEG"
) -> bytes:
    """Create an image in memory and return its bytes.
    Used by test fixtures to avoid filesystem I/O.
    """
    from io import BytesIO  # noqa: E402

    from PIL import Image  # noqa: E402

    img = Image.new(mode, (width, height), color=(73, 109, 137))
    buf = BytesIO()
    img.save(buf, format=fmt)
    return buf.getvalue()


from unittest.mock import MagicMock  # noqa: E402


@pytest.fixture(scope="session", autouse=True)
def enable_tracemalloc():
    """Enable tracemalloc for the entire test session to silence resource warnings."""
    tracemalloc.start()
    yield
    tracemalloc.stop()


@pytest.fixture(scope="session", autouse=True)
def _preload_urlconf():
    """Charge l'URLConf (donc tous les modules de vues) AVANT le premier
    snapshot de ``_cleanup_module_pollution``.

    Sans ça, l'URLConf se charge paresseusement pendant le premier test qui
    fait un ``reverse()`` : ses modules de vues sont purgés au teardown alors
    que le résolveur d'URLs Django (persistant) garde les fonctions de
    l'ancienne instance. Un ``patch("animetix.xxx.yyy")`` ultérieur ré-importe
    une seconde instance et patche la mauvaise (split-brain) — vu en CI le
    2026-07-10 sur un test de la vue Eventarc (retirée depuis).
    """
    from django.urls import get_resolver

    get_resolver().url_patterns


@pytest.fixture(autouse=True)
def _cleanup_module_pollution():
    """Garde-fou anti-pollution entre tests (défense en profondeur).

    Snapshot/restore complet de ``sys.modules`` : tout module ajouté, remplacé
    ou supprimé pendant le test est restauré à l'identique. Cela couvre les
    ``MagicMock``, les ``types.ModuleType`` fakes, les sentinelles ``None``, et
    les remplacements de vrais modules — là où l'ancien garde ne détectait que
    les instances de ``Mock``.
    """
    snapshot = dict(sys.modules)
    yield
    # Modules with irreversible import-time global registration must never be
    # purged: deleting them forces a re-import that duplicate-registers and
    # crashes unrelated later tests. numba registers PolynomialType (and other
    # numpy types) into a process-global type registry on import; llvmlite holds
    # native LLVM bindings.
    #
    # The local ML/inference stack (torch + the HuggingFace/audio libraries
    # loaded alongside it) joins them for the same reason, found by
    # bisection on 2026-08-07 (`tests/api/test_manga_translate_billing.py` +
    # `tests/adapters/test_fallback_adapter.py`): the FIRST real Django
    # request in a reduced test selection is often what first instantiates
    # `Container.inference.inference_engine` (a lazy `Singleton`), which
    # wires the full local adapter stack -- torch, transformers, tokenizers,
    # safetensors, accelerate, torchvision/torchgen/triton, librosa,
    # soundfile(+soxr) all get imported for real, mid-test, in ONE go. That
    # makes them "added during the test" here, purged at its teardown, and
    # the NEXT test that touches any of them re-imports from scratch --
    # several of these packages ship C/Rust extensions with ONE-SHOT
    # per-process global registration, and a bare re-import crashes with a
    # different symptom depending which one goes first: `torch/overrides.py`'s
    # `_add_docstr(_has_torch_function, ...)` raises "already has a
    # docstring"; `torch.library`'s op registration (via `torch.distributed`)
    # raises "already ... registered from python"; `tokenizers`' PyO3
    # extension raises "may only be initialized once per interpreter
    # process". Three different subsystems, same root cause -- keep the
    # whole cluster pinned once imported, same as numba/llvmlite.
    # protobuf joint le cluster pour la meme raison, mesuree le 2026-09-09 sur
    # `tests/core` au complet : `test_vertex_ai_detection_enabled_success`
    # echouait sur
    #
    #   TypeError: Couldn't build proto file into descriptor pool: duplicate
    #   file name google/cloud/aiplatform_v1/types/user_action_reference.proto
    #
    # Le pool de descripteurs de protobuf est GLOBAL AU PROCESSUS. Un test
    # importe `google.cloud.aiplatform` pour de vrai, la purge le retire a son
    # teardown, et le suivant le reimporte : les modules generes rejouent alors
    # leur enregistrement dans un pool qui, lui, n'a jamais ete vide. Le test
    # passe seul et echoue dans la suite -- meme signature que numba et torch.
    #
    # `google.protobuf` et `google._upb` (l'extension C qui PORTE le pool) sont
    # pinnes avec : les laisser se reimporter fabriquerait un second pool, et
    # des modules generes pinnes pointant vers un pool neuf est un etat encore
    # moins comprehensible que l'erreur d'origine.
    _unpurgeable = (
        "numba",
        "llvmlite",
        "google.protobuf",
        "google._upb",
        "google.cloud.aiplatform",
        "torch",
        "tokenizers",
        "safetensors",
        "accelerate",
        "transformers",
        "torchvision",
        "torchgen",
        "triton",
        "librosa",
        "soundfile",
        "soxr",
    )
    # Remove any module added during the test
    for name in set(sys.modules) - set(snapshot):
        if name.startswith(_unpurgeable):
            continue
        del sys.modules[name]
    # Restore any module that was replaced or deleted during the test
    for name, mod in snapshot.items():
        if sys.modules.get(name) is not mod:
            sys.modules[name] = mod
    try:
        from core.utils.lazy_import import _loaded_modules

        _loaded_modules.clear()
    except Exception:
        pass


@pytest.fixture(autouse=True)
def _fresh_gpu_process_budget():
    """Le bail VRAM est UN cache de module par processus
    (``adapters.inference.gpu_budget.process_budget``) : le premier adaptateur
    construit fixe le modèle et le coût pour tous les suivants. Sur un poste
    avec CUDA, un test qui construit ``UnifiedInferenceAdapter()`` avec le
    modèle de l'env (27B, 17 700 Mo) laisserait alors un bail qui refuse
    ``lease("llm")`` à tous les tests d'après, dont ceux qui, avec un nom de
    modèle factice, comptaient sur un no-op (mesuré le 2026-09-12 sur
    ``tests/adapters/test_unified_inference_adapter.py``, 14 échecs en suite,
    0 seul). Remise à zéro avant et après chaque test, SANS importer le module
    (un import ici le ferait purger par ``_cleanup_module_pollution`` et
    dupliquerait ``GpuLeaseMixin``)."""

    def _reset():
        module = sys.modules.get("adapters.inference.gpu_budget")
        if module is not None:
            module.reset_process_budget()

    _reset()
    yield
    _reset()


@pytest.fixture(autouse=True)
def _clear_throttle_cache():
    """Clear the Django cache before each test.

    DRF throttles (``CpuGameThrottle``, ``BurstAnonRateThrottle``, ...) keep
    their request counters in the default cache (LocMemCache in tests). Without
    a reset, counters accumulate across tests and cause spurious 429s in tests
    that don't expect throttling.
    """
    from django.core.cache import cache

    cache.clear()
    yield


@pytest.fixture(autouse=True)
def _reset_active_language():
    """``LocaleMiddleware`` active la langue de la requête dans le fil et ne la
    rend jamais : après une requête sur ``/en/...`` (``test_wallet_costs``),
    tous les tests suivants du même fil voyaient les messages Django en
    anglais (``test_forms`` rouge en CI le 2026-10-01, vert seul)."""
    from django.utils import translation

    yield
    translation.deactivate()


@pytest.fixture
def sample_image():
    """Return JPEG bytes of a 256x256 RGB image for tests.
    Uses the helper to keep image creation logic in one place.
    """
    return create_image_bytes(width=256, height=256, mode="RGB", fmt="JPEG")


@pytest.fixture
def mock_pipeline():
    """Provide a generic mocked pipeline that returns a depth Image.
    Used by both DiffusersAdapter and VisionTransformersAdapter tests.
    """
    pipeline = MagicMock()
    MagicMock()
    # Create a simple grayscale image for depth
    from PIL import Image  # noqa: E402

    dummy_depth_image = Image.new("L", (256, 256), color=128)
    pipeline.return_value = {"depth": dummy_depth_image}
    return pipeline


@pytest.fixture
def mock_container():
    """Generic mock container for dependency injection tests."""
    container = MagicMock()
    # MagicMock auto-creates the nested sub-container paths on access
    # (container.core.x, container.agentic.y, ...); configure per-test.
    return container


@pytest.fixture
def api_client():
    """Shared DRF test client — previously redefined identically in ~39 test
    files. A test needing something else (e.g. Django's plain `Client`) defines
    its own local `api_client`, which shadows this one."""
    from rest_framework.test import APIClient  # noqa: E402

    return APIClient()


@pytest.fixture
def mock_engine():
    """Shared bare mocked inference engine — previously redefined identically in
    ~16 test files. Tests needing a pre-configured engine (stream_generate,
    generate, ...) define their own local `mock_engine`, which shadows this."""
    return MagicMock()


@pytest.fixture
def mock_prompt_manager():
    """Shared mocked PromptManager — previously redefined in ~18 test files with
    incidentally-different return strings that NO test asserts on (it's mocked
    only so the service-under-test can run). `get_prompt` returns a default
    (formatted, system) tuple. Tests needing a typed `spec=PromptManager` or a
    per-key `side_effect` define their own local fixture, which shadows this."""
    pm = MagicMock()
    pm.get_prompt.return_value = ("formatted prompt", "system prompt")
    return pm
