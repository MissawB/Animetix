"""La synchronisation du graphe doit pouvoir tourner SEULE, et se taire jamais.

Troisieme des trois fautes qui laissaient le graphe Neo4j vide (les deux autres
sont fermees par `test_neo4j_sync_sources.py`) : `run_sync_type_to_graph` etait
l'**etape 8** du workflow d'ingestion, la derniere. Or ce workflow n'a jamais
depasse le raffinement des personnages avant son delai d'une heure, et il est
en pause depuis le 2026-09-07 pour son cout GPU. L'etape n'etait donc jamais
atteinte, et ne le serait pas davantage en rebranchant le job.

D'ou une commande dediee. Deux exigences, tirees de ce que cette session a
mesure ailleurs :

- **elle ne doit pas rendre un succes sans avoir rien fait.** C'est le mode
  d'echec que ce depot paie en boucle : « Neo4j Sync Complete » sur zero noeud,
  « 7 communautes en cache » pour sept fausses, « moteur RL » pour du CPU.
- **une base injoignable doit etre bruyante.** `Neo4jManager.driver` est
  paresseuse et rend `None` en silence apres un `logger.warning` : sur 7 jours
  de logs de prod, zero erreur Neo4j alors que 46 fichiers en dependent, et
  l'instance Aura n'existe meme plus.
"""

from unittest.mock import MagicMock, patch

import pytest
from django.core.management import call_command
from django.core.management.base import CommandError


def test_the_ingestion_workflow_no_longer_owns_the_graph_sync():
    """Tant qu'elle vit en etape 8, la synchro reste derriere quatre heures de
    raffinement LLM qui n'aboutissent pas."""
    import inspect

    from animetix.tasks import pipeline_tasks

    corps = inspect.getsource(pipeline_tasks.run_daily_ingestion_workflow)

    # On cherche un APPEL, pas la chaine : le commentaire laisse en place cite
    # `neo4j_sync` pour expliquer le retrait, et un simple `not in` sur le nom
    # rendrait ce test rouge pour une raison qui n'en est pas une.
    assert "neo4j_sync.run_sync_type_to_graph" not in corps, (
        "la synchronisation du graphe ne doit plus dependre du workflow "
        "d'ingestion : elle n'y a jamais ete atteinte"
    )


@pytest.mark.django_db
def test_the_command_refuses_to_report_success_on_an_unreachable_graph():
    """Une base injoignable doit ARRETER la commande, pas la laisser verte.

    Sans cela, la commande reproduirait exactement le defaut qu'elle remplace.
    """
    manager = MagicMock()
    manager.driver = None  # ce que rend le gestionnaire quand la connexion echoue

    with patch("pipeline.neo4j_client.neo4j_manager", manager):
        with pytest.raises(CommandError, match="injoignable"):
            call_command("sync_graph")


@pytest.mark.django_db
def test_the_command_syncs_every_media_type_and_reports_its_counts():
    manager = MagicMock()
    manager.driver = object()  # connexion vivante

    with (
        patch("pipeline.neo4j_client.neo4j_manager", manager),
        patch("pipeline.neo4j_sync.run_sync_type_to_graph", return_value=3) as sync,
    ):
        call_command("sync_graph")

    types_synchronises = [c.args[0] for c in sync.call_args_list]
    assert types_synchronises == ["Anime", "Manga", "Character", "Game"]


@pytest.mark.django_db
def test_a_total_of_zero_node_is_an_error_not_a_success():
    """« Neo4j Sync Complete » sur zero noeud est precisement ce qui a masque le
    probleme pendant des mois."""
    manager = MagicMock()
    manager.driver = object()

    with (
        patch("pipeline.neo4j_client.neo4j_manager", manager),
        patch("pipeline.neo4j_sync.run_sync_type_to_graph", return_value=0),
    ):
        with pytest.raises(CommandError, match="aucun noeud"):
            call_command("sync_graph")


# --- La carte du monde se regenere la ou le graphe change ---------------------
#
# Decision du 2026-09-12 : plus de regeneration planifiee (elle reveillait le
# brain L4 pour reproduire la meme carte). Le graphe ne change qu'ici, donc la
# carte se refait ici, apres un sync reussi -- et seulement apres un succes.


@pytest.mark.django_db
def test_a_successful_sync_regenerates_the_world_map_afterwards():
    manager = MagicMock()
    manager.driver = object()
    order = []

    def fake_sync(media_type, *a, **k):
        order.append(f"sync:{media_type}")
        return 3

    def fake_call(name, *a, **k):
        order.append(name)

    with (
        patch("pipeline.neo4j_client.neo4j_manager", manager),
        patch("pipeline.neo4j_sync.run_sync_type_to_graph", side_effect=fake_sync),
        patch(
            "animetix.management.commands.sync_graph.call_command",
            side_effect=fake_call,
        ),
    ):
        call_command("sync_graph")

    assert order[-1] == "generate_world_map"
    assert order[:-1] == [f"sync:{t}" for t in ("Anime", "Manga", "Character", "Game")]


@pytest.mark.django_db
def test_a_failed_sync_does_not_touch_the_world_map():
    manager = MagicMock()
    manager.driver = object()

    with (
        patch("pipeline.neo4j_client.neo4j_manager", manager),
        patch("pipeline.neo4j_sync.run_sync_type_to_graph", return_value=0),
        patch("animetix.management.commands.sync_graph.call_command") as call,
    ):
        with pytest.raises(CommandError):
            call_command("sync_graph")

    call.assert_not_called()


@pytest.mark.django_db
def test_the_command_creates_the_title_indexes_before_syncing():
    """Le lien Character -> Media se fait par titre : sans index, 35 292
    balayages de 7 223 Media. L'index doit exister avant le premier sync."""
    manager = MagicMock()
    manager.driver = object()
    order = []
    manager.ensure_indexes.side_effect = lambda: order.append("indexes")

    with (
        patch("pipeline.neo4j_client.neo4j_manager", manager),
        patch(
            "pipeline.neo4j_sync.run_sync_type_to_graph",
            side_effect=lambda t, *a, **k: order.append(t) or 3,
        ),
        patch("animetix.management.commands.sync_graph.call_command"),
    ):
        call_command("sync_graph")

    assert order[0] == "indexes"
