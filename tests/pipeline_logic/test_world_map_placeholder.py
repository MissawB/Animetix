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


# --- Les noms disent ce qui DISTINGUE un groupe, pas ce qui est partout -------
#
# Mesure du 2026-09-13 sur le graphe reel (4 367 oeuvres, 16 communautes) : le
# nommage par comptage brut donnait « Romance & Comedy » trois fois, « Action &
# Drama » deux fois, « Comedy & Drama » trois fois -- quatre mega-genres sont
# dans presque toutes les oeuvres, donc en tete de chaque groupe. Classer par
# sur-representation (frequence dans le groupe / frequence globale, avec un
# support minimal) donne seize noms distincts : « Sports & Slice of Life »,
# « Mahou Shoujo & Adventure », « Music & Slice of Life »...


def test_rank_themes_prefers_what_is_over_represented_over_what_is_everywhere():
    from collections import Counter

    from pipeline.mlops.graph_community_partitioner import rank_themes

    # Groupe de 100 oeuvres ; catalogue de 1 000.
    counts = Counter({"Action": 90, "Sports": 60, "Comedy": 70, "Music": 40})
    global_df = Counter({"Action": 900, "Sports": 80, "Comedy": 650, "Music": 60})

    ranked = rank_themes(counts, n_members=100, global_df=global_df, n_total=1000)

    # Sports (lift 7,5) et Music (6,7) devant Action (1,0) et Comedy (1,1),
    # bien qu'Action soit le plus compte.
    assert ranked[:2] == ["Sports", "Music"]
    # Action est dans 90 % du groupe ET 90 % du catalogue : il ne distingue
    # rien (lift 1,0) et ne doit plus apparaitre du tout.
    assert "Action" not in ranked


def test_rank_themes_requires_a_minimum_support_in_the_group():
    from collections import Counter

    from pipeline.mlops.graph_community_partitioner import rank_themes

    # « Disability » : 2 oeuvres sur 100 mais tres rare globalement -> lift
    # enorme ; sans support minimal il nommerait le groupe.
    counts = Counter({"Drama": 80, "Disability": 2})
    global_df = Counter({"Drama": 400, "Disability": 4})

    ranked = rank_themes(counts, n_members=100, global_df=global_df, n_total=1000)

    assert "Disability" not in ranked
    assert ranked == ["Drama"]


def test_rank_themes_puts_genres_first_then_tags_and_drops_casting_noise():
    from collections import Counter

    from pipeline.mlops.graph_community_partitioner import rank_themes

    counts = Counter(
        {"Male Protagonist": 95, "Cultivation": 60, "Fantasy": 70, "Adventure": 65}
    )
    global_df = Counter(
        {"Male Protagonist": 700, "Cultivation": 70, "Fantasy": 500, "Adventure": 400}
    )

    ranked = rank_themes(counts, n_members=100, global_df=global_df, n_total=1000)

    # Cultivation a le meilleur lift (8,6) mais c'est un tag : les genres
    # (vocabulaire controle, base du nom) passent d'abord, dans leur ordre de
    # lift ; le tag de casting est ecarte.
    assert ranked == ["Adventure", "Fantasy", "Cultivation"]


def test_louvain_names_communities_by_what_distinguishes_them():
    """Bout en bout sur un faux graphe : deux groupes relies par studio, ou
    « Action » est dans TOUTES les oeuvres et ne doit nommer aucun groupe."""
    rows = []
    # Groupe A : studio S1, themes Action + Sports ; groupe B : studio S2,
    # themes Action + Music. Action est partout : lift 1.
    for i in range(6):
        rows.append(
            {
                "title": f"A{i}",
                "popularity": 10 - i,
                "studios": ["S1"],
                "themes": ["Action", "Sports"],
                "people": [],
                "sagas": [],
            }
        )
        rows.append(
            {
                "title": f"B{i}",
                "popularity": 10 - i,
                "studios": ["S2"],
                "themes": ["Action", "Music"],
                "people": [],
                "sagas": [],
            }
        )
    manager = MagicMock()
    manager.execute_query.return_value = rows
    p = _partitioner(neo4j_manager=manager)
    p._summarize = lambda name, entities, counts, **kw: "resume"

    communities = p.run_partitioning()

    names = sorted(c["name"] for c in communities)
    assert names == ["Communauté Music", "Communauté Sports"], names
    for c in communities:
        assert c["themes"][0] in ("Sports", "Music")
        assert not c.get("is_placeholder")


def test_two_groups_sharing_the_same_pair_in_another_order_get_different_names():
    """Vu sur le graphe reel le 2026-09-13 : « Romance & Slice of Life » ET
    « Slice of Life & Romance », deux groupes, une seule paire. La collision se
    comparait sur la chaine, pas sur l'ensemble des genres."""
    from pipeline.mlops.graph_community_partitioner import pick_community_name

    used: set = set()
    first = pick_community_name(["Romance", "Slice of Life", "Comedy"], used, index=0)
    second = pick_community_name(["Slice of Life", "Romance", "Drama"], used, index=1)

    assert first == "Communauté Romance & Slice of Life"
    assert second == "Communauté Slice of Life & Romance & Drama"


def test_a_group_without_any_distinctive_theme_falls_back_to_its_number():
    from pipeline.mlops.graph_community_partitioner import pick_community_name

    assert pick_community_name([], set(), index=4) == "Communauté 5"
