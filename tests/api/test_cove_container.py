"""Le provider `cove_oracle_service` reçoit LE port graphe du container —
identité, pas `hasattr`. Jusqu'au 2026-09-17 il n'en recevait aucun : le
service savait s'en passer (`_gather_graph_context` rend `("", False)`),
donc rien ne rougissait, et `context_found` était faux pour toujours."""

from animetix.containers import get_container


def test_cove_oracle_service_is_wired_to_the_shared_ports():
    c = get_container()
    svc = c.core.cove_oracle_service()
    assert svc.inference_engine is c.inference.inference_engine()
    assert svc.prompt_manager is c.infrastructure.prompt_manager()
    assert svc.neo4j_manager is c.persistence.graph_persistence_port()
