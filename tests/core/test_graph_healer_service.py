import unittest
from unittest.mock import MagicMock

from core.domain.services.graph_healer_service import GraphHealerService
from core.ports.repository_port import RepositoryPort


def _repository():
    """Mock CONTRAINT au port : tout nom absent de `RepositoryPort` lève
    `AttributeError`.

    C'est précisément ce qui manquait. L'ancien test faisait
    `mock_repo.get_media_by_id.return_value = …` sur un `MagicMock` nu — un nom
    qui n'existe sur aucune classe du dépôt. Le mock l'acceptait, le test
    passait, et `heal_node` était cassé à 100 % en production.
    """
    return MagicMock(spec=RepositoryPort)


class TestGraphHealerService(unittest.TestCase):
    def test_heal_node_looks_the_media_up_by_type_and_id(self):
        """La clé d'un média est (type, external_id) — `unique_together` côté
        SQL, et `MERGE (m:Media {id, type})` côté graphe. Un id seul ne désigne
        rien : les ids AniList repartent de zéro pour chaque type."""
        repository = _repository()
        repository.get_media_item.return_value = {
            "id": "42",
            "title": "Title",
            "description": "Court",
            "media_type": "Anime",
        }
        neo4j = MagicMock()
        service = GraphHealerService(
            neo4j_manager=neo4j,
            construction_service=MagicMock(),
            repository=repository,
            inference_engine=MagicMock(),
        )

        service.heal_node("42", "Anime")

        repository.get_media_item.assert_called_once_with("Anime", "42")
        neo4j.sync_media_to_graph.assert_called_once()

    def test_heal_node_stops_when_the_repository_has_no_such_media(self):
        repository = _repository()
        repository.get_media_item.return_value = None
        neo4j = MagicMock()
        service = GraphHealerService(
            neo4j_manager=neo4j,
            construction_service=MagicMock(),
            repository=repository,
            inference_engine=MagicMock(),
        )

        service.heal_node("inconnu", "Manga")

        neo4j.sync_media_to_graph.assert_not_called()

    def test_ensure_graph_integrity_heals_only_what_is_missing(self):
        """Le nœud absent est distingué sur (id, type), pas sur l'id seul :
        un `Manga 1` présent ne doit pas faire passer un `Anime 1` pour sain."""
        neo4j = MagicMock()
        neo4j.driver = True
        neo4j.execute_query.return_value = [{"id": "1", "type": "Manga"}]

        repository = _repository()
        repository.get_media_item.return_value = {
            "id": "1",
            "title": "Title",
            "description": "Court",
            "media_type": "Anime",
        }
        service = GraphHealerService(
            neo4j_manager=neo4j,
            construction_service=MagicMock(),
            repository=repository,
            inference_engine=MagicMock(),
        )

        service.ensure_graph_integrity([("1", "Manga"), ("1", "Anime")])

        neo4j.execute_query.assert_called_once()
        repository.get_media_item.assert_called_once_with("Anime", "1")

    def test_cleanup_resyncs_incomplete_nodes_with_their_type(self):
        """`check_and_fix_broken_relations` (action « cleanup » de la vue) était
        cassée elle aussi : elle appelait `heal_node(record["id"])`, donc le
        `get_media_by_id` inexistant. Le nœud à re-synchroniser étant déjà dans
        le graphe, son `type` est disponible — il suffit de le remonter."""
        neo4j = MagicMock()
        neo4j.driver = True
        neo4j.execute_query.side_effect = [
            [],  # prune orphan entities
            [],  # fix temporal contradictions
            [{"id": "7", "type": "Manga"}],  # nœuds sans relation de base
        ]
        repository = _repository()
        repository.get_media_item.return_value = {
            "id": "7",
            "title": "Title",
            "description": "Court",
            "media_type": "Manga",
        }
        service = GraphHealerService(
            neo4j_manager=neo4j,
            construction_service=MagicMock(),
            repository=repository,
            inference_engine=MagicMock(),
        )

        service.check_and_fix_broken_relations()

        repository.get_media_item.assert_called_once_with("Manga", "7")

    def test_audit_graph_quality_with_duplicates(self):
        mock_neo4j = MagicMock()
        mock_neo4j.driver = True
        mock_neo4j.execute_query.side_effect = [
            [{"count": 5}],
            [{"t1": "Seq", "y1": 2000, "t2": "Orig", "y2": 2010}],
            [{"count": 3}],
            [{"dup_count": 4}],
        ]

        service = GraphHealerService(
            neo4j_manager=mock_neo4j,
            construction_service=MagicMock(),
            repository=MagicMock(),
            inference_engine=MagicMock(),
        )

        res = service.audit_graph_quality()
        self.assertEqual(res["isolated_nodes"], 5)
        self.assertEqual(res["temporal_conflicts"], 1)
        self.assertEqual(res["orphan_entities"], 3)
        self.assertEqual(res["duplicate_entities"], 4)

    def test_merge_duplicate_entities_success(self):
        mock_neo4j = MagicMock()
        mock_neo4j.driver = True
        mock_neo4j.execute_query.side_effect = [
            [{"val": "Goku", "ids": [10, 11]}],
            [{"count": 1}],
        ]

        service = GraphHealerService(
            neo4j_manager=mock_neo4j,
            construction_service=MagicMock(),
            repository=MagicMock(),
            inference_engine=MagicMock(),
        )

        merged = service.merge_duplicate_entities()
        self.assertEqual(merged, 1)
        mock_neo4j.execute_query.assert_any_call(
            "\n        MATCH (n:Entity)\n        WITH n.name AS val, collect(n) AS nodes, count(*) AS count\n        WHERE count > 1 AND val IS NOT NULL\n        RETURN val, [node IN nodes | id(node)] AS ids\n        "
        )
