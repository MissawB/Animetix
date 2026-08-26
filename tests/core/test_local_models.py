import importlib


def test_canonical_defaults():
    from core.utils import local_models as lm

    # Le role LLM pointe qwen3.8:27b depuis l'extraction du service de texte
    # (2026-08-26). Le litteral etait reste sur l'ancien tag : le test ne
    # passait plus que sur un poste dont le .env epinglait encore
    # LLM_MODEL_NAME=qwen2.5:7b-instruct, et aurait rougi en CI.
    assert lm.LLM_OLLAMA_MODEL == "qwen3.8:27b"
    assert lm.LOCAL_TEXT_MODEL == "Qwen/Qwen3.5-9B"
    assert lm.DRAFT_TEXT_MODEL == "Qwen/Qwen2.5-0.5B-Instruct"
    assert lm.COMPACT_REASONING_MODEL == "WeiboAI/VibeThinker-3B"
    assert lm.LOCAL_DIFFUSION_MODEL_ID == "black-forest-labs/FLUX.1-schnell"


def test_env_overrides(monkeypatch):
    import core.utils.local_models as lm

    monkeypatch.setenv("LLM_MODEL_NAME", "llm-x")
    monkeypatch.setenv("LOCAL_MODEL_ID", "text-x")
    monkeypatch.setenv("DRAFT_MODEL_ID", "draft-x")
    monkeypatch.setenv("COMPACT_MODEL_ID", "compact-x")
    monkeypatch.setenv("LOCAL_DIFFUSION_MODEL", "diff-x")
    try:
        reloaded = importlib.reload(lm)
        assert reloaded.LLM_OLLAMA_MODEL == "llm-x"
        assert reloaded.LOCAL_TEXT_MODEL == "text-x"
        assert reloaded.DRAFT_TEXT_MODEL == "draft-x"
        assert reloaded.COMPACT_REASONING_MODEL == "compact-x"
        assert reloaded.LOCAL_DIFFUSION_MODEL_ID == "diff-x"
    finally:
        # Restore the module to clean defaults so the reload does not pollute
        # other tests' import of these module-level constants (order-dependent).
        monkeypatch.undo()
        importlib.reload(lm)
