"""La carte d'exemple ne doit pas pouvoir se faire passer pour une vraie carte.

Mesure du 2026-09-07 sur les logs de production (nuits du 5 et du 6 septembre) :
chaque nuit, `run_partitioning()` journalise « Louvain n'a produit aucune
communaute -> repli par label », puis « Generation des communautes thematiques
d'exemple ». Le graphe Neo4j n'est pas peuple, donc les deux vrais chemins
rendent zero communaute et `_generate_mock_communities()` prend le relais --
**et son resultat atteint le cache servi exactement comme un vrai resultat**.

`/graph/map/` sert donc a de vrais visiteurs sept communautes dont les noms ET
les resumes sont des litteraux du code, sous un titre annoncant une « vue
macroscopique du Knowledge Graph ».

Rien ne pouvait l'attraper : le job journalise `World map cached: 7
communities`, le workflow finit, et la sonde de prod valide « 7 communautes en
cache ». **Le compte est le meme pour sept vraies et sept fausses.** Ce qui
manquait n'est pas un controle de plus, c'est une difference observable entre
les deux.
"""

from unittest.mock import MagicMock

from pipeline.mlops.graph_community_partitioner import GraphCommunityPartitioner


def _partitioner(neo4j_manager=None):
    """Un partitionneur dont le LLM ne sera pas sollicite par le chemin teste."""
    return GraphCommunityPartitioner(
        neo4j_manager=neo4j_manager, llm_service=MagicMock()
    )


def test_the_example_map_marks_every_community_as_a_placeholder():
    """Sans Neo4j, `run_partitioning` rend les communautes d'exemple. Chacune
    doit se declarer comme telle, sinon rien en aval ne peut les distinguer."""
    communities = _partitioner().run_partitioning()

    assert communities, "le repli d'exemple doit rendre quelque chose"
    assert all(c.get("is_placeholder") is True for c in communities), (
        "une communaute d'exemple non marquee est indiscernable d'une vraie : "
        "c'est exactement ce qui a fait servir du faux en production"
    )


def test_a_real_community_is_not_marked_as_a_placeholder():
    """Garde symetrique. Sans lui, marquer TOUT satisferait le test ci-dessus
    et le drapeau ne voudrait plus rien dire."""
    # Six oeuvres, deux groupes de trois relies par un studio partage : de quoi
    # donner a Louvain deux communautes reelles.
    rows = [
        {
            "title": f"Oeuvre {i}",
            "popularity": 100 - i,
            "title_english": None,
            "title_native": None,
            "image_url": None,
            "studios": ["Studio A" if i < 3 else "Studio B"],
            "themes": ["Action" if i < 3 else "Romance"],
            "people": [],
            "sagas": [],
        }
        for i in range(6)
    ]
    manager = MagicMock()
    manager.execute_query.return_value = rows

    communities = _partitioner(manager).run_partitioning()

    assert communities, "le jeu de donnees doit produire de vraies communautes"
    assert all(not c.get("is_placeholder") for c in communities), (
        "une vraie communaute marquee comme exemple ferait masquer du vrai "
        "contenu par l'interface"
    )


def test_the_flag_survives_the_json_contract_of_the_endpoint():
    """Le contrat avec le frontend est une LISTE (cf. `generate_world_map` :
    cacher autre chose est ce qui avait produit « e?.map is not a function »).
    Le drapeau doit donc voyager DANS chaque element, pas a cote de la liste."""
    communities = _partitioner().run_partitioning()

    assert isinstance(communities, list)
    assert all(isinstance(c, dict) and "is_placeholder" in c for c in communities)


# --- Le resume de repli ne cite pas les tags de casting -----------------------
#
# Servi en prod le 2026-09-12 (brain endormi, Gemini mort -> repli
# deterministe) : « ... regroupe 40 oeuvres proches autour de : Action, Drama,
# Male Protagonist, Comedy, Romance, Female Protagonist. » Les noms et les puces
# ecartent deja `THEME_NOISE` ; le resume prenait `most_common(6)` brut.


def test_the_deterministic_summary_skips_the_casting_tags():
    from collections import Counter

    from core.domain.exceptions import InferenceError

    p = _partitioner()
    p.llm_service.generate.side_effect = InferenceError("brain endormi")
    counts = Counter(
        {
            "Action": 30,
            "Male Protagonist": 28,
            "Drama": 25,
            "Female Protagonist": 20,
            "Comedy": 12,
            "Romance": 10,
            "Magic": 4,
        }
    )

    summary = p._summarize("Communaute Action & Drama", ["Steins;Gate"], counts)

    assert "Protagonist" not in summary
    assert "Action, Drama, Comedy, Romance, Magic" in summary
