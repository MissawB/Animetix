from unittest.mock import MagicMock

import pytest
from core.domain.entities.ai_schemas import (
    InferenceMetadata,
    InferenceResponse,
    ModelDiagnostics,
    XaiReport,
)
from core.domain.services.xai_service import XaiCollector, XaiDiagnosticService


@pytest.fixture
def mock_inference_engine():
    return MagicMock()


@pytest.fixture
def xai_service(mock_inference_engine):
    return XaiDiagnosticService(mock_inference_engine)


def test_generate_advanced_report(xai_service, mock_inference_engine):
    # Setup
    query = "Qui est Naruto ?"
    response_text = "Naruto est un ninja de Konoha."

    # Mocking native logprobs
    from core.domain.entities.ai_schemas import TokenLogProb  # noqa: E402

    logprobs_data = [
        TokenLogProb(token="Naruto", logprob=-0.1, top_logprobs=[{"Naruto": -0.1}]),
        TokenLogProb(token=" ninja", logprob=-0.5, top_logprobs=[{" ninja": -0.5}]),
        TokenLogProb(token=" de", logprob=-0.01, top_logprobs=[{" de": -0.01}]),
    ]

    response = InferenceResponse(
        text=response_text, metadata=InferenceMetadata(logprobs=logprobs_data)
    )

    collector = XaiCollector()
    collector.log_intent("information_retrieval")
    collector.log_retrieval(
        [
            {"id": "doc1", "title": "Naruto Uzumaki", "score": 0.9},
            {"id": "doc2", "title": "Konoha", "score": 0.6},
        ]
    )
    collector.log_agent_thought("RAG_Expert", "Searching for Naruto's origin.")

    # Execution
    report = xai_service.generate_advanced_report(query, response, collector)

    # Verifications
    assert isinstance(report, XaiReport)
    assert report.query_intent == "information_retrieval"
    assert len(report.retrieval_attribution) == 2
    assert report.retrieval_attribution[0].document_id == "doc1"
    assert report.retrieval_attribution[0].contribution_weight > 0

    assert isinstance(report.internal_diagnostics, ModelDiagnostics)
    # Expected tokens based on sorting logprobs ascending
    assert report.internal_diagnostics.top_influential_tokens == [
        " ninja",
        "Naruto",
        " de",
    ]

    # Verify uncertainty calculation from logprobs
    assert report.uncertainty["method"] == "real_logprobs"
    assert report.uncertainty["confidence_score"] > 0
    assert len(report.internal_diagnostics.logit_lens_trajectory) == 0

    assert report.final_confidence > 0
    assert len(report.agent_trace) == 1
    assert report.agent_trace[0]["agent"] == "RAG_Expert"


def test_advanced_report_accepts_integer_document_ids(xai_service):
    """Vu en prod le 2026-09-20 (journal web, fin de chaque flux Expert Nexus) :
    « 1 validation error for DocumentAttribution — document_id: Input should be
    a valid string, input_value=5114 ». Les documents rapportés par la recherche
    portent l'id entier de la base ; le rapport XAI levait, était avalé par
    l'orchestrateur, et n'arrivait jamais au panneau."""
    response = InferenceResponse(text="Monster est un manga de Naoki Urasawa.")
    collector = XaiCollector()
    collector.log_intent("information_retrieval")
    collector.log_retrieval([{"id": 5114, "title": "Monster", "score": 0.8}])

    report = xai_service.generate_advanced_report("Monster ?", response, collector)

    assert report.retrieval_attribution[0].document_id == "5114"
