from unittest.mock import MagicMock

import pytest
from adapters.inference.fallback_adapter import FallbackInferenceAdapter
from core.domain.services.health_dashboard_service import HealthDashboardService
from django.core.cache import cache


@pytest.fixture(autouse=True)
def clean_cache():
    cache.clear()
    yield
    cache.clear()


def test_image_generation_failure_is_raised_not_sent_to_a_worker(mocker):
    """Le repli vers un « worker auto-hébergé » passait par Cloud Tasks, qui
    n'a jamais tourné en prod (retiré le 2026-09-24) : une panne remonte."""
    from core.domain.exceptions import InferenceError

    fallback_adapter = FallbackInferenceAdapter(adapters=[], obs_service=None)
    mocker.patch.object(
        fallback_adapter, "_fallback_call", side_effect=InferenceError("brain OOM")
    )
    enqueue = mocker.patch("animetix.tasks_client.enqueue_task")
    with pytest.raises(InferenceError, match="brain OOM"):
        fallback_adapter.generate_image("test prompt", style="Anime")
    enqueue.assert_not_called()


def test_an_empty_image_is_an_error(mocker):
    from core.domain.exceptions import InferenceError

    fallback_adapter = FallbackInferenceAdapter(adapters=[], obs_service=None)
    mocker.patch.object(fallback_adapter, "_fallback_call", return_value="")
    with pytest.raises(InferenceError):
        fallback_adapter.generate_image("test prompt")


def test_budget_exceeded_refuses_instead_of_queueing(mocker):
    from core.domain.exceptions import InferenceError

    cache.set("paid_api_budget_exceeded", True)
    fallback_adapter = FallbackInferenceAdapter(adapters=[], obs_service=None)
    call = mocker.patch.object(fallback_adapter, "_fallback_call")
    enqueue = mocker.patch("animetix.tasks_client.enqueue_task")
    with pytest.raises(InferenceError, match="Budget"):
        fallback_adapter.generate_image("test prompt")
    call.assert_not_called()
    enqueue.assert_not_called()


def test_a_working_engine_image_is_returned(mocker):
    fallback_adapter = FallbackInferenceAdapter(adapters=[], obs_service=None)
    mocker.patch.object(
        fallback_adapter, "_fallback_call", return_value="data:image/jpeg;base64,ok"
    )
    assert fallback_adapter.generate_image("p") == "data:image/jpeg;base64,ok"


def test_health_dashboard_service_with_worker():
    # Setup cache
    cache.set("self_hosted_image_worker:status", "active")
    cache.set("self_hosted_image_worker:queue_length", 3)
    cache.set("self_hosted_image_worker:active_task", "generer un robot")
    cache.set("paid_api_budget_exceeded", True)

    from adapters.infrastructure.django_cache_adapter import DjangoCacheAdapter

    usage_port = MagicMock()
    usage_port.get_total_cost.return_value = 100.0

    health_service = HealthDashboardService(
        usage_port=usage_port, cache_port=DjangoCacheAdapter()
    )

    # Mock sub-checks to avoid database/external calls in simple unit test
    health_service._check_gpu_cluster = MagicMock(
        return_value={"status": "online", "type": "gpu"}
    )
    health_service._check_inference_engine = MagicMock(
        return_value={"status": "online", "type": "inference"}
    )
    health_service._check_graph_database = MagicMock(
        return_value={"status": "online", "type": "graph_db"}
    )

    health_data = health_service.get_cluster_health()

    # Verify that the worker node is present and has the correct fields
    worker_nodes = [n for n in health_data["nodes"] if n["type"] == "worker"]
    assert len(worker_nodes) == 1
    worker_node = worker_nodes[0]

    assert worker_node["id"] == "self-hosted-image-worker"
    assert worker_node["status"] == "online"
    assert worker_node["details"]["worker_status"] == "active"
    assert worker_node["details"]["queue_length"] == 3
    assert worker_node["details"]["active_task"] == "generer un robot"
    assert worker_node["details"]["fallback_mode"] == "active"
