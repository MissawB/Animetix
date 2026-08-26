"""Aucun générateur de texte ne doit encore composer le brain.

Le brain n'embarque plus Ollama depuis l'extraction du 2026-08-26. Un pipeline
resté sur BRAIN_API_URL échouerait à chaque exécution -- et ces pipelines
tournent en job nocturne, là où une panne est avalée par les logs.
"""

import pathlib
import re

ROOT = pathlib.Path(__file__).resolve().parents[2]

TEXT_GENERATING_MODULES = [
    "backend/pipeline/characters/extract_akinetix_attributes.py",
    "backend/pipeline/characters/refine_characters.py",
    "backend/pipeline/data_intelligence.py",
    "backend/pipeline/evaluation/eval_ragas.py",
    "backend/pipeline/evaluation/compare_models_wandb.py",
    "backend/pipeline/mlops/evaluation_metrics.py",
    # Septième appelant, oublié de la première passe (revue finale,
    # 2026-08-26) : `monitor_inference_health` POST /generate et tourne dans le
    # workflow HORAIRE (`pipeline_tasks.py`). Laissé sur le brain, c'était un
    # 503 permanent ET ~24 réveils de GPU par jour pour une sonde qui ne peut
    # plus réussir.
    "backend/pipeline/mlops/rlhf_pipeline.py",
]


def test_no_text_pipeline_still_reads_brain_api_url():
    offenders = [
        path
        for path in TEXT_GENERATING_MODULES
        if "BRAIN_API_URL" in (ROOT / path).read_text(encoding="utf-8")
    ]
    assert not offenders, (
        f"{offenders} composent encore le brain, qui n'a plus de serveur de "
        "modèles. Chaque génération échouerait, en job nocturne, en silence."
    )


def test_they_read_llm_api_url_instead():
    for path in TEXT_GENERATING_MODULES:
        text = (ROOT / path).read_text(encoding="utf-8")
        assert re.search(
            r'getenv\(\s*"LLM_API_URL"', text
        ), f"{path} ne lit pas LLM_API_URL"


def test_they_authenticate_with_llm_api_key():
    """Revue 1 (2026-08-26) : le serveur LLM valide désormais contre
    LLM_API_KEY (voir brain_service.py). Un pipeline resté sur BRAIN_API_KEY
    seul enverrait un en-tête X-API-Key que le serveur rejette -- 401 à
    chaque exécution nocturne. Le repli sur BRAIN_API_KEY reste légitime
    (voir test_no_text_pipeline_still_reads_brain_api_url, qui ne porte que
    sur l'URL) : seule l'ABSENCE de LLM_API_KEY est une faute ici."""
    offenders = [
        path
        for path in TEXT_GENERATING_MODULES
        if not re.search(
            r'getenv\(\s*"LLM_API_KEY"', (ROOT / path).read_text(encoding="utf-8")
        )
    ]
    assert not offenders, (
        f"{offenders} n'authentifient pas avec LLM_API_KEY : le serveur LLM "
        "les rejettera en 401 tant que seul BRAIN_API_KEY est lu."
    )


def test_vision_consumers_are_left_alone():
    """PipelineSyncAdapter et workflows_client parlent au brain pour la synchro et
    la vision, qui y restent. Les repointer casserait la vision."""
    for path in (
        "backend/adapters/persistence/pipeline_sync_adapter.py",
        "backend/adapters/inference/workflows_client.py",
    ):
        text = (ROOT / path).read_text(encoding="utf-8")
        assert "LLM_API_URL" not in text
