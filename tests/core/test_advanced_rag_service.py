from unittest.mock import MagicMock

from core.domain.services.advanced_rag_service import AdvancedRAGService


def test_hybrid_search_is_lexical_only_no_vector_search():
    # Mesuré le 2026-07-15 sur les vrais vecteurs de prod : la « moitié
    # sémantique » CLIP rendait une proximité VISUELLE de jaquette, hors sujet
    # thématique, et DÉGRADAIT un top lexical impeccable en fusion. hybrid_search
    # est donc lexical seul. On verrouille qu'il n'appelle AUCUNE recherche
    # vectorielle sur le dépôt -- sinon on réintroduit le bruit qu'on vient de
    # retirer.
    repo = MagicMock()
    service = AdvancedRAGService(repo, MagicMock())
    idx = MagicMock()
    idx.search.return_value = [{"id": 1, "title": "Death Note"}]
    service._get_or_create_index = MagicMock(return_value=idx)
    service._adjust_scores_cognitively = lambda docs, q, user_id=None: docs

    results = service.hybrid_search("a dark psychological thriller", "Anime", limit=10)

    assert [r["title"] for r in results] == ["Death Note"]
    idx.search.assert_called_once_with("a dark psychological thriller", limit=10)
    repo.search_media_items.assert_not_called()
    repo.search_by_vector.assert_not_called()


def test_rag_colbert_filtering():
    mock_repo = MagicMock()
    mock_llm = MagicMock()
    mock_colbert = MagicMock()

    # Simulate hybrid search returning 20 results
    mock_repo.load_catalog.return_value = {"db": []}

    service = AdvancedRAGService(mock_repo, mock_llm, colbert_adapter=mock_colbert)

    # Mock internal hybrid_search to return dummy docs
    dummy_docs = [{"id": i, "title": f"Doc {i}"} for i in range(20)]
    service.hybrid_search = MagicMock(return_value=dummy_docs)

    # Mock ColBERT to return top 5
    filtered_docs = dummy_docs[:5]
    for d in filtered_docs:
        d["colbert_score"] = 0.9
    mock_colbert.rank_documents.return_value = filtered_docs

    # Mock rerank_results
    service.rerank_results = MagicMock(return_value=filtered_docs)

    # Mock prompt_manager
    mock_prompt_mgr = MagicMock()
    mock_prompt_mgr.get_prompt.return_value = ("prompt", "sys")
    service.prompt_manager = mock_prompt_mgr

    service.generate_advanced_answer("test query", "Anime")

    # Verify ColBERT was called to filter down to 10 (or 5 in our mock) before rerank
    mock_colbert.rank_documents.assert_called_once_with("test query", dummy_docs)
    service.rerank_results.assert_called_once_with(
        "test query", filtered_docs, user_id=None
    )


def test_generate_holistic_answer():
    mock_repo = MagicMock()
    mock_llm = MagicMock()
    mock_neo4j = MagicMock()
    mock_neo4j.get_community_summary.return_value = "This is a community summary."
    mock_prompt_mgr = MagicMock()
    mock_prompt_mgr.get_prompt.return_value = ("prompt", "sys")

    service = AdvancedRAGService(
        mock_repo, mock_llm, neo4j_manager=mock_neo4j, prompt_manager=mock_prompt_mgr
    )

    # Should use the community summary instead of normal vector search
    service.generate_holistic_answer("What is the main theme?", "Anime", "Shonen")

    mock_neo4j.get_community_summary.assert_called_once_with("Anime", "Shonen")
    mock_llm.inference_engine.generate.assert_called_once()


def _catalog_service(catalogs):
    repo = MagicMock()
    repo.load_catalog.side_effect = lambda mt: {"db": catalogs.get(mt, [])}
    service = AdvancedRAGService(repo, MagicMock())
    service._adjust_scores_cognitively = lambda docs, q, user_id=None: docs
    return service


CATALOGS = {
    "Anime": [
        {"id": 1, "title": "Blue Lock", "description": "football"},
        {"id": 2, "title": "Monster", "description": "Tenma"},
    ],
    "Movie": [
        {"id": 1, "title": "Perfect Blue", "description": "Satoshi Kon, 1997"},
        {"id": 9, "title": "Monster", "description": "Kore-eda, 2023"},
        {"id": 10, "title": "Dark", "description": "série"},
    ],
    "Manga": [],
    "Game": [],
}


def test_a_title_cited_from_another_catalog_comes_first():
    """Prod, 2026-09-25 : « Qui a réalisé Perfect Blue ? » en mode Anime rendait
    Blue Lock et consorts ; le film vit dans Movie."""
    service = _catalog_service(CATALOGS)
    idx = MagicMock()
    idx.search.return_value = [{"id": 1, "title": "Blue Lock", "media_type": "Anime"}]
    service._get_or_create_index = MagicMock(return_value=idx)

    results = service.hybrid_search("Qui a réalisé Perfect Blue ?", "Anime", limit=5)

    assert [r["title"] for r in results] == ["Perfect Blue", "Blue Lock"]
    assert results[0]["media_type"] == "Movie"


def test_a_title_of_the_current_catalog_wins_over_other_catalogs():
    """« Monster » en mode Anime : l'anime d'Urasawa, pas le film de Kore-eda."""
    service = _catalog_service(CATALOGS)
    idx = MagicMock()
    idx.search.return_value = [{"id": 2, "title": "Monster", "media_type": "Anime"}]
    service._get_or_create_index = MagicMock(return_value=idx)

    results = service.hybrid_search("Pourquoi Monster est un chef-d'œuvre ?", "Anime")

    assert [r["title"] for r in results] == ["Monster"]


def test_short_titles_are_not_cited_across_catalogs():
    """« Dark » est un titre du catalogue Movie ; une question sur un thriller
    sombre ne le cite pas."""
    service = _catalog_service(CATALOGS)
    idx = MagicMock()
    idx.search.return_value = []
    service._get_or_create_index = MagicMock(return_value=idx)

    assert service.hybrid_search("un anime dark et psychologique", "Anime") == []


def test_an_unreadable_catalog_does_not_break_the_search():
    repo = MagicMock()
    repo.load_catalog.side_effect = RuntimeError("fichier absent")
    service = AdvancedRAGService(repo, MagicMock())
    service._adjust_scores_cognitively = lambda docs, q, user_id=None: docs
    idx = MagicMock()
    idx.search.return_value = [{"id": 1, "title": "Death Note"}]
    service._get_or_create_index = MagicMock(return_value=idx)

    assert service.hybrid_search("Death Note", "Anime") == [
        {"id": 1, "title": "Death Note"}
    ]


def test_the_medium_named_in_the_question_filters_other_catalogs():
    """« les jeux Persona » : pas le film de Bergman."""
    catalogs = {
        "Anime": [],
        "Movie": [{"id": 5, "title": "Persona", "description": "Bergman, 1966"}],
        "Game": [{"id": 7, "title": "Persona", "description": "Atlus"}],
    }
    service = _catalog_service(catalogs)
    assert [
        (r["media_type"], r["id"])
        for r in service._cited_elsewhere("Parle-moi des jeux Persona", "Anime")
    ] == [("Game", 7)]


def test_every_item_sharing_a_cited_title_is_kept():
    """Movie contient deux « One Piece » : l'anime de 1999 et la série de 2023."""
    catalogs = {
        "Anime": [],
        "Movie": [
            {"id": 1, "title": "One Piece", "year": "2023"},
            {"id": 2, "title": "One Piece", "year": "1999"},
        ],
    }
    service = _catalog_service(catalogs)
    hits = service._cited_elsewhere("Combien d'épisodes a One Piece ?", "Anime")
    assert sorted(r["id"] for r in hits) == [1, 2]
