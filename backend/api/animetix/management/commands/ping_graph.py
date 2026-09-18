"""Un battement de cœur vers le graphe Neo4j, pour qu'Aura Free ne s'endorme pas.

Constaté le 2026-09-17 : l'instance Aura Free, sans requête depuis le 13, s'est
mise en pause — DNS muet, `sync_graph` en CommandError, et tout ce qui lit le
graphe en direct éteint en silence. Aura Free se met en pause après 3 jours
sans requête et supprime l'instance après 30 jours de pause. Décision : une
requête triviale toutes les 48 h (job `animetix-graph-keepalive`), 24 h de
marge, zéro GPU.

Deux règles, les mêmes que `sync_graph` : une base injoignable est un ÉCHEC
visible, pas un vert ; et une seule requête, qui ne lit rien — ce n'est pas
une synchro.
"""

import logging

from django.core.management.base import BaseCommand, CommandError

logger = logging.getLogger("animetix.graph.ping")


class Command(BaseCommand):
    help = "Envoie une requête triviale au graphe Neo4j (garde Aura Free éveillée)."

    def handle(self, *args, **options):
        from pipeline import neo4j_client

        manager = neo4j_client.neo4j_manager
        if manager.driver is None:
            raise CommandError(
                "Graphe Neo4j injoignable : le pilote n'a pas pu s'ouvrir. "
                "Vérifier NEO4J_URI / NEO4J_USER / NEO4J_PASSWORD, et sur "
                "console.neo4j.io que l'instance n'est ni en pause ni supprimée."
            )
        try:
            manager.execute_query("RETURN 1 AS ok")
        except Exception as e:
            raise CommandError(f"Le ping du graphe a échoué : {e}") from e

        logger.info("Graphe Neo4j joignable : ping envoyé (%s).", manager.uri)
        self.stdout.write(self.style.SUCCESS(f"Graphe joignable : {manager.uri}"))
