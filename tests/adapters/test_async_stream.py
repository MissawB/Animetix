import pytest
from core.domain.entities.ai_schemas import InferenceResponse
from core.ports.inference_port import InferencePort


class FakeSyncAdapter(InferencePort):
    def generate(self, prompt, system_prompt="sys", **kwargs):
        return InferenceResponse(text="sync")

    def get_text_embedding(self, text):
        return []

    def health_check(self):
        return {"status": "online"}

    def stream_generate(self, prompt, system_prompt="sys", **kwargs):
        yield InferenceResponse(text="chunk1")
        yield InferenceResponse(text="chunk2")


@pytest.mark.asyncio
async def test_inference_port_astream_generate_wraps_sync():
    adapter = FakeSyncAdapter()
    chunks = []
    async for chunk in adapter.astream_generate("Q"):
        chunks.append(chunk.text)
    assert chunks == ["chunk1", "chunk2"]


@pytest.mark.asyncio
async def test_brain_api_adapter_astream_generate_native():
    from unittest.mock import AsyncMock, MagicMock, patch

    from adapters.inference.brain_api_adapter import BrainAPIAdapter

    adapter = BrainAPIAdapter(api_url="http://brain:5000", api_key="dev-key")

    async def fake_aiter_text():
        for chunk in ["a", "b", "c"]:
            yield chunk

    mock_response = MagicMock()
    mock_response.aiter_text.side_effect = fake_aiter_text

    mock_stream_ctx = MagicMock()
    mock_stream_ctx.__aenter__ = AsyncMock(return_value=mock_response)
    mock_stream_ctx.__aexit__ = AsyncMock()

    mock_client = MagicMock()
    mock_client.stream.return_value = mock_stream_ctx
    mock_client.__aenter__ = AsyncMock(return_value=mock_client)
    mock_client.__aexit__ = AsyncMock()

    with patch(
        "adapters.inference.brain_api_adapter.httpx.AsyncClient",
        return_value=mock_client,
    ):
        chunks = []
        async for chunk in adapter.astream_generate("Q"):
            chunks.append(chunk.text)

    assert chunks == ["a", "b", "c"]
    mock_client.stream.assert_called_once()
    args, kwargs = mock_client.stream.call_args
    assert args == ("POST", "http://brain:5000/stream_generate")
    assert kwargs["json"]["prompt"] == "Q"


@pytest.mark.asyncio
async def test_unified_astream_generate_native():
    import json as _json
    from unittest.mock import AsyncMock, MagicMock, patch

    from adapters.inference.unified_inference_adapter import UnifiedInferenceAdapter

    adapter = UnifiedInferenceAdapter(
        api_base="http://llm:8000/v1", model_name="m", api_key="k"
    )

    lines = [
        "data: " + _json.dumps({"choices": [{"delta": {"content": "Hel"}}]}),
        "data: " + _json.dumps({"choices": [{"delta": {"content": "lo"}}]}),
        "data: [DONE]",
    ]

    async def fake_aiter_lines():
        for ln in lines:
            yield ln

    mock_response = MagicMock()
    mock_response.aiter_lines.side_effect = fake_aiter_lines
    mock_response.raise_for_status.return_value = None

    mock_stream_ctx = MagicMock()
    mock_stream_ctx.__aenter__ = AsyncMock(return_value=mock_response)
    mock_stream_ctx.__aexit__ = AsyncMock()

    mock_client = MagicMock()
    mock_client.stream.return_value = mock_stream_ctx
    mock_client.__aenter__ = AsyncMock(return_value=mock_client)
    mock_client.__aexit__ = AsyncMock()

    with (
        patch(
            "adapters.inference.unified_inference_adapter.httpx.AsyncClient",
            return_value=mock_client,
        ),
        patch(
            "adapters.inference.unified_inference_adapter.is_safe_url",
            return_value=True,
        ),
    ):
        chunks = []
        async for c in adapter.astream_generate("Q", include_logprobs=False):
            chunks.append(c.text)

    assert chunks == ["Hel", "lo"]
    mock_client.stream.assert_called_once()
    args, kwargs = mock_client.stream.call_args
    assert args[0] == "POST"
    assert kwargs["json"]["stream"] is True
    assert adapter._last_completion == "Hello"


@pytest.mark.asyncio
async def test_google_genai_astream_generate_native(monkeypatch):
    from unittest.mock import AsyncMock, MagicMock, patch

    from adapters.inference.google_genai_adapter import GoogleGenAIAdapter

    monkeypatch.delenv("GEMINI_API_KEY", raising=False)

    def _chunk(text):
        c = MagicMock()
        c.text = text
        c.candidates = []
        c.usage_metadata = None
        return c

    async def fake_stream():
        for t in ["Foo", "Bar"]:
            yield _chunk(t)

    client = MagicMock()
    client.aio = MagicMock()
    client.aio.models = MagicMock()
    client.aio.models.generate_content_stream = AsyncMock(return_value=fake_stream())

    with patch(
        "adapters.inference.google_genai_adapter.genai.Client", return_value=client
    ):
        adapter = GoogleGenAIAdapter(api_key="key")

    chunks = []
    async for c in adapter.astream_generate("Q"):
        chunks.append(c.text)

    assert chunks == ["Foo", "Bar"]
    client.aio.models.generate_content_stream.assert_awaited_once()


@pytest.mark.asyncio
async def test_fallback_astream_generate_native():
    from adapters.inference.fallback_adapter import FallbackInferenceAdapter

    class FakeAdapter(InferencePort):
        def __init__(self, chunks=None, raise_on_stream=False):
            self._chunks = chunks or []
            self._raise = raise_on_stream
            self.astream_called = False

        def generate(self, prompt, system_prompt="sys", **kwargs):
            return InferenceResponse(text="gen-fallback")

        def get_text_embedding(self, text):
            return []

        def health_check(self):
            return {"status": "online"}

        def stream_generate(self, prompt, system_prompt="sys", **kwargs):
            for c in self._chunks:
                yield InferenceResponse(text=c)

        async def astream_generate(self, prompt, system_prompt="sys", **kwargs):
            self.astream_called = True
            if self._raise:
                raise RuntimeError("boom")
            for c in self._chunks:
                yield InferenceResponse(text=c)

    # 1) First adapter works -> its chunks are relayed.
    good = FakeAdapter(chunks=["x", "y"])
    fb = FallbackInferenceAdapter(adapters=[good])
    out = [c.text async for c in fb.astream_generate("Q")]
    assert out == ["x", "y"]
    assert good.astream_called is True

    # 2) First raises at the probe -> falls through to the second.
    bad = FakeAdapter(raise_on_stream=True)
    good2 = FakeAdapter(chunks=["z"])
    fb2 = FallbackInferenceAdapter(adapters=[bad, good2])
    out2 = [c.text async for c in fb2.astream_generate("Q")]
    assert out2 == ["z"]
    assert bad.astream_called is True
    assert good2.astream_called is True

    # 3) All fail -> final fallback to agenerate (generate).
    b1 = FakeAdapter(raise_on_stream=True)
    b2 = FakeAdapter(raise_on_stream=True)
    fb3 = FallbackInferenceAdapter(adapters=[b1, b2])
    out3 = [c.text async for c in fb3.astream_generate("Q")]
    assert out3 == ["gen-fallback"]
    assert all(a.astream_called for a in (b1, b2))


@pytest.mark.asyncio
async def test_fallback_astream_generate_falls_through_on_failure_sentinel():
    """L'ÉCHEC DOUX du chemin async : un premier chunk qui arrive normalement,
    mais marqué `is_error`.

    Le cas au-dessus ne couvre que les pannes bruyantes (exception au sondage).
    Or un moteur qui répond poliment « je n'ai pas pu » est le cas courant :
    c'est la sentinelle typée `InferenceResponse.is_error`, et c'est pour elle
    que le premier chunk est validé AVANT d'être rendu — un générateur déjà
    commencé ne se rejoue pas.

    Cette branche n'était couverte par AUCUN test : neutralisée en `if True`,
    la totalité de `tests/adapters` et `tests/core` passait (2110 tests). Son
    jumeau synchrone, lui, était bien gardé — l'asymétrie ne se voyait pas.
    """
    from adapters.inference.fallback_adapter import FallbackInferenceAdapter

    class _Poli(InferencePort):
        """Répond, mais marque sa réponse en échec."""

        def __init__(self, chunks, ok=True):
            self._chunks = chunks
            self._ok = ok
            self.astream_called = False

        def generate(self, prompt, system_prompt="sys", **kwargs):
            return InferenceResponse(text="gen-fallback")

        def get_text_embedding(self, text):
            return []

        def health_check(self):
            return {"status": "online"}

        def stream_generate(self, prompt, system_prompt="sys", **kwargs):
            yield InferenceResponse(text=self._chunks[0])

        async def astream_generate(self, prompt, system_prompt="sys", **kwargs):
            self.astream_called = True
            for i, c in enumerate(self._chunks):
                if i == 0 and not self._ok:
                    yield InferenceResponse.failure(c)
                else:
                    yield InferenceResponse(text=c)

    poli = _Poli(["je ne peux pas", "suite jamais lue"], ok=False)
    sain = _Poli(["ok"])
    fb = FallbackInferenceAdapter(adapters=[poli, sain])

    out = [c.text async for c in fb.astream_generate("Q")]

    # Le moteur poli a bien été essayé, et RIEN de ce qu'il a produit ne sort.
    assert poli.astream_called is True
    assert sain.astream_called is True
    assert out == ["ok"]
