"""Le provider `sketchix_scoring_service` reçoit LE moteur d'inférence et LE
vector store du container — identité, pas `hasattr` (un MagicMock a tout)."""

from animetix.containers import get_container


def test_sketchix_scoring_service_is_wired_to_the_shared_ports():
    c = get_container()
    svc = c.core.sketchix_scoring_service()
    assert svc.inference_engine is c.inference.inference_engine()
    assert svc.vector_store is c.persistence.vector_store()
