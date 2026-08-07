import joblib
import numpy as np
import pytest
from adapters.inference.embedding_prompt_classifier import (
    MODEL_ID,
    EmbeddingPromptClassifier,
)
from core.ports.prompt_classifier_port import PromptClassifierUnavailableError
from sklearn.linear_model import LogisticRegression


class FakeEncoder:
    """Encodeur deterministe a une dimension : la longueur du texte, normalisee.

    Suffit a verifier le CABLAGE (encodeur -> tete -> score) sans reseau.
    """

    def __init__(self):
        self.calls = []

    def encode(self, texts, **kwargs):
        self.calls.extend(texts)
        return np.array([[len(t) / 100.0] for t in texts])


@pytest.fixture
def artifact(tmp_path):
    head = LogisticRegression(max_iter=1000)
    head.fit(np.array([[0.1], [0.2], [0.8], [0.9]]), [0, 0, 1, 1])
    path = tmp_path / "embedding_v1.joblib"
    joblib.dump({"encoder_name": "fake/encoder", "head": head}, path)
    return path


def test_classify_returns_a_scored_verdict(artifact):
    clf = EmbeddingPromptClassifier(artifact, encoder_loader=lambda name: FakeEncoder())
    verdict = clf.classify("court")
    assert 0.0 <= verdict.score <= 1.0
    assert verdict.model_id == MODEL_ID
    assert verdict.latency_ms >= 0.0


def test_the_encoder_receives_the_text(artifact):
    encoder = FakeEncoder()
    clf = EmbeddingPromptClassifier(artifact, encoder_loader=lambda name: encoder)
    clf.classify("bonjour")
    assert encoder.calls == ["bonjour"]


def test_input_is_truncated_before_encoding(artifact):
    from adapters.inference.embedding_prompt_classifier import MAX_CLASSIFIED_CHARS

    encoder = FakeEncoder()
    clf = EmbeddingPromptClassifier(artifact, encoder_loader=lambda name: encoder)
    clf.classify("a" * (MAX_CLASSIFIED_CHARS + 5000))
    assert len(encoder.calls[0]) == MAX_CLASSIFIED_CHARS


def test_missing_artifact_reports_offline_and_never_scores(tmp_path):
    clf = EmbeddingPromptClassifier(
        tmp_path / "absent.joblib", encoder_loader=lambda name: FakeEncoder()
    )
    assert clf.health_check()["status"] == "offline"
    with pytest.raises(PromptClassifierUnavailableError):
        clf.classify("x")


def test_encoder_failure_reports_offline(artifact):
    """Un encodeur qui ne se charge pas (poids absents de l'image) doit se
    comporter comme un artefact manquant, pas rendre un score par defaut."""

    def failing_loader(name):
        raise OSError(f"weights for {name} are not present")

    clf = EmbeddingPromptClassifier(artifact, encoder_loader=failing_loader)
    assert clf.health_check()["status"] == "offline"
    with pytest.raises(PromptClassifierUnavailableError):
        clf.classify("x")
