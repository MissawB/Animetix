import logging
from typing import Any, Dict, List, Tuple

from ...ports.inference_port import InferencePort

logger = logging.getLogger("animetix.graph.healer")


class GraphHealerService:
    """
    Service de domaine gérant l'auto-guérison et la construction résiliente du Knowledge Graph.
    Il surveille les lacunes dans Neo4j et déclenche des extractions IA si nécessaire.
    """

    def __init__(
        self,
        neo4j_manager,
        construction_service,
        repository,
        inference_engine: InferencePort,
    ):
        self.neo4j = neo4j_manager
        self.construction_service = construction_service
        self.repository = repository
        self.inference_engine = inference_engine

    def ensure_graph_integrity(self, media_refs: List[Tuple[str, str]]):
        """
        Vérifie si les nœuds et relations pour ces médias existent dans Neo4j.
        Sinon, déclenche une reconstruction partielle.

        `media_refs` est une liste de couples `(external_id, media_type)`. Un id
        seul ne désigne aucun média : la clé est `(external_id, media_type)`
        côté SQL (`unique_together`) comme côté graphe
        (`MERGE (m:Media {id, type})`), et les identifiants AniList repartent de
        zéro pour chaque type — un « Anime 1 » et un « Manga 1 » coexistent.
        """
        if not self.neo4j or not self.neo4j.driver:
            logger.warning("⚠️ Self-Healing skipped: Neo4j not available.")
            return

        missing = self._identify_missing_nodes(media_refs)
        if not missing:
            return

        logger.info(
            f"🕸️ Self-Healing: {len(missing)} nodes missing in KG. Healing starts..."
        )
        for media_id, media_type in missing:
            try:
                self.heal_node(media_id, media_type)
            except Exception as e:
                logger.error(f"❌ Failed to heal node {media_type}/{media_id}: {e}")

    def heal_node(self, media_id: str, media_type: str):
        """Reconstruit un nœud spécifique et ses relations via extraction IA.

        `media_type` est obligatoire : le port ne sait retrouver un média que
        par `(media_type, external_id)`. Cette méthode appelait autrefois un
        `repository.get_media_by_id(media_id)` qui n'existait sur aucune classe
        du dépôt — tout appel levait un `AttributeError`.
        """
        # 1. Get source of truth from SQL/pgvector
        media_data = self.repository.get_media_item(media_type, media_id)
        if not media_data:
            logger.error(
                f"Cannot heal {media_type}/{media_id}: No data found in repository."
            )
            return

        # 2. Extract base relations (Sync from metadata)
        self.neo4j.sync_media_to_graph(
            media_data, media_data.get("media_type", "Anime")
        )

        # 3. Extract complex relations via IA (if description is long enough)
        if len(media_data.get("description", "")) > 50:
            extracted = self.construction_service.extract_entities_and_relations(
                title=media_data["title"],
                description=media_data["description"],
                media_type=media_data.get("media_type", "Anime"),
            )
            self.neo4j.sync_ai_extracted_graph(media_id, extracted)
            logger.info(f"✅ Healed {media_id} with IA extraction.")

    def _identify_missing_nodes(
        self, media_refs: List[Tuple[str, str]]
    ) -> List[Tuple[str, str]]:
        """Retourne les couples `(external_id, media_type)` absents de Neo4j.

        La comparaison porte sur le couple, pas sur l'id seul : sinon un
        `Manga 1` présent ferait passer un `Anime 1` absent pour sain.
        """
        query = "MATCH (m:Media) WHERE m.id IN $ids RETURN m.id AS id, m.type AS type"
        existing = self.neo4j.execute_query(
            query, {"ids": [str(media_id) for media_id, _ in media_refs]}
        )
        present = {(str(row["id"]), row["type"]) for row in existing}
        return [
            (media_id, media_type)
            for media_id, media_type in media_refs
            if (str(media_id), media_type) not in present
        ]

    def audit_graph_quality(self) -> Dict[str, Any]:
        """Effectue un diagnostic complet de l'état du Knowledge Graph."""
        if not self.neo4j or not self.neo4j.driver:
            return {"status": "error", "message": "Neo4j unavailable"}

        # 1. Compte des nœuds isolés
        query_isolated = "MATCH (n) WHERE NOT (n)--() RETURN count(n) as count"
        isolated_count = self.neo4j.execute_query(query_isolated)[0]["count"]

        # 2. Détection de conflits temporels (ex: suite sortie avant l'original)
        query_time_conflict = """
        MATCH (m1:Media)-[r:AI_RELATION {type: 'SEQUEL_OF'}]->(m2:Media)
        WHERE m1.year < m2.year
        RETURN m1.title as t1, m1.year as y1, m2.title as t2, m2.year as y2
        """
        conflicts = self.neo4j.execute_query(query_time_conflict)

        # 3. Nœuds sans lien avec une œuvre (Entities orphelines)
        query_orphans = "MATCH (e:Entity) WHERE NOT (e)<-[:FEATURES]-(:Media) RETURN count(e) as count"
        orphan_entities = self.neo4j.execute_query(query_orphans)[0]["count"]

        # 4. Compte des Entités dupliquées (partageant le même nom)
        query_dup_entities = """
        MATCH (e:Entity)
        WITH e.name AS name, count(*) AS count
        WHERE count > 1 AND name IS NOT NULL
        RETURN sum(count - 1) as dup_count
        """
        res_dup = self.neo4j.execute_query(query_dup_entities)
        duplicate_entities = (
            res_dup[0]["dup_count"]
            if res_dup and res_dup[0]["dup_count"] is not None
            else 0
        )

        return {
            "status": "success",
            "isolated_nodes": isolated_count,
            "temporal_conflicts": len(conflicts),
            "orphan_entities": orphan_entities,
            "duplicate_entities": duplicate_entities,
            "details": conflicts[:5],
        }

    def check_and_fix_broken_relations(self):
        """Identifie les nœuds isolés ou mal typés et tente de les réparer ou de les supprimer."""
        if not self.neo4j or not self.neo4j.driver:
            return

        logger.info("🧹 Starting Graph Cleanup cycle...")

        # 1. Supprimer les entités IA orphelines (bruit d'extraction)
        prune_query = "MATCH (e:Entity) WHERE NOT (e)<-[:FEATURES]-(:Media) DELETE e"
        self.neo4j.execute_query(prune_query)
        logger.info("✅ Orphan entities pruned.")

        # 2. Supprimer les relations temporelles incohérentes
        fix_time_query = """
        MATCH (m1:Media)-[r:AI_RELATION {type: 'SEQUEL_OF'}]->(m2:Media)
        WHERE m1.year < m2.year
        DELETE r
        """
        self.neo4j.execute_query(fix_time_query)
        logger.info("✅ Temporal contradictions resolved.")

        # 3. Réparer les nœuds Media sans relations de base (re-sync)
        # `m.type` est remonté avec l'id : `heal_node` en a besoin, et ces
        # nœuds-là sont déjà dans le graphe, donc leur type y est.
        query_no_base = "MATCH (m:Media) WHERE NOT (m)-[:PRODUCED_BY|HAS_THEME]->() RETURN m.id as id, m.type as type LIMIT 20"
        to_resync = self.neo4j.execute_query(query_no_base)

        for record in to_resync:
            self.heal_node(record["id"], record["type"])

        logger.info(f"✅ Re-synced {len(to_resync)} incomplete media nodes.")

    def merge_duplicate_entities(
        self, label: str = "Entity", property_name: str = "name"
    ) -> int:
        """Recherche et fusionne les entités en doublon partageant la même propriété name/title."""
        if not self.neo4j or not self.neo4j.driver:
            return 0

        find_query = f"""
        MATCH (n:{label})
        WITH n.{property_name} AS val, collect(n) AS nodes, count(*) AS count
        WHERE count > 1 AND val IS NOT NULL
        RETURN val, [node IN nodes | id(node)] AS ids
        """
        duplicates = self.neo4j.execute_query(find_query)

        merged_count = 0
        for dup in duplicates:
            merge_query = f"""
            MATCH (n:{label}) WHERE id(n) IN $ids
            WITH collect(n) AS nodes
            CALL apoc.refactor.mergeNodes(nodes, {{properties: 'combine', mergeRels: true}})
            YIELD node
            RETURN count(node) as count
            """
            self.neo4j.execute_query(merge_query, {"ids": dup["ids"]})
            merged_count += len(dup["ids"]) - 1

        return merged_count
