import logging
import time
from datetime import datetime
from typing import Any, Dict, Optional

from core.ports.generic_cache_port import CachePort, InMemoryCache
from core.ports.usage_port import UsagePort
from core.utils.local_models import LOCAL_DIFFUSION_MODEL_ID

from .sota_benchmark_service import SOTABenchmarkService

logger = logging.getLogger("animetix." + __name__)


class HealthDashboardService:
    def __init__(
        self,
        usage_port: UsagePort,
        sota_service: Optional[SOTABenchmarkService] = None,
        inference_engine=None,
        graph_port=None,
        cache_port: Optional[CachePort] = None,
    ):
        self.usage_port = usage_port
        self.sota_service = sota_service or SOTABenchmarkService()
        self.inference_engine = inference_engine
        self.graph_port = graph_port
        self.cache = cache_port or InMemoryCache()

    # `get_health_stats` et `get_global_health` ont ete SUPPRIMES le 2026-09-10.
    #
    # Elles n'avaient aucun appelant -- ni backend, ni frontend, ni test -- et
    # publiaient des litteraux sous des noms de mesures : `health_percentage:
    # 100.0`, `rag_fidelity: 0.94`, `average_latency: 1.42`, `model_uptime:
    # 99.98`, `ethics_score: 98.5`, avec le commentaire « simulated SOTA metrics
    # for the transparency dashboard ».
    #
    # Le danger n'etait pas ce qu'elles servaient (rien), mais ce qu'elles
    # serviraient au premier cablage : un `ethics_score` fabrique contredirait
    # directement la correction deja faite ailleurs, ou `safety_compliance` a
    # ete RETENU (`None`) faute de denominateur honnete, la page publique
    # affichant « — » plutot qu'un chiffre faux.
    #
    # `usage_port` et `sota_service` restent au constructeur : ils sont fournis
    # par le conteneur DI et un futur calcul honnete en aura besoin.

    def get_cluster_health(self) -> Dict[str, Any]:
        """
        Provides real-time health status for all cluster components:
        - NVIDIA H100 GPU instances (simulated metrics)
        - Ollama / Unified Inference Engine
        - Neo4j Knowledge Graph
        """
        nodes = []

        # --- NVIDIA H100 GPU Cluster (simulated) ---
        nodes.append(self._check_gpu_cluster())

        # --- Ollama / Inference Engine ---
        nodes.append(self._check_inference_engine())

        # --- Neo4j Knowledge Graph ---
        nodes.append(self._check_graph_database())

        # --- Self-Hosted AI Image Worker ---
        nodes.append(self._check_self_hosted_image_worker())

        # Un noeud `unconfigured` n'a pas ete mesure : le compter comme sain
        # gonflait le verdict, le compter comme en panne le ferait chuter pour
        # une raison qui n'est PAS une panne. Il sort donc du denominateur et
        # est annonce a part -- le traitement deja retenu pour
        # `safety_compliance`, sorti du composite `ethics_score` faute de
        # denominateur honnete, la page publique affichant « — ».
        #
        # Ce que ce calcul corrige : deux des quatre noeuds rendaient
        # `status: "online"` EN DUR (le cluster GPU fabrique, le worker sans
        # battement). `online_count` valait donc au moins 2 en permanence,
        # `global_status` ne pouvait JAMAIS valoir `critical` -- qui exige
        # `online_count == 0` -- et `health_percentage` avait un plancher de
        # 50 %. Graphe supprime et moteur eteint, le panneau affichait
        # « DEGRADED, 50 % » et deux pastilles vertes.
        mesurables = [n for n in nodes if n["status"] != "unconfigured"]
        online_count = sum(1 for n in mesurables if n["status"] == "online")
        total_count = len(mesurables)

        if not total_count:
            # Zero mesurable n'est ni « tout va bien » ni « tout est casse » :
            # rendre 100 % (par division evitee) ou `critical` seraient deux
            # mensonges de sens contraire.
            global_status = "unknown"
            health_percentage = None
        elif online_count == total_count:
            global_status = "healthy"
            health_percentage = 100.0
        else:
            global_status = "degraded" if online_count else "critical"
            health_percentage = round((online_count / total_count) * 100, 1)

        return {
            "timestamp": datetime.now().isoformat(),
            "global_status": global_status,
            "online_count": online_count,
            "total_count": total_count,
            "unconfigured_count": len(nodes) - total_count,
            "health_percentage": health_percentage,
            "nodes": nodes,
        }

    def _check_gpu_cluster(self) -> Dict[str, Any]:
        """Declare l'absence de source de telemetrie GPU, au lieu d'en inventer une.

        Ce qui se trouvait ici fabriquait huit « H100-SXM » avec des
        temperatures et des utilisations tirees par `random.randint`, 640 Go de
        VRAM totale, une version de driver et une version de CUDA -- et
        `status: "online"` en dur. L'infrastructure reelle est UN L4 sur Cloud
        Run qui dort la majeure partie du temps. Le docstring disait
        « Simulated » ; la vue, elle, s'annonce « real-time health status », et
        c'est la vue que l'operateur lit.

        Deux raisons de ne pas remplacer la fabrication par une vraie sonde :

        - une sonde au chargement du tableau de bord REVEILLE le L4. C'est
          precisement le mecanisme mesure a ~35 demarrages par jour pour zero
          utilisateur, celui qui a fait couper l'ingestion nocturne ;
        - Cloud Run n'expose ni `nvidia-smi` ni DCGM : il n'y a pas de source a
          brancher, seulement une a construire.

        Retenir plutot qu'inventer, donc -- le traitement deja retenu pour
        `safety_compliance` (sorti du composite faute de denominateur honnete)
        et pour la carte du monde (`is_placeholder`). Le noeud sort du
        denominateur : voir `get_cluster_health`.
        """
        return {
            "id": "nvidia-h100-cluster",
            "name": "GPU (Cloud Run L4)",
            "type": "gpu",
            "status": "unconfigured",
            "latency_ms": None,
            "details": {
                "error": (
                    "Aucune source de télémétrie GPU : Cloud Run n'expose ni "
                    "nvidia-smi ni DCGM, et sonder le service réveillerait le L4."
                )
            },
        }

    def _check_inference_engine(self) -> Dict[str, Any]:
        """Check Ollama / Unified Inference health via adapter."""
        start = time.time()
        try:
            if self.inference_engine and hasattr(self.inference_engine, "health_check"):
                result = self.inference_engine.health_check()
                latency = round((time.time() - start) * 1000, 1)
                models = result.get("models", [])
                model_names = (
                    [m.get("name", m.get("model", "unknown")) for m in models[:10]]
                    if isinstance(models, list)
                    else []
                )

                return {
                    "id": "ollama-inference",
                    "name": "Ollama Inference Engine",
                    "type": "inference",
                    "status": result.get("status", "offline"),
                    "latency_ms": latency,
                    "details": {
                        "engine": result.get("engine", "unknown"),
                        "loaded_models": model_names,
                        "model_count": len(model_names),
                        "api_base": getattr(self.inference_engine, "api_base", "N/A"),
                    },
                }
            else:
                return {
                    "id": "ollama-inference",
                    "name": "Ollama Inference Engine",
                    "type": "inference",
                    "status": "unconfigured",
                    "latency_ms": None,
                    "details": {
                        "engine": "N/A",
                        "error": "No inference engine injected",
                    },
                }
        except Exception as e:
            latency = round((time.time() - start) * 1000, 1)
            logger.warning(f"Inference health check failed: {e}")
            return {
                "id": "ollama-inference",
                "name": "Ollama Inference Engine",
                "type": "inference",
                "status": "offline",
                "latency_ms": latency,
                "details": {"engine": "Unified", "error": str(e)},
            }

    def _uri_sondee(self) -> str:
        """L'URI que l'adaptateur a REELLEMENT utilisee, sans ses identifiants.

        Le tableau de bord affichait la constante « bolt://localhost:7687 »
        quelle que soit l'instance interrogee. Ce n'est pas cosmetique : un
        operateur qui lit « graphe hors ligne sur localhost » conclut
        « normal, je n'ai pas de Neo4j local » et cherche ailleurs. C'est
        exactement ainsi que la disparition de l'instance Aura est passee
        inapercue pendant sept jours.

        Lue sur le PORT plutot que dans la configuration : c'est l'URI dont la
        sonde vient, et les deux peuvent diverger. Repli sur la configuration
        quand le port ne l'expose pas (un double de test, par exemple).
        """
        brute = getattr(self.graph_port, "uri", None)
        if not isinstance(brute, str) or not brute:
            try:
                from core.config import get_config

                # `ConfigPort.get`, et non un attribut : le port abstrait
                # `django.conf.settings` pour garder le `core` hors framework,
                # et il n'expose qu'un accesseur par cle.
                brute = get_config().get("NEO4J_URI")
            except Exception:
                logger.debug("URI Neo4j indisponible pour le tableau de bord.")
                brute = None
            if not isinstance(brute, str) or not brute:
                # Dire « inconnue » plutot que de retomber sur une constante :
                # c'est le mensonge d'origine qu'on retire.
                return "inconnue"

        # `schema://utilisateur:motdepasse@hote` -> `schema://hote`. Un tableau
        # de bord n'est pas un endroit pour un mot de passe, et l'hote est tout
        # ce dont le diagnostic a besoin.
        if "@" in brute:
            schema, _, reste = brute.partition("://")
            brute = f"{schema}://{reste.rpartition('@')[2]}" if reste else brute
        return brute

    def _check_graph_database(self) -> Dict[str, Any]:
        """Check Neo4j Knowledge Graph health via adapter."""
        start = time.time()
        try:
            if self.graph_port and hasattr(self.graph_port, "check_health"):
                is_healthy = self.graph_port.check_health()
                latency = round((time.time() - start) * 1000, 1)

                # Try to get node/relationship counts for dashboard
                node_count = 0
                rel_count = 0
                try:
                    if hasattr(self.graph_port, "execute_read"):
                        counts = self.graph_port.execute_read(
                            "MATCH (n) RETURN count(n) as cnt"
                        )
                        if counts:
                            node_count = counts[0].get("cnt", 0)
                        rels = self.graph_port.execute_read(
                            "MATCH ()-[r]->() RETURN count(r) as cnt"
                        )
                        if rels:
                            rel_count = rels[0].get("cnt", 0)
                except Exception as e:
                    logger.debug(f"Neo4j relationship count unavailable: {e}")

                return {
                    "id": "neo4j-knowledge-graph",
                    "name": "Neo4j Knowledge Graph",
                    "type": "graph_db",
                    "status": "online" if is_healthy else "offline",
                    "latency_ms": latency,
                    "details": {
                        "node_count": node_count,
                        "relationship_count": rel_count,
                        "database": "neo4j",
                        "bolt_uri": self._uri_sondee(),
                    },
                }
            else:
                return {
                    "id": "neo4j-knowledge-graph",
                    "name": "Neo4j Knowledge Graph",
                    "type": "graph_db",
                    "status": "unconfigured",
                    "latency_ms": None,
                    "details": {"error": "No graph port injected"},
                }
        except Exception as e:
            latency = round((time.time() - start) * 1000, 1)
            logger.warning(f"Neo4j health check failed: {e}")
            return {
                "id": "neo4j-knowledge-graph",
                "name": "Neo4j Knowledge Graph",
                "type": "graph_db",
                "status": "offline",
                "latency_ms": latency,
                "details": {"error": str(e)},
            }

    def _check_self_hosted_image_worker(self) -> Dict[str, Any]:
        """Etat du worker d'images local, DEDUIT de son battement de coeur.

        Le statut etait `online` en dur, alors que les cles de cache lues ici
        ont pour defaut « idle » et 0 : un worker qui n'a jamais tourne -- ou
        qui n'existe pas sur ce deploiement -- se declarait donc en bonne
        sante, et comptait dans `online_count`.

        Le battement est l'ecriture de `:status` par le worker lui-meme. Son
        absence signifie « rien ne s'est jamais annonce ici », pas « tout va
        bien » : le noeud passe alors `unconfigured` et sort du denominateur.
        """
        start = time.time()

        worker_status = self.cache.get("self_hosted_image_worker:status")
        queue_length = self.cache.get("self_hosted_image_worker:queue_length", 0) or 0
        active_task = self.cache.get("self_hosted_image_worker:active_task", None)
        budget_exceeded = self.cache.get("paid_api_budget_exceeded", False)

        fallback_mode = (
            "active"
            if budget_exceeded or self.cache.get("paid_api_failover_active", False)
            else "nominal"
        )
        latency = round((time.time() - start) * 1000, 1)

        if not worker_status:
            return {
                "id": "self-hosted-image-worker",
                "name": "Self-Hosted Image Worker",
                "type": "worker",
                "status": "unconfigured",
                "latency_ms": latency,
                "details": {
                    "error": (
                        "Aucun battement de cœur : ce worker ne s'est jamais "
                        "annoncé sur ce déploiement."
                    ),
                    "fallback_mode": fallback_mode,
                    "model_id": LOCAL_DIFFUSION_MODEL_ID,
                },
            }

        return {
            "id": "self-hosted-image-worker",
            "name": "Self-Hosted Image Worker",
            "type": "worker",
            "status": "online",
            "latency_ms": latency,
            "details": {
                "worker_status": worker_status,
                "queue_length": max(0, queue_length),
                "active_task": active_task,
                "fallback_mode": fallback_mode,
                "model_id": LOCAL_DIFFUSION_MODEL_ID,
            },
        }
