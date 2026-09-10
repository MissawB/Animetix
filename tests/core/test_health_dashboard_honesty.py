"""Le tableau de bord du cluster comptait des noeuds qu'il ne mesurait pas.

`/api/monitoring/cluster-health/` est le panneau qu'un operateur ouvre pour
repondre a « le cluster va-t-il bien ? ». Il agrege quatre noeuds. Deux
d'entre eux rendaient `status: "online"` **en dur**, sans aucune mesure :

- `_check_gpu_cluster` fabriquait huit « H100-SXM » avec des temperatures et des
  utilisations tirees par `random.randint`, 640 Go de VRAM totale, une version de
  driver et une version de CUDA. L'infrastructure reelle est **un** L4 sur Cloud
  Run qui dort la majeure partie du temps. Son propre docstring disait
  « Simulated », mais la vue s'annonce « real-time health status ».
- `_check_self_hosted_image_worker` lisait des cles de cache dont le defaut est
  « idle » / 0, puis rendait `online` quoi qu'il arrive -- y compris pour un
  worker qui n'a jamais tourne.

Consequence arithmetique, et c'est elle qui compte : `online_count` valait au
moins 2 en permanence, donc `global_status` ne pouvait **JAMAIS** valoir
`critical` (il exige `online_count == 0`) et `health_percentage` avait un
plancher de 50 %. Avec le graphe Neo4j supprime et le moteur d'inference eteint
-- l'etat reel de la production -- le panneau affichait « DEGRADED, 50 % » et
deux pastilles vertes.

La conduite retenue est celle que ce depot applique deja ailleurs : **retenir
plutot qu'inventer**. `safety_compliance` a ete sorti du composite `ethics_score`
faute de denominateur honnete et la page publique affiche « — » ; la carte du
monde signale ses communautes d'exemple par `is_placeholder`. Un noeud sans
source de telemetrie doit donc se declarer `unconfigured` et **sortir du
denominateur**, au lieu d'etre compte comme sain.

Et surtout : il ne doit PAS etre sonde. Reveiller le brain GPU au chargement d'un
tableau de bord est exactement ce qui a produit ~35 demarrages L4 par jour pour
zero utilisateur.
"""

from unittest.mock import MagicMock

from core.domain.services.health_dashboard_service import HealthDashboardService


class _CacheVide:
    """Un cache ou rien n'a jamais ete ecrit -- l'etat d'un worker jamais lance."""

    def get(self, cle, defaut=None):
        return defaut

    def set(self, cle, valeur, timeout=None):
        pass


def _service(inference=None, graph=None, cache=None):
    return HealthDashboardService(
        usage_port=MagicMock(),
        sota_service=MagicMock(),
        inference_engine=inference,
        graph_port=graph,
        cache_port=cache or _CacheVide(),
    )


def _moteur_eteint():
    moteur = MagicMock()
    moteur.health_check.side_effect = RuntimeError("moteur injoignable")
    return moteur


def _graphe_absent():
    """L'etat reel : l'instance Aura n'existe plus, le DNS ne resout pas."""
    graphe = MagicMock()
    graphe.check_health.return_value = False
    graphe.execute_read.side_effect = RuntimeError("Non-existent domain")
    return graphe


def test_tout_en_panne_doit_pouvoir_se_dire_critical():
    """Le seul test qui compte vraiment : un etat critique doit etre EXPRIMABLE.

    Avec deux noeuds cables en dur sur `online`, `global_status` ne pouvait
    jamais quitter `degraded` -- un operateur ne pouvait donc pas distinguer
    « une brique est tombee » de « tout est tombe ».
    """
    sante = _service(
        inference=_moteur_eteint(), graph=_graphe_absent()
    ).get_cluster_health()

    assert sante["global_status"] == "critical", (
        f"tout est en panne et le tableau de bord annonce "
        f"{sante['global_status']!r} a {sante['health_percentage']} % "
        f"({sante['online_count']}/{sante['total_count']} noeuds)"
    )


def test_aucun_noeud_ne_se_declare_en_ligne_sans_avoir_ete_mesure():
    sante = _service(
        inference=_moteur_eteint(), graph=_graphe_absent()
    ).get_cluster_health()

    en_ligne = [n["id"] for n in sante["nodes"] if n["status"] == "online"]

    assert not en_ligne, f"ces noeuds se declarent en ligne sans mesure : {en_ligne}"


def test_le_cluster_GPU_ne_fabrique_plus_de_telemetrie():
    """Huit H100 tires au hasard, pour un L4 unique sur Cloud Run.

    Le noeud doit dire qu'il n'a pas de source, pas inventer des chiffres qu'un
    operateur pourrait lire comme des mesures.
    """
    sante = _service(
        inference=_moteur_eteint(), graph=_graphe_absent()
    ).get_cluster_health()
    gpu = next(n for n in sante["nodes"] if n["type"] == "gpu")

    assert gpu["status"] == "unconfigured"
    assert not gpu.get(
        "gpus"
    ), "le detail par GPU est fabrique, il ne doit plus etre rendu"
    inventes = [
        cle
        for cle in (
            "driver_version",
            "cuda_version",
            "avg_temperature_c",
            "total_vram_gb",
        )
        if cle in gpu["details"]
    ]
    assert not inventes, f"metriques fabriquees encore rendues : {inventes}"
    assert gpu["details"].get("error"), "le noeud doit DIRE pourquoi il ne sait pas"


def test_le_cluster_GPU_n_est_jamais_sonde():
    """Une sonde au chargement du tableau de bord reveille le L4.

    ~35 demarrages par jour pour zero utilisateur, c'est la mesure qui a fait
    couper l'ingestion nocturne. Le noeud GPU doit donc etre inerte : aucun
    appel au moteur d'inference ne doit venir de lui.
    """
    moteur = MagicMock()
    moteur.health_check.return_value = {"status": "online", "engine": "unified"}
    service = _service(inference=moteur, graph=_graphe_absent())

    service._check_gpu_cluster()

    assert (
        not moteur.method_calls
    ), f"le noeud GPU a sollicite le moteur : {moteur.method_calls}"


def test_un_worker_jamais_lance_ne_se_dit_pas_en_ligne():
    sante = _service(
        inference=_moteur_eteint(), graph=_graphe_absent()
    ).get_cluster_health()
    worker = next(n for n in sante["nodes"] if n["type"] == "worker")

    assert worker["status"] == "unconfigured"


def test_un_worker_qui_a_battu_recemment_est_bien_en_ligne():
    """Garde de DIRECTION : sans elle, un worker cable en dur sur `unconfigured`
    satisferait le test ci-dessus et le tableau de bord ne dirait plus jamais
    qu'il tourne."""
    cache = MagicMock()
    cache.get.side_effect = lambda cle, defaut=None: (
        "busy" if cle.endswith(":status") else defaut
    )
    sante = _service(
        inference=_moteur_eteint(), graph=_graphe_absent(), cache=cache
    ).get_cluster_health()
    worker = next(n for n in sante["nodes"] if n["type"] == "worker")

    assert worker["status"] == "online"
    assert worker["details"]["worker_status"] == "busy"


def test_les_noeuds_sans_source_sortent_du_denominateur():
    """Compter un composant non deploye comme « en panne » ferait chuter le
    pourcentage pour une raison qui n'est pas une panne. Le retenir du calcul et
    l'annoncer a part est le traitement deja retenu pour `safety_compliance`."""
    moteur = MagicMock()
    moteur.health_check.return_value = {"status": "online", "engine": "unified"}
    graphe = MagicMock()
    graphe.check_health.return_value = True
    graphe.execute_read.return_value = [{"cnt": 12}]

    sante = _service(inference=moteur, graph=graphe).get_cluster_health()

    # GPU et worker sont sans source ; inference et graphe repondent.
    assert sante["unconfigured_count"] == 2
    assert sante["total_count"] == 2, "le denominateur doit ne compter que le mesurable"
    assert sante["online_count"] == 2
    assert sante["health_percentage"] == 100.0
    assert sante["global_status"] == "healthy"


def test_sans_aucun_noeud_mesurable_le_verdict_est_inconnu_et_non_sain():
    """Zero mesurable n'est ni « tout va bien » ni « tout est casse ».

    Sans cet etat, un denominateur vide donnerait soit 100 % (par division
    evitee) soit `critical` -- deux mensonges de sens contraire.
    """
    sante = _service(inference=None, graph=None).get_cluster_health()

    assert sante["total_count"] == 0
    assert sante["global_status"] == "unknown"
    assert sante["health_percentage"] is None


def test_le_tableau_de_bord_nomme_l_URI_qu_il_a_reellement_sondee():
    """Le `bolt_uri` affiche etait la constante « bolt://localhost:7687 », quelle
    que soit l'instance interrogee.

    Ce n'est pas cosmetique : un operateur qui lit « graphe hors ligne sur
    localhost » conclut « normal, je n'ai pas de Neo4j local » et cherche
    ailleurs. C'est exactement ainsi que la disparition de l'instance Aura est
    passee inapercue pendant sept jours.

    L'URI est lue sur le PORT et non dans la configuration : c'est celle dont la
    sonde vient, et les deux peuvent diverger.
    """
    graphe = MagicMock()
    graphe.uri = "neo4j+s://1254b9b8.databases.neo4j.io"
    graphe.check_health.return_value = True
    graphe.execute_read.return_value = [{"cnt": 0}]

    noeud = _service(graph=graphe)._check_graph_database()

    assert noeud["details"]["bolt_uri"] == "neo4j+s://1254b9b8.databases.neo4j.io"


def test_l_URI_affichee_ne_contient_jamais_d_identifiants():
    """Un tableau de bord n'est pas un endroit pour un mot de passe."""
    graphe = MagicMock()
    graphe.uri = "neo4j+s://utilisateur:motdepasse@1254b9b8.databases.neo4j.io"
    graphe.check_health.return_value = True
    graphe.execute_read.return_value = [{"cnt": 0}]

    affichee = _service(graph=graphe)._check_graph_database()["details"]["bolt_uri"]

    assert "motdepasse" not in affichee
    assert "utilisateur" not in affichee
    assert "1254b9b8" in affichee, "l'hote doit rester lisible, c'est tout l'interet"


def test_un_port_qui_n_expose_pas_son_URI_ne_fait_pas_planter_la_sonde():
    """Garde de direction sur le repli : un double de test, ou un adaptateur plus
    ancien, n'a pas de propriete `uri`. La sonde doit rendre quelque chose de
    lisible plutot que de lever -- mais surtout PAS la constante localhost, qui
    est le defaut d'origine."""
    graphe = MagicMock(spec=["check_health", "execute_read"])
    graphe.check_health.return_value = True
    graphe.execute_read.return_value = [{"cnt": 0}]

    affichee = _service(graph=graphe)._check_graph_database()["details"]["bolt_uri"]

    assert isinstance(affichee, str) and affichee
