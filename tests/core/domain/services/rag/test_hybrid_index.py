from core.domain.services.rag.hybrid_index import HybridSearchIndex


def _items():
    return [
        {
            "id": 1,
            "title": "Naruto",
            "description": "A young ninja named Naruto Uzumaki seeks recognition.",
            "genres": ["Action", "Adventure", "Shonen"],
        },
        {
            "id": 2,
            "title": "One Piece",
            "description": "Luffy the pirate captain searches for the legendary treasure.",
            "genres": ["Adventure", "Comedy"],
        },
        {
            "id": 3,
            "name": "Bleach",
            "clean_description": "Ichigo becomes a soul reaper to protect the living.",
        },
    ]


def test_not_initialized_returns_empty():
    idx = HybridSearchIndex()
    assert idx.is_initialized() is False
    assert idx.search("ninja") == []
    assert idx.search_with_scores("ninja") == []


def test_initialize_builds_matrix_and_chunks():
    idx = HybridSearchIndex()
    idx.initialize(_items(), media_type="anime")
    assert idx.is_initialized() is True
    assert len(idx.chunks) >= 3
    # every chunk maps back to a parent item
    assert all(c in idx.parent_child_map for c in idx.chunks)


def test_initialize_empty_items_stays_uninitialized():
    idx = HybridSearchIndex()
    idx.initialize([], media_type="anime")
    assert idx.is_initialized() is False


def test_search_finds_relevant_parent():
    idx = HybridSearchIndex()
    idx.initialize(_items(), media_type="anime")
    results = idx.search("Naruto Uzumaki ninja", limit=5)
    assert results
    assert results[0]["id"] == 1


def test_search_dedups_parents_by_id():
    # Two chunks from a long description of the same parent must yield one parent.
    long_desc = "Naruto trains hard. " * 20 + "He masters the rasengan technique. " * 20
    idx = HybridSearchIndex()
    idx.initialize(
        [{"id": 99, "title": "Naruto", "description": long_desc}],
        media_type="anime",
    )
    # ensure the description actually produced multiple chunks
    assert len(idx.chunks) > 1
    results = idx.search("rasengan technique naruto", limit=10)
    ids = [r["id"] for r in results]
    assert ids.count(99) == 1


def test_search_with_scores_returns_sorted_positive_scores():
    idx = HybridSearchIndex()
    idx.initialize(_items(), media_type="anime")
    scored = idx.search_with_scores("pirate treasure Luffy", limit=10)
    assert scored
    parent, score = scored[0]
    assert parent["id"] == 2
    assert score > 0
    # descending order
    score_values = [s for _, s in scored]
    assert score_values == sorted(score_values, reverse=True)


def test_search_irrelevant_query_returns_no_zero_score_hits():
    idx = HybridSearchIndex()
    idx.initialize(_items(), media_type="anime")
    # term absent from all docs -> all scores 0 -> filtered out
    results = idx.search("xyzzy quux nonexistentterm", limit=10)
    assert results == []


def test_context_header_includes_genres_and_is_cached():
    idx = HybridSearchIndex()
    item = {"title": "Naruto", "genres": ["Action", "Adventure", "Shonen"]}
    h1 = idx._generate_context_header(item, "anime")
    assert "Naruto" in h1
    assert "anime" in h1
    # only first 2 genres included
    assert "Action" in h1 and "Adventure" in h1
    assert "Shonen" not in h1
    # cached: same object returned on second call
    h2 = idx._generate_context_header(item, "anime")
    assert h1 == h2
    assert "anime:Naruto" in idx._context_headers


def test_chunk_text_splits_on_sentences_within_size():
    idx = HybridSearchIndex()
    text = "First sentence here. Second sentence here. Third sentence here."
    chunks = idx._chunk_text(text, size=25)
    assert len(chunks) > 1
    # reconstructed content preserved
    joined = " ".join(chunks)
    for word in ("First", "Second", "Third"):
        assert word in joined


def test_chunk_text_single_chunk_when_small():
    idx = HybridSearchIndex()
    chunks = idx._chunk_text("Short text.", size=300)
    assert chunks == ["Short text."]


# --- reciprocal_rank_fusion ---


def test_rrf_merges_and_ranks_by_combined_score():
    lexical = [{"id": "a"}, {"id": "b"}, {"id": "c"}]
    semantic = [{"id": "b"}, {"id": "a"}, {"id": "d"}]
    fused = HybridSearchIndex.reciprocal_rank_fusion(lexical, semantic, k=60)
    ids = [d["id"] for d in fused]
    # a (ranks 0 & 1) and b (ranks 1 & 0) appear in both -> outrank c/d (one list each)
    assert set(ids[:2]) == {"a", "b"}
    assert ids[0] == "a"  # a's combined score (0+1) slightly beats b's (1+0)
    assert set(ids) == {"a", "b", "c", "d"}


def test_rrf_uses_external_id_fallback_and_skips_missing_ids():
    lexical = [{"external_id": "x"}, {"title": "no-id"}]
    semantic = [{"id": "y"}]
    fused = HybridSearchIndex.reciprocal_rank_fusion(lexical, semantic)
    ids = [d.get("id") or d.get("external_id") for d in fused]
    assert "x" in ids
    assert "y" in ids
    # the doc with no id at all is dropped
    assert len(fused) == 2


def test_rrf_empty_inputs():
    assert HybridSearchIndex.reciprocal_rank_fusion([], []) == []


# --- Le titre cité dans la question doit gagner --------------------------------
#
# Vu en prod le 2026-09-20 : « Pourquoi Monster d'Urasawa est-il considéré comme
# un chef-d'œuvre ? » — le TF-IDF sur titre + synopsis anglais rendait Monster
# Musume, Re:Monster, Pocket Monsters (le mot « monster » y revient sans cesse)
# et jamais MONSTER, dont le synopsis ne répète pas son titre. Le contexte disait
# « aucune donnée sur cette œuvre » et la synthèse répondait à côté. Un titre
# entier présent dans la question est un signal plus fort que n'importe quelle
# fréquence de mot.


def _monster_items():
    return [
        {
            "id": 1,
            "title": "MONSTER",
            "description": "A brilliant surgeon saves a boy who grows into a killer.",
            "genres": ["Drama"],
        },
        {
            "id": 2,
            "title": "Monster Musume no Iru Nichijou",
            "description": "Monster girls live with humans; a monster here, a monster there, monster everywhere.",
            "genres": ["Comedy"],
        },
        {
            "id": 3,
            "title": "Re:Monster",
            "description": "Reincarnated as a monster, he eats monsters to become a stronger monster.",
            "genres": ["Fantasy"],
        },
    ]


def test_a_title_quoted_in_the_question_ranks_first_over_word_frequency():
    idx = HybridSearchIndex()
    idx.initialize(_monster_items(), media_type="anime")

    results = idx.search(
        "Pourquoi Monster d'Urasawa est-il considéré comme un chef-d'œuvre ?", limit=3
    )

    assert results[0]["title"] == "MONSTER"


def test_the_longest_matching_title_wins_when_several_titles_fit():
    idx = HybridSearchIndex()
    idx.initialize(_monster_items(), media_type="anime")

    results = idx.search("de quoi parle Monster Musume no Iru Nichijou ?", limit=3)

    assert results[0]["title"] == "Monster Musume no Iru Nichijou"


def test_without_a_title_in_the_question_the_ranking_is_pure_tfidf():
    idx = HybridSearchIndex()
    idx.initialize(_monster_items(), media_type="anime")

    results = idx.search("a surgeon saves a boy", limit=3)

    assert results[0]["title"] == "MONSTER"
    results = idx.search("reincarnated eats monsters", limit=3)
    assert results[0]["title"] == "Re:Monster"


def test_search_with_scores_carries_the_same_title_bonus():
    idx = HybridSearchIndex()
    idx.initialize(_monster_items(), media_type="anime")

    scored = idx.search_with_scores("Monster d'Urasawa", limit=3)

    assert scored[0][0]["title"] == "MONSTER"
    assert scored[0][1] > scored[1][1]


# --- Ce que le catalogue sait vraiment ----------------------------------------
#
# Mesuré le 2026-09-20 sur data/processed : aucun auteur ni studio dans les
# fiches (« Urasawa » ne peut pas être indexé sans changer le pipeline), mais un
# `title_english` différent du titre sur 1 573 animes / 2 181 et 2 724 mangas /
# 4 542, et des `tags` AniList sur 2 159 / 2 181 et 4 182 / 4 542. Un visiteur
# écrit « Fullmetal Alchemist Brotherhood », pas « Hagane no Renkinjutsushi ».


def _fma_items():
    return [
        {
            "id": 10,
            "title": "Hagane no Renkinjutsushi: FULLMETAL ALCHEMIST",
            "title_english": "Fullmetal Alchemist: Brotherhood",
            "description": "Two brothers search for a Philosopher's Stone.",
            "genres": ["Action"],
            "tags": ["Coming of Age", "Philosophy", "Alchemy"],
        },
        {
            "id": 11,
            "title": "Brotherhood of the Wolf",
            "description": "A brotherhood of hunters chases a beast; the brotherhood is torn.",
            "genres": ["Action"],
        },
        {
            "id": 12,
            "title": "Alchemist Diaries",
            "description": "An alchemist writes about alchemy every day, alchemist and alchemy.",
            "genres": ["Slice of Life"],
        },
    ]


def test_the_english_title_counts_as_a_quoted_title_too():
    idx = HybridSearchIndex()
    idx.initialize(_fma_items(), media_type="anime")

    results = idx.search(
        "pourquoi Fullmetal Alchemist: Brotherhood est-il si bien noté ?", limit=3
    )

    assert results[0]["title"].startswith("Hagane no Renkinjutsushi")


def test_tags_are_part_of_the_indexed_context():
    """« Philosophy » n'est ni dans le titre ni dans le synopsis de la fiche :
    seul l'en-tête de contexte peut le porter."""
    idx = HybridSearchIndex()
    idx.initialize(_fma_items(), media_type="anime")

    results = idx.search("philosophy", limit=3)

    assert results and results[0]["id"] == 10
