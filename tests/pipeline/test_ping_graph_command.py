"""`ping_graph` : une requete triviale pour qu'Aura Free ne s'endorme pas.

Constate le 2026-09-17 : l'instance Aura Free `1b51eeb1`, sans requete depuis
le 13, s'est mise en pause (DNS muet, `sync_graph` en CommandError). Aura Free
se met en pause apres 3 jours sans requete et supprime apres 30 jours de pause.
Decision utilisateur : un ping leger toutes les 48 h, zero GPU.

Le ping doit etre HONNETE : une base injoignable est un echec visible
(Cloud Run le compte), jamais un vert pour rien -- le meme garde que
`sync_graph`. Et il ne doit executer qu'UNE requete : ce n'est pas une
synchro, c'est un battement de coeur.
"""

from unittest.mock import MagicMock, patch

import pytest
from django.core.management import call_command
from django.core.management.base import CommandError


def test_a_reachable_graph_gets_exactly_one_trivial_query():
    manager = MagicMock()
    manager.driver = object()
    manager.execute_query.return_value = [{"ok": 1}]

    with patch("pipeline.neo4j_client.neo4j_manager", manager):
        call_command("ping_graph")

    assert manager.execute_query.call_count == 1
    query = manager.execute_query.call_args.args[0]
    assert "RETURN 1" in query
    assert "MATCH" not in query.upper(), "un battement de coeur ne lit pas le graphe"


def test_an_unreachable_graph_is_a_visible_failure():
    manager = MagicMock()
    manager.driver = None

    with patch("pipeline.neo4j_client.neo4j_manager", manager):
        with pytest.raises(CommandError, match="injoignable"):
            call_command("ping_graph")


def test_a_query_that_blows_up_is_a_visible_failure_too():
    manager = MagicMock()
    manager.driver = object()
    manager.execute_query.side_effect = RuntimeError("session expired")

    with patch("pipeline.neo4j_client.neo4j_manager", manager):
        with pytest.raises(CommandError, match="session expired"):
            call_command("ping_graph")
