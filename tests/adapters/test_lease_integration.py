"""Le bail VRAM enveloppe chaque appel au GPU du moteur unifié.

Ce fichier ne teste pas le bail lui-même (voir test_gpu_budget.py) : il vérifie
que chaque méthode de capacité exécute son travail GPU **entre** l'entrée et la
sortie de `with self.gpu_budget.lease(<clé>)`. Le `FakeBudget` note l'ordre des
événements dans une liste partagée avec les appels HTTP/modèle factices ; c'est
cet ordre, et rien d'autre, qui fait la preuve.

Partie texte (clé `llm`) : `generate`, `generate_structured`, `stream_generate`.
`calculate_uncertainty` et `get_diagnostics` ne parlent pas à Ollama (ils lisent
`_last_completion` / `_last_logprobs`) : rien à tenir, donc rien à tester ici.

Partie capacités (mixins et composants, plus bas) : une ligne par méthode dans
`CAPABILITY_TABLE`, un arrangeur `_arrange_<méthode>` par ligne qui pose les
faux modèles et rend l'appel à faire.
"""

import importlib
import json
from contextlib import contextmanager
from io import BytesIO
from typing import Any, Callable, Iterator, Sequence
from unittest.mock import MagicMock, patch

import httpx
import pytest
from adapters.inference.gpu_budget import GpuBudgetError
from adapters.inference.unified_inference_adapter import UnifiedInferenceAdapter
from PIL import Image
from pydantic import BaseModel

MODULE = "adapters.inference.unified_inference_adapter"
REQ = f"{MODULE}.safe_http_request"
SAFE_URL = f"{MODULE}.is_safe_url"
CLIENT = f"{MODULE}.httpx.Client"
SLEEP = f"{MODULE}.time.sleep"


class FakeBudget:
    """Un bail qui ne tient rien mais note tout.

    Même surface que `NoopGpuBudget` (`lease`, `residents`, `journal`) pour que
    le reste du moteur ne voie pas la différence ; `events` est la liste
    partagée avec les appels factices, `calls` la suite des clés demandées.
    """

    def __init__(self, events: list[str]) -> None:
        self.events = events
        self.calls: list[str] = []
        self.journal: list[dict[str, Any]] = []

    def residents(self) -> list[str]:
        return []

    @contextmanager
    def lease(self, capability: str) -> Iterator[None]:
        self.calls.append(capability)
        self.events.append(f"enter:{capability}")
        try:
            yield
        finally:
            self.events.append(f"exit:{capability}")


def _resp(payload: Any, status: int = 200) -> MagicMock:
    r = MagicMock()
    r.status_code = status
    r.json.return_value = payload
    r.raise_for_status.return_value = None
    return r


def recording_request(
    events: list[str], responses: Sequence[Any]
) -> Callable[..., Any]:
    """Un `safe_http_request` factice : note « http » puis rend (ou lève) la
    réponse suivante. Une exception dans `responses` est levée telle quelle."""
    it = iter(responses)

    def _request(*_args: Any, **_kwargs: Any) -> Any:
        events.append("http")
        nxt = next(it)
        if isinstance(nxt, BaseException):
            raise nxt
        return nxt

    return _request


def recording_stream_client(events: list[str], lines: Sequence[str]) -> MagicMock:
    """Un `httpx.Client` factice dont le stream note « http » à l'ouverture,
    puis à chaque ligne SSE lue : la dernière ligne prouve que le bail couvre
    toute l'itération, pas seulement l'ouverture de la connexion."""

    def _iter_lines() -> Iterator[str]:
        for line in lines:
            events.append("http")
            yield line

    res = MagicMock()
    res.status_code = 200
    res.raise_for_status.return_value = None
    res.iter_lines.side_effect = _iter_lines

    stream_cm = MagicMock()
    stream_cm.__enter__.return_value = res
    stream_cm.__exit__.return_value = False

    client = MagicMock()

    def _stream(*_args: Any, **_kwargs: Any) -> MagicMock:
        events.append("http")
        return stream_cm

    client.stream.side_effect = _stream

    client_cm = MagicMock()
    client_cm.__enter__.return_value = client
    client_cm.__exit__.return_value = False
    return client_cm


def assert_leased(events: list[str], capability: str, work: str = "http") -> None:
    """Le bail entre avant le premier travail et sort après le dernier."""
    assert work in events, events
    assert events[0] == f"enter:{capability}", events
    assert events[-1] == f"exit:{capability}", events


@pytest.fixture(autouse=True)
def _no_real_sleep():
    with patch(SLEEP):
        yield


@pytest.fixture(autouse=True)
def _fresh_process_budget():
    """Le bail est un cache de module : chaque test repart d'un processus vierge."""
    from adapters.inference.gpu_budget import reset_process_budget

    reset_process_budget()
    yield
    reset_process_budget()


@pytest.fixture
def engine() -> tuple[UnifiedInferenceAdapter, list[str]]:
    # Un modèle qui a sa ligne dans GPU_COSTS_MB : sur un poste avec CUDA, le
    # constructeur bâtit un vrai bail et un modèle sans coût journalise une
    # erreur. Le bail réel est remplacé juste après, avant tout appel.
    e = UnifiedInferenceAdapter(
        api_base="http://llm:8000/v1",
        model_name="qwen2.5:7b-instruct",
        api_key="secret",
    )
    events: list[str] = []
    e.gpu_budget = FakeBudget(events)  # type: ignore[assignment]
    return e, events


# --- generate ----------------------------------------------------------------


def test_generate_runs_its_http_call_under_the_llm_lease(engine):
    e, events = engine
    ok = _resp({"choices": [{"message": {"content": "salut"}}]})
    with patch(REQ, side_effect=recording_request(events, [ok])):
        assert e.generate("x").text == "salut"
    assert events == ["enter:llm", "http", "exit:llm"]


def test_generate_holds_one_lease_across_its_retries(engine):
    """Un seul bail pour toutes les tentatives : relâcher entre deux essais
    laisserait un autre modèle s'intercaler et forcerait un rechargement."""
    e, events = engine
    ok = _resp({"choices": [{"message": {"content": "enfin"}}]})
    with patch(
        REQ,
        side_effect=recording_request(events, [httpx.ConnectError("boom"), ok]),
    ):
        assert e.generate("x").text == "enfin"
    assert events == ["enter:llm", "http", "http", "exit:llm"]


# --- generate_structured -----------------------------------------------------


class _User(BaseModel):
    name: str


def test_generate_structured_native_call_is_leased(engine):
    e, events = engine
    native = _resp({"message": {"content": json.dumps({"name": "Rei"})}})
    with patch(REQ, side_effect=recording_request(events, [native])):
        assert e.generate_structured("x", _User).name == "Rei"
    assert events == ["enter:llm", "http", "exit:llm"]


def test_generate_structured_fallback_stays_under_the_outer_lease(engine):
    """Natif refusé -> repli sur `generate` (bail réentrant) : l'entrée
    externe précède le premier appel et sa sortie suit le dernier."""
    e, events = engine
    refused = _resp({}, status=500)
    ok = _resp({"choices": [{"message": {"content": json.dumps({"name": "Asuka"})}}]})
    with patch(REQ, side_effect=recording_request(events, [refused, ok])):
        assert e.generate_structured("x", _User).name == "Asuka"
    assert_leased(events, "llm")
    assert events.count("http") == 2


# --- stream_generate ---------------------------------------------------------


def test_stream_generate_is_leased_for_the_whole_iteration(engine):
    e, events = engine
    lines = [
        "data: " + json.dumps({"choices": [{"delta": {"content": "Hel"}}]}),
        "data: " + json.dumps({"choices": [{"delta": {"content": "lo"}}]}),
        "data: [DONE]",
    ]
    client_cm = recording_stream_client(events, lines)
    with patch(SAFE_URL, return_value=True), patch(CLIENT, return_value=client_cm):
        chunks = list(e.stream_generate("x"))
    assert [c.text for c in chunks] == ["Hel", "lo"]
    # ouverture + 3 lignes lues, toutes entre l'entrée et la sortie du bail
    assert events == ["enter:llm"] + ["http"] * 4 + ["exit:llm"]


def test_stream_generate_takes_no_lease_before_the_first_pull(engine):
    """Un générateur ne fait rien tant qu'on ne l'itère pas : créer le stream
    ne doit pas prendre le bail (sinon un appelant qui prépare deux flux
    tiendrait le GPU pour rien)."""
    e, events = engine
    client_cm = recording_stream_client(events, ["data: [DONE]"])
    with patch(SAFE_URL, return_value=True), patch(CLIENT, return_value=client_cm):
        gen = e.stream_generate("x")
        assert events == []
        list(gen)
    assert_leased(events, "llm")


# =============================================================================
# Partie capacités (mixins + composants) : chaque méthode charge ET exécute
# entre l'entrée et la sortie de son bail. Les modèles sont remplacés par des
# faux qui notent « load » (chargeur patché) et « model » (passe avant) dans la
# même liste que le bail : leur position entre `enter:` et `exit:` est la preuve.
# =============================================================================


def _png() -> bytes:
    buf = BytesIO()
    Image.new("RGB", (4, 4), "white").save(buf, format="PNG")
    return buf.getvalue()


def _loader(events: list[str], label: str = "load") -> Callable[[], None]:
    """Un `_load_xxx` factice : note son passage, ne charge rien."""

    def _load() -> None:
        events.append(label)

    return _load


def _recording(events: list[str], result: Any, label: str = "model") -> MagicMock:
    """Un pipeline/modèle factice : note « model » puis rend `result`."""

    def _call(*_a: Any, **_k: Any) -> Any:
        events.append(label)
        return result

    return MagicMock(side_effect=_call)


def _images(n: int = 1) -> MagicMock:
    out = MagicMock()
    out.images = [Image.new("RGB", (8, 8)) for _ in range(n)]
    return out


def assert_wrapped(events: list[str], capability: str) -> None:
    """Chargement et inférence entre l'entrée et la sortie du bail `capability`,
    et rien avant ni après."""
    assert "model" in events, events
    assert events[0] == f"enter:{capability}", events
    assert events[-1] == f"exit:{capability}", events
    assert events.count(f"enter:{capability}") == 1, events


def _install_fake_budget(e: UnifiedInferenceAdapter, fake: FakeBudget) -> None:
    """Le moteur ET ses composants (qui tiennent le contexte construit à
    l'init) doivent voir le même faux bail."""
    e.gpu_budget = fake  # type: ignore[assignment]
    e._rerank._ctx.gpu_budget = fake  # type: ignore[assignment]


@pytest.fixture
def cap_engine(monkeypatch) -> tuple[UnifiedInferenceAdapter, list[str]]:
    monkeypatch.delenv("COHERE_API_KEY", raising=False)
    e = UnifiedInferenceAdapter(
        api_base="http://llm:8000/v1",
        model_name="qwen2.5:7b-instruct",
        api_key="secret",
    )
    events: list[str] = []
    _install_fake_budget(e, FakeBudget(events))
    return e, events


# --- arrangeurs : (méthode, clé) -> pose les faux et rend l'appel à faire ----


def _arrange_generate_image_description(e, events, monkeypatch):
    proc = MagicMock()
    proc.apply_chat_template.return_value = "<img> décris"
    proc.return_value.to.return_value = {"input_ids": "ids"}
    proc.batch_decode.return_value = ["Assistant: un chat"]
    model = MagicMock()
    model.generate = _recording(events, ["ids"])
    e._vlm_processor, e._vlm_model = proc, model
    return lambda: e.generate_image_description(_png())


def _arrange_detect_objects(e, events, monkeypatch):
    hit = {
        "label": "chat",
        "score": 0.9,
        "box": {"xmin": 0, "ymin": 0, "xmax": 1, "ymax": 1},
    }
    e._detector_pipeline = _recording(events, [hit])
    return lambda: e.detect_objects(_png(), ["chat"])


def _arrange_video_vlm(e, events, monkeypatch, method: str, extra=()):
    monkeypatch.setattr(e, "_load_video_vlm", _loader(events))
    monkeypatch.setattr(
        e, "_sample_video_frames", lambda *_a, **_k: [Image.new("RGB", (8, 8))]
    )
    proc = MagicMock()
    proc.apply_chat_template.return_value = "<video> décris"
    proc.return_value.to.return_value = {"input_ids": "ids"}
    proc.batch_decode.return_value = ["[]"]
    model = MagicMock()
    model.generate = _recording(events, ["ids"])
    e._video_processor, e._video_vlm = proc, model
    return lambda: getattr(e, method)(b"mp4", *extra)


def _arrange_generate_video_description(e, events, monkeypatch):
    return _arrange_video_vlm(e, events, monkeypatch, "generate_video_description")


def _arrange_localize_video_actions(e, events, monkeypatch):
    return _arrange_video_vlm(
        e, events, monkeypatch, "localize_video_actions", (["saut"],)
    )


def _arrange_generate_image(e, events, monkeypatch):
    monkeypatch.setattr(e, "_load_txt2img", _loader(events))
    e.pipe = _recording(events, _images())
    return lambda: e.generate_image("un chat")


def _arrange_generate_sprite(e, events, monkeypatch):
    monkeypatch.setattr(e, "_load_txt2img", _loader(events))
    e.pipe = _recording(events, _images())
    return lambda: e.generate_sprite("un chat")


def _arrange_transform_image_to_anime(e, events, monkeypatch):
    monkeypatch.setattr(e, "_load_img2img", _loader(events))
    e._img2img_pipe = _recording(events, _images())
    return lambda: e.transform_image_to_anime(_png())


def _arrange_inpaint_text_bubbles(e, events, monkeypatch):
    monkeypatch.setattr(e, "_load_inpainting", _loader(events))
    e._inpaint_pipe = _recording(events, _images())
    return lambda: e.inpaint_text_bubbles(
        _png(), [{"text": "salut", "bbox": [0, 0, 2, 2]}]
    )


def _arrange_transform_video_to_anime(e, events, monkeypatch):
    import numpy as np

    monkeypatch.setattr(e, "_load_video_pipe", _loader(events))
    pipe = _recording(events, _images(2))
    pipe.unet = MagicMock()
    e._video_pipe = pipe
    frame = np.zeros((8, 8, 3), dtype=np.uint8)
    # `import_module` et non la cible en chaîne : après la purge de
    # `sys.modules` du conftest (déclenchée par un fichier précédent, ex.
    # test_video_pipe_sdxl), l'attribut du paquet `core.utils` pointe sur un
    # module MORT, alors que l'import local du mixin repasse par `sys.modules`.
    # Patcher par chaîne visait le mort : ffmpeg recevait b"mp4". Même geste
    # que `_two_frames` dans test_video_pipe_sdxl.
    video_frames = importlib.import_module("core.utils.video_frames")
    monkeypatch.setattr(
        video_frames, "read_video", lambda *_a, **_k: ([frame, frame], 24.0)
    )
    # L'encodeur mp4 n'a rien à prouver ici : on ne mesure que le GPU.
    monkeypatch.setattr("adapters.inference.image_gen_mixin.imageio", MagicMock())
    return lambda: e.transform_video_to_anime(b"mp4")


def _arrange_clone_voice(e, events, monkeypatch):
    monkeypatch.setattr(e, "_load_xtts", _loader(events))
    tts = MagicMock()
    tts.tts_to_file = _recording(events, None)
    e._tts_model = tts
    return lambda: e.clone_voice("salut", b"wav")


def _arrange_generate_soundscape(e, events, monkeypatch):
    import numpy as np

    monkeypatch.setattr(e, "_load_audioldm", _loader(events))
    out = MagicMock()
    out.audios = [np.zeros(160, dtype=np.float32)]
    e._audioldm_pipeline = _recording(events, out)
    return lambda: e.generate_soundscape({"scene": "forêt", "actions": []})


def _arrange_estimate_depth(e, events, monkeypatch):
    e._depth_pipeline = _recording(events, {"depth": Image.new("L", (4, 4))})
    return lambda: e.estimate_depth(_png())


def _fake_clip(events, monkeypatch) -> MagicMock:
    """Un `_clip_model` factice, et un `sentence_transformers.util` factice au
    point d'import : le vrai paquet tire `datasets`/pyarrow, qui refuse d'être
    réimporté après la purge de modules du conftest (ArrowKeyError)."""
    import sys

    import torch

    st = MagicMock()
    st.util.cos_sim.return_value = torch.ones(1, 1)
    monkeypatch.setitem(sys.modules, "sentence_transformers", st)
    clip = MagicMock()
    clip.encode = _recording(events, torch.ones(1, 4))
    return clip


def _arrange_calculate_visual_similarity(e, events, monkeypatch):
    e._clip_model = _fake_clip(events, monkeypatch)
    return lambda: e.calculate_visual_similarity("naruto", "naruto", "anime")


def _arrange_visual_rerank(e, events, monkeypatch):
    monkeypatch.setattr(e, "_load_clip_model", _loader(events))
    monkeypatch.setattr(
        e, "_fetch_images_sync", lambda urls: [Image.new("RGB", (8, 8))]
    )
    e._clip_model = _fake_clip(events, monkeypatch)
    return lambda: e.visual_rerank("naruto", ["http://x/a.png"])


def _arrange_get_multimodal_late_interaction(e, events, monkeypatch):
    monkeypatch.setattr(e, "_load_colpali_engine", _loader(events))
    proc = MagicMock()
    proc.process_images.return_value.to.return_value = {"pixel_values": "px"}
    emb = MagicMock()
    emb.cpu.return_value.tolist.return_value = [[0.1, 0.2]]
    e._colpali_processor, e._colpali_model = proc, _recording(events, emb)
    return lambda: e.get_multimodal_late_interaction(_png())


def _arrange_rerank_documents(e, events, monkeypatch):
    enc = MagicMock()
    enc.predict = _recording(events, [0.5])
    e._rerank._cross_encoder = enc
    return lambda: e.rerank_documents("q", ["doc"])


def _arrange_process_manga_page(e, events, monkeypatch):
    e._manga_ocr._pipeline = _recording(events, [{"generated_text": "salut"}])
    return lambda: e.process_manga_page(_png())


CAPABILITY_TABLE = [
    ("generate_image_description", "vlm"),
    ("detect_objects", "vlm"),
    ("generate_video_description", "video_vlm"),
    ("localize_video_actions", "video_vlm"),
    ("generate_image", "flux"),
    ("generate_sprite", "flux"),
    ("transform_image_to_anime", "flux"),
    ("inpaint_text_bubbles", "flux"),
    ("transform_video_to_anime", "sdxl_turbo"),
    ("clone_voice", "xtts"),
    ("generate_soundscape", "audioldm"),
    ("estimate_depth", "depth"),
    ("calculate_visual_similarity", "clip"),
    ("visual_rerank", "clip"),
    ("get_multimodal_late_interaction", "colpali"),
    ("rerank_documents", "rerank"),
    ("process_manga_page", "ocr"),
]


@pytest.mark.parametrize(("method", "capability"), CAPABILITY_TABLE)
def test_each_capability_loads_and_runs_under_its_lease(
    cap_engine, monkeypatch, method: str, capability: str
):
    e, events = cap_engine
    call = globals()[f"_arrange_{method}"](e, events, monkeypatch)
    call()
    assert_wrapped(events, capability)
    assert e.gpu_budget.calls == [capability]  # type: ignore[union-attr]


class RefusingBudget(FakeBudget):
    """Un bail qui refuse à l'entrée (coût trop grand, verrou dépassé...)."""

    @contextmanager
    def lease(self, capability: str) -> Iterator[None]:
        self.calls.append(capability)
        raise GpuBudgetError(f"{capability} : refus")
        yield  # pragma: no cover - jamais atteint, mais rend la fonction générateur


def _arrange_get_video_temporal_embeddings(e, events, monkeypatch):
    return _arrange_video_vlm(e, events, monkeypatch, "get_video_temporal_embeddings")


@pytest.mark.parametrize(
    ("method", "capability"),
    CAPABILITY_TABLE + [("get_video_temporal_embeddings", "video_vlm")],
)
def test_a_lease_refusal_surfaces_as_gpu_budget_error(
    cap_engine, monkeypatch, method: str, capability: str
):
    """Un refus du bail est un 503 « GPU occupé » (`handle_brain_errors` ne le
    reconnaît que sous son type) : il doit traverser les `except Exception` des
    mixins tel quel — ni ré-enveloppé en `InferenceError` (500), ni avalé en
    faux résultat (200 avec un zéro, un « status: error », un repli)."""
    e, events = cap_engine
    _install_fake_budget(e, RefusingBudget(events))
    call = globals()[f"_arrange_{method}"](e, events, monkeypatch)
    with pytest.raises(GpuBudgetError):
        call()
    assert "model" not in events, events  # refusé = rien n'a tourné


def test_video_temporal_embeddings_lease_the_vlm_then_clip_in_sequence(
    cap_engine, monkeypatch
):
    """Deux modèles pour un appel : le VLM vidéo puis CLIP pour l'embedding
    du résumé. Deux baux à la suite, jamais emboîtés : le GPU n'a pas à
    tenir les deux en même temps."""
    import numpy as np

    e, events = cap_engine
    call = _arrange_video_vlm(e, events, monkeypatch, "get_video_temporal_embeddings")
    monkeypatch.setattr(e, "_load_clip_model", _loader(events, "load:clip"))
    clip = MagicMock()
    clip.encode = _recording(events, np.zeros(2), "model:clip")
    e._clip_model = clip
    out = call()
    assert out[0]["embedding"] == [0.0, 0.0]
    assert events == [
        "enter:video_vlm",
        "load",
        "model",
        "exit:video_vlm",
        "enter:clip",
        "load:clip",
        "model:clip",
        "exit:clip",
    ]


def test_speech_to_speech_takes_stt_llm_xtts_leases_in_sequence(
    cap_engine, monkeypatch
):
    """Trois baux à la suite (stt, llm, xtts), chacun refermé avant le
    suivant : la cascade ne demande jamais deux modèles à la fois."""
    e, events = cap_engine
    monkeypatch.setattr(e, "_load_stt", _loader(events, "load:stt"))
    monkeypatch.setattr(e, "_transcribe", _recording(events, "bonjour", "model:stt"))
    monkeypatch.setattr(e, "_synthesize", _recording(events, b"wav", "model:xtts"))
    ok = _resp({"choices": [{"message": {"content": "salut"}}]})
    with patch(REQ, side_effect=recording_request(events, [ok])):
        assert e.speech_to_speech(b"audio") == b"wav"
    assert e.gpu_budget.calls == ["stt", "llm", "xtts"]  # type: ignore[union-attr]
    assert events == [
        "enter:stt",
        "load:stt",
        "model:stt",
        "exit:stt",
        "enter:llm",
        "http",
        "exit:llm",
        "enter:xtts",
        "model:xtts",
        "exit:xtts",
    ]


# --- le contexte des composants et l'accesseur des mixins -------------------


def test_component_context_carries_a_noop_budget_by_default():
    from adapters.inference.components.context import InferenceComponentContext
    from adapters.inference.gpu_budget import NoopGpuBudget

    a = InferenceComponentContext(log_usage=MagicMock())
    b = InferenceComponentContext(log_usage=MagicMock())
    assert isinstance(a.gpu_budget, NoopGpuBudget)
    assert a.gpu_budget is not b.gpu_budget  # jamais un journal partagé


def test_unified_hands_its_own_budget_to_its_components():
    e = UnifiedInferenceAdapter(
        api_base="http://llm:8000/v1", model_name="qwen2.5:7b-instruct"
    )
    assert e._rerank._ctx.gpu_budget is e.gpu_budget
    assert e._manga_ocr._ctx.gpu_budget is e.gpu_budget


def test_every_mixin_host_shares_the_process_budget():
    """`DiffusersAdapter` et `VisionTransformersAdapter` composent les mixins
    sans passer par `UnifiedInferenceAdapter` : leurs `with
    self.gpu_budget.lease(...)` doivent trouver LE bail du processus (mesuré
    le 2026-09-12 : avec un no-op privé, FateZero chargeait son pipeline hors
    bail à côté du 7B résident, et faisait OOM). Le setter reste, pour les
    tests et les remplacements explicites."""
    from adapters.inference.diffusers_adapter import DiffusersAdapter
    from adapters.inference.gpu_budget import process_budget
    from adapters.inference.vision_transformers_adapter import (
        VisionTransformersAdapter,
    )

    d1, d2, v = DiffusersAdapter(), DiffusersAdapter(), VisionTransformersAdapter()
    assert d1.gpu_budget is process_budget()
    assert d1.gpu_budget is d2.gpu_budget is v.gpu_budget
    fake = FakeBudget([])
    d1.gpu_budget = fake  # type: ignore[assignment]
    assert d1.gpu_budget is fake
    assert d2.gpu_budget is process_budget()  # l'override est propre à d1


def _diffusers_host():
    """Construit comme dans test_adapter_health_check.py : sans __init__, donc
    sans risque de charger un modèle."""
    from adapters.inference.diffusers_adapter import DiffusersAdapter

    d = object.__new__(DiffusersAdapter)
    d.model_id = "black-forest-labs/FLUX.1-schnell"
    d.pipe = d._img2img_pipe = d._inpaint_pipe = d._video_pipe = None
    return d


def test_diffusers_and_unified_share_one_real_budget_under_cuda(monkeypatch):
    """Sur le poste, le web est le processus GPU : le Diffusers du conteneur
    et Unified doivent tenir le MÊME bail, et le bail doit savoir évincer le
    pipeline vidéo là où il vit (chez Diffusers), en disant qui l'a rendu."""
    from adapters.inference.gpu_budget import GpuBudget, HostRegistry

    monkeypatch.setattr("torch.cuda.is_available", lambda: True)
    monkeypatch.setattr(
        "torch.cuda.mem_get_info", lambda: (6_000 * 2**20, 8_000 * 2**20)
    )
    d = _diffusers_host()
    e = UnifiedInferenceAdapter(
        api_base="http://llm:8000/v1", model_name="qwen2.5:7b-instruct"
    )
    budget = e.gpu_budget
    assert isinstance(budget, GpuBudget)
    assert d.gpu_budget is budget
    assert isinstance(budget.engine, HostRegistry)

    d._video_pipe = MagicMock()
    assert budget.engine.release("sdxl_turbo") == ["DiffusersAdapter._video_pipe"]
    assert d._video_pipe is None
    assert budget.engine.release("sdxl_turbo") == []  # plus rien nulle part


def test_a_mixin_host_releases_its_own_capability_attributes():
    """`release(clé)` est générique : un hôte hors Unified rend ses modèles
    par la même table `MODEL_ATTRS_BY_CAPABILITY`."""
    d = _diffusers_host()
    d.pipe, d._video_pipe = MagicMock(), MagicMock()
    assert d.release("flux") == ["pipe"]
    assert d.pipe is None and d._video_pipe is not None
    assert d.release("inconnue") == []
