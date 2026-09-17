"""Synchronise les catalogues versionnés vers le graphe Neo4j.

Existe parce que cette synchronisation était l'**étape 8** du workflow
d'ingestion, la dernière — et que ce workflow n'a jamais dépassé le raffinement
des personnages avant son délai d'une heure. Elle n'était donc jamais atteinte,
et le graphe est resté vide depuis toujours. Le job d'ingestion est de surcroît
en pause depuis le 2026-09-07 pour son coût GPU : la rebrancher n'aurait rien
changé.

Deux garde-fous, tirés de ce que ce dépôt paie en boucle — **un vert qui ne
mesure rien** :

- une base injoignable ARRÊTE la commande. `Neo4jManager.driver` est une
  propriété paresseuse qui journalise un `warning` et rend `None` : sur 7 jours
  de logs de production, zéro erreur Neo4j alors que 46 fichiers en dépendent,
  et l'instance Aura n'existait même plus.
- un total de zéro nœud est une **erreur**. L'ancien code journalisait
  « ✅ Neo4j Sync Complete » quel que soit le nombre de nœuds écrits.
"""

import logging

from django.core.management import call_command
from django.core.management.base import BaseCommand, CommandError

logger = logging.getLogger("animetix.graph.sync")

MEDIA_TYPES = ("Anime", "Manga", "Character", "Game")


class Command(BaseCommand):
    help = "Synchronise les catalogues (anime, manga, personnages, jeux) vers Neo4j."

    def handle(self, *args, **options):
        # Import tardif : ces modules touchent le pilote Neo4j, et les charger à
        # l'import de la commande ferait payer la connexion à tout `manage.py`.
        from pipeline import neo4j_client, neo4j_sync

        if neo4j_client.neo4j_manager.driver is None:
            raise CommandError(
                "Graphe Neo4j injoignable : le pilote n'a pas pu s'ouvrir. "
                "Vérifier NEO4J_URI / NEO4J_USER / NEO4J_PASSWORD, et que "
                "l'instance existe encore — une instance Aura gratuite est "
                "supprimée après une inactivité prolongée, ce qui est "
                "précisément ce qui est arrivé (constaté le 2026-09-08 : "
                "l'hôte ne résout même plus en DNS)."
            )

        # Index sur les titres AVANT les personnages : leur lien à l'œuvre se
        # fait par titre (35 292 recherches).
        neo4j_client.neo4j_manager.ensure_indexes()

        total = 0
        for media_type in MEDIA_TYPES:
            written = neo4j_sync.run_sync_type_to_graph(media_type)
            total += written
            self.stdout.write(f"{media_type} : {written} nœuds synchronisés.")

        if total == 0:
            raise CommandError(
                "aucun noeud synchronisé alors que le graphe est joignable. "
                "Les catalogues sont-ils bien dans data/processed/ ? Rendre la "
                "main en succès ici reproduirait le défaut que cette commande "
                "remplace."
            )

        logger.info("Graphe synchronisé : %d nœuds au total.", total)
        self.stdout.write(
            self.style.SUCCESS(f"Graphe synchronisé : {total} nœuds au total.")
        )

        # La carte du monde ne dépend que de ce graphe : elle se régénère ici,
        # et nulle part ailleurs (décision du 2026-09-12 — la maintenance
        # planifiée la refaisait à chaque passage en réveillant le brain L4
        # pour reproduire la même carte). Après un succès seulement : une
        # synchro ratée a levé plus haut et laisse la carte servie intacte.
        self.stdout.write("Regenerating the world map from the fresh graph...")
        call_command("generate_world_map")
