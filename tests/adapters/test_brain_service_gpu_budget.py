"""Un bail refusé est un 503 `gpu_budget`, pas un 500 anonyme.

`GpuBudgetError` hérite d'`InferenceError` : sans branche dédiée,
`handle_brain_errors` le confondrait avec une panne interne, et le web ne
saurait pas que la capacité reviendra (le GPU est juste occupé ou trop petit).
"""

import os

import pytest
from fastapi.testclient import TestClient

# Même préambule que test_brain_service.py : le module quitte à l'import sans
# clé non-dev, et lit SERVES_TEXT une seule fois.
os.environ.setdefault("BRAIN_API_KEY", "secure-test-key-brain-api")
os.environ.setdefault("SERVES_TEXT", "1")

from adapters.inference import brain_service  # noqa: E402
from adapters.inference.gpu_budget import GpuBudgetError  # noqa: E402

VALID_KEY = os.environ["BRAIN_API_KEY"]


@pytest.fixture
def client():
    brain_service.app.dependency_overrides[brain_service.verify_api_key] = (
        lambda: VALID_KEY
    )
    c = TestClient(brain_service.app)
    yield c
    brain_service.app.dependency_overrides.clear()


def _refuse(*_args, **_kwargs):
    raise GpuBudgetError("depth : plus rien à évincer")


def test_a_budget_error_becomes_a_503_naming_the_capability(client, monkeypatch):
    monkeypatch.setattr(brain_service.brain_engine, "estimate_depth", _refuse)
    r = client.post("/vision/depth", json={"image": "AA=="})
    assert r.status_code == 503
    assert r.json()["detail"] == {
        "error": "gpu_budget",
        "message": "depth : plus rien à évincer",
    }


def test_any_other_failure_is_still_a_500(client, monkeypatch):
    def _boom(*_args, **_kwargs):
        raise RuntimeError("CUDA out of memory")

    monkeypatch.setattr(brain_service.brain_engine, "estimate_depth", _boom)
    r = client.post("/vision/depth", json={"image": "AA=="})
    assert r.status_code == 500


class _FakeBudget:
    journal = [{"t": 1.0, "event": "load", "capability": "vlm", "free_mb": 7028}]

    def residents(self):
        return ["llm", "vlm"]

    def held_mb(self):
        return {"llm": 17_700, "vlm": 5_700}

    def ollama_mb(self):
        return 18_600  # le garde-fou chargé à côté du 27B : mesuré, pas la table

    def orphan_mb(self):
        return 0

    def _mem_free(self):
        return 7_028


def test_the_brain_exposes_its_lease_residents_and_journal(client, monkeypatch):
    """Les logs du brain ne portent pas les INFO du bail : la route est le seul
    endroit où lire les coûts réels par modèle sur le L4."""
    monkeypatch.setattr(brain_service.brain_engine, "gpu_budget", _FakeBudget())
    r = client.get("/gpu-budget")
    assert r.status_code == 200
    assert r.json() == {
        "residents": ["llm", "vlm"],
        "held_mb": {"llm": 17_700, "vlm": 5_700},
        "ollama_mb": 18_600,
        "free_mb": 7_028,
        "orphan_mb": 0,
        "journal": [{"t": 1.0, "event": "load", "capability": "vlm", "free_mb": 7028}],
    }


def test_the_lease_route_needs_the_api_key():
    r = TestClient(brain_service.app).get("/gpu-budget")
    assert r.status_code in (401, 403)
