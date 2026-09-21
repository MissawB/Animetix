from unittest.mock import MagicMock, patch

import pytest
from core.domain.entities.ai_schemas import (
    DebateOutcome,
    InferenceResponse,
    JudgeAction,
    RAGContext,
    RAGState,
    SearchPlan,
)
from core.domain.services.rag.processors.acquire_knowledge_processor import (
    AcquireKnowledgeProcessor,
)
from core.domain.services.rag.processors.fallback_rag_processor import (
    FallbackRagProcessor,
)
from core.domain.services.rag.processors.graph_explore_processor import (
    GraphExploreProcessor,
)
from core.domain.services.rag.processors.judge_processor import JudgeProcessor
from core.domain.services.rag.processors.research_processor import (
    ResearchProcessor,
)
from core.domain.services.rag.processors.saga_lookup_processor import (
    SagaLookupProcessor,
)
from core.domain.services.rag.processors.synthesize_processor import (
    SynthesizeProcessor,
)
from core.domain.services.rag.processors.vlm_rerank_processor import (
    VlmRerankProcessor,
)

from tests.helpers.async_stream import as_async_iter, collect_async, consume_aprocess


# 1. SagaLookupProcessor Tests
def test_saga_lookup_processor_success():
    mock_saga_agent = MagicMock()
    mock_saga_agent.lookup_saga.return_value = "One Piece"
    mock_saga_agent.get_saga_context.return_value = "One Piece global summary"

    processor = SagaLookupProcessor(mock_saga_agent)
    ctx = MagicMock(spec=RAGContext)
    ctx.query = "Who is Luffy?"
    ctx.truth_path = "initial text"
    ctx.plan = MagicMock(spec=SearchPlan)
    ctx.plan.requires_graph = False

    next_state, steps = consume_aprocess(processor, ctx)

    assert next_state == RAGState.RESEARCH
    assert ctx.saga_name == "One Piece"
    assert "### RÉSUMÉ GLOBAL DE LA SAGA (One Piece) ###" in ctx.truth_path
    assert "One Piece global summary" in ctx.truth_path
    mock_saga_agent.lookup_saga.assert_called_once_with(ctx.query)
    mock_saga_agent.get_saga_context.assert_called_once_with("One Piece")


def test_saga_lookup_processor_transitions_to_graph():
    mock_saga_agent = MagicMock()
    mock_saga_agent.lookup_saga.return_value = None

    processor = SagaLookupProcessor(mock_saga_agent)
    ctx = MagicMock(spec=RAGContext)
    ctx.query = "Who is Luffy?"
    ctx.plan = MagicMock(spec=SearchPlan)
    ctx.plan.requires_graph = True

    next_state, _ = consume_aprocess(processor, ctx)
    assert next_state == RAGState.GRAPH_EXPLORE


# 2. GraphExploreProcessor Tests
def test_graph_explore_processor_no_plan():
    processor = GraphExploreProcessor(None, None, None)
    ctx = MagicMock(spec=RAGContext)
    ctx.plan = None

    next_state, _ = consume_aprocess(processor, ctx)
    assert next_state == RAGState.PLAN


def test_graph_explore_processor_success():
    mock_partitioner = MagicMock()
    mock_partitioner.search_communities.return_value = [
        {
            "name": "Studio Ghibli",
            "summary": "Ghibli community",
            "entities": ["Miyazaki", "Totoro"],
        }
    ]
    mock_expert = MagicMock()
    mock_expert.generate_cypher.return_value = "MATCH (n) RETURN n"

    mock_neo4j = MagicMock()
    mock_neo4j.execute_read.return_value = "Neo4j Cypher Output"

    processor = GraphExploreProcessor(mock_partitioner, mock_expert, mock_neo4j)
    ctx = MagicMock(spec=RAGContext)
    ctx.query = "test"
    ctx.truth_path = ""
    ctx.plan = MagicMock(spec=SearchPlan)
    ctx.plan.reasoning = "test reasoning"

    next_state, _ = consume_aprocess(processor, ctx)

    assert next_state == RAGState.RESEARCH
    assert "### CONTEXTE GRAPHRAG (COMMUNAUTÉS THÉMATIQUES) ###" in ctx.truth_path
    assert "Studio Ghibli" in ctx.truth_path
    assert "Neo4j Cypher Output" in ctx.truth_path
    mock_partitioner.search_communities.assert_called_once()
    mock_expert.generate_cypher.assert_called_once()
    mock_neo4j.execute_read.assert_called_once_with("MATCH (n) RETURN n")


# 3. ResearchProcessor Tests
def test_research_processor_no_plan():
    processor = ResearchProcessor(None, None, None, None, None, None, None)
    ctx = MagicMock(spec=RAGContext)
    ctx.plan = None

    next_state, _ = consume_aprocess(processor, ctx)
    assert next_state == RAGState.PLAN


def test_research_processor_web_search():
    mock_planner = MagicMock()
    mock_web_search = MagicMock()
    mock_web_search.search.return_value = [
        {
            "title": "Web Title",
            "snippet": "Web content snippet",
            "url": "http://test.com",
        }
    ]
    mock_scout = MagicMock()
    mock_scout.find_truth_path.return_value = "Distilled Truth Path"

    processor = ResearchProcessor(
        planner=mock_planner,
        rag_service=MagicMock(),
        context_compressor=MagicMock(),
        retrieval_evaluator=MagicMock(),
        web_search=mock_web_search,
        scout=mock_scout,
        neo4j_manager=None,
    )

    ctx = MagicMock(spec=RAGContext)
    ctx.query = "Search query"
    ctx.truth_path = ""
    ctx.media_type = "Anime"
    ctx.plan = MagicMock(spec=SearchPlan)
    ctx.plan.requires_web = True
    ctx.plan.is_visual_query = False
    ctx.plan.optimized_query = "optimized query"
    ctx.plan.entities = []

    next_state, _ = consume_aprocess(processor, ctx)

    assert next_state == RAGState.SYNTHESIZE
    assert ctx.candidates == [
        {
            "title": "Web Title",
            "description": "Web content snippet",
            "image_url": "http://test.com",
        }
    ]
    assert "Distilled Truth Path" in ctx.truth_path
    mock_web_search.search.assert_called_once_with("optimized query")


# 4. SynthesizeProcessor Tests
def test_synthesize_processor_success():
    mock_synth = MagicMock()
    mock_synth.asynthesize_stream.side_effect = as_async_iter(
        [
            InferenceResponse(text="<thought>"),
            InferenceResponse(text="think"),
            InferenceResponse(text="</thought>"),
            InferenceResponse(text="Final"),
            InferenceResponse(text=" "),
            InferenceResponse(text="Answer"),
        ]
    )
    mock_xai = MagicMock()
    mock_xai.measure_confidence.return_value = {"confidence_score": 0.9}

    processor = SynthesizeProcessor(mock_synth, mock_xai)
    ctx = MagicMock(spec=RAGContext)
    ctx.query = "query"
    ctx.truth_path = "truth"
    ctx.thinking_budget = 100
    ctx.thinking_mode = "fast"
    ctx.correction_feedback = None
    ctx.knowledge_acquired = False
    ctx.language = "Français"
    ctx.use_slm = False

    next_state, steps = consume_aprocess(processor, ctx)

    assert next_state == RAGState.JUDGE
    assert ctx.full_answer == "Final Answer"
    # Verify thoughts were yielded
    thought_steps = [s for s in steps if s.get("type") == "thought"]
    assert any("think" in s.get("content") for s in thought_steps)


def _synth_ctx():
    ctx = MagicMock(spec=RAGContext)
    ctx.query = "query"
    ctx.truth_path = "truth"
    ctx.thinking_budget = 0
    ctx.thinking_mode = False
    ctx.correction_feedback = None
    ctx.knowledge_acquired = False
    ctx.language = "Français"
    ctx.use_slm = False
    return ctx


def _synth(texts):
    mock_synth = MagicMock()
    mock_synth.asynthesize_stream.side_effect = as_async_iter(
        [InferenceResponse(text=t) for t in texts]
    )
    return mock_synth


def test_synthesize_without_logprobs_does_not_summon_the_librarian():
    """Vu en prod le 2026-09-19 : le flux ne porte aucun logprob, donc
    `measure_confidence` rend son repli « 0,0 / default_fallback » — et le
    seuil de 0,6 envoyait CHAQUE requête complexe au Librarian, puis à une
    seconde synthèse que le visiteur lisait collée à la première. « Non
    mesuré » n'est pas « 0 » : sans mesure, on passe au Juge."""
    mock_xai = MagicMock()
    mock_xai.measure_confidence.return_value = {
        "confidence_score": 0.0,
        "is_reliable": False,
        "method": "default_fallback",
    }
    processor = SynthesizeProcessor(_synth(["Réponse"]), mock_xai)
    ctx = _synth_ctx()

    next_state, _ = consume_aprocess(processor, ctx)

    assert next_state == RAGState.JUDGE
    assert ctx.knowledge_acquired is False


def test_synthesize_with_a_real_low_confidence_still_summons_the_librarian():
    mock_xai = MagicMock()
    mock_xai.measure_confidence.return_value = {
        "confidence_score": 0.3,
        "is_reliable": False,
        "method": "real_logprobs",
    }
    processor = SynthesizeProcessor(_synth(["Réponse"]), mock_xai)
    ctx = _synth_ctx()

    next_state, _ = consume_aprocess(processor, ctx)

    assert next_state == RAGState.ACQUIRE_KNOWLEDGE
    assert ctx.knowledge_acquired is True


def test_every_synthesis_announces_itself_with_a_reset_before_its_first_token():
    """Le front concatène les `token` ; une nouvelle rédaction (Librarian,
    correction du Juge) doit remplacer la précédente, pas s'y coller."""
    mock_xai = MagicMock()
    mock_xai.measure_confidence.return_value = {"confidence_score": 0.9}
    processor = SynthesizeProcessor(_synth(["A", "B"]), mock_xai)
    ctx = _synth_ctx()
    ctx.correction_feedback = "DÉFAUT DÉTECTÉ"

    _, steps = consume_aprocess(processor, ctx)

    kinds = [st["type"] for st in steps]
    assert "reset" in kinds
    assert kinds.index("reset") < kinds.index("token")


def test_an_answer_written_entirely_inside_the_thought_tag_is_still_shown():
    """Vu en prod le 2026-09-20 (score 2 → thinking_mode, 903 s) : le modèle
    a ouvert `<thought>` et y a mis toute sa réponse, sans rien après la
    balise fermante ; le processeur cachait tout et le visiteur lisait une page
    vide. Ce que le modèle a écrit vaut mieux que rien : à défaut de texte hors
    balise, le contenu de la balise devient la réponse."""
    mock_xai = MagicMock()
    mock_xai.measure_confidence.return_value = {"confidence_score": 0.9}
    processor = SynthesizeProcessor(
        _synth(
            ["<thought>", "Monster est un manga ", "de Naoki Urasawa.", "</thought>"]
        ),
        mock_xai,
    )
    ctx = _synth_ctx()
    ctx.thinking_mode = True

    next_state, steps = consume_aprocess(processor, ctx)

    assert ctx.full_answer == "Monster est un manga de Naoki Urasawa."
    tokens = "".join(st["content"] for st in steps if st["type"] == "token")
    assert tokens == "Monster est un manga de Naoki Urasawa."
    assert next_state == RAGState.JUDGE


def test_an_unclosed_thought_tag_is_shown_too():
    mock_xai = MagicMock()
    mock_xai.measure_confidence.return_value = {"confidence_score": 0.9}
    processor = SynthesizeProcessor(
        _synth(["<thought>", "Réponse ", "sans fin"]), mock_xai
    )
    ctx = _synth_ctx()
    ctx.thinking_mode = True

    consume_aprocess(processor, ctx)

    assert ctx.full_answer == "Réponse sans fin"


def test_a_real_answer_after_the_closing_tag_keeps_the_thought_hidden():
    mock_xai = MagicMock()
    mock_xai.measure_confidence.return_value = {"confidence_score": 0.9}
    processor = SynthesizeProcessor(
        _synth(["<thought>", "je réfléchis", "</thought>", "Réponse."]), mock_xai
    )
    ctx = _synth_ctx()
    ctx.thinking_mode = True

    _, steps = consume_aprocess(processor, ctx)

    assert ctx.full_answer == "Réponse."
    assert "je réfléchis" not in "".join(
        st["content"] for st in steps if st["type"] == "token"
    )


def test_thought_tags_split_across_tokens_are_still_recognised():
    """Vu en prod le 2026-09-20 (révision 00146) : Ollama a rendu `</thought>`
    en plusieurs jetons (« </ », « thought », « > ») ; le processeur ne cherchait
    la balise que dans un jeton entier, restait « dans la pensée », et le
    visiteur a lu le raisonnement, un `</thought>` littéral, puis la réponse."""
    mock_xai = MagicMock()
    mock_xai.measure_confidence.return_value = {"confidence_score": 0.9}
    processor = SynthesizeProcessor(
        _synth(
            ["<th", "ought>", "je ré", "fléchis", "</", "thought", ">", "Rép", "onse."]
        ),
        mock_xai,
    )
    ctx = _synth_ctx()
    ctx.thinking_mode = True

    _, steps = consume_aprocess(processor, ctx)

    tokens = "".join(st["content"] for st in steps if st["type"] == "token")
    thoughts = "".join(
        st["content"]
        for st in steps
        if st["type"] == "thought" and not st["content"].startswith("[")
    )
    assert ctx.full_answer == "Réponse."
    assert tokens == "Réponse."
    assert "thought" not in tokens
    assert "je réfléchis" in thoughts


def test_text_before_and_after_the_tags_is_kept_whole():
    mock_xai = MagicMock()
    mock_xai.measure_confidence.return_value = {"confidence_score": 0.9}
    processor = SynthesizeProcessor(
        _synth(["Avant <thou", "ght>x</thought> après", " et fin."]), mock_xai
    )
    ctx = _synth_ctx()
    ctx.thinking_mode = True

    consume_aprocess(processor, ctx)

    assert ctx.full_answer == "Avant  après et fin."


def test_the_fallback_synthesis_announces_a_reset_too():
    mock_rag = MagicMock()
    mock_rag.hybrid_search.return_value = [{"title": "T", "description": "D"}]
    mock_inference = MagicMock()
    mock_inference.astream_generate.side_effect = as_async_iter(
        [InferenceResponse(text="ok")]
    )
    processor = FallbackRagProcessor(mock_rag, mock_inference, [])
    ctx = MagicMock(spec=RAGContext)
    ctx.query = "q"
    ctx.media_type = "Anime"
    ctx.language = "Français"

    _, steps = consume_aprocess(processor, ctx)

    kinds = [st["type"] for st in steps]
    assert kinds.index("reset") < kinds.index("token")


# 5. JudgeProcessor Tests
def test_judge_processor_approve():
    mock_debate = MagicMock()
    outcome = DebateOutcome(
        consensus_action=JudgeAction.APPROVE, final_reasoning="looks good", critiques={}
    )
    mock_debate.conduct_debate.return_value = outcome

    processor = JudgeProcessor(mock_debate)
    ctx = MagicMock(spec=RAGContext)
    ctx.query = "query"
    ctx.truth_path = "truth"
    ctx.full_answer = "answer"
    ctx.thinking_budget = 100
    ctx.thinking_mode = "fast"
    ctx.iteration = 1
    ctx.max_judge_cycles = None
    ctx.judge_cycles = 0

    next_state, _ = consume_aprocess(processor, ctx)

    assert next_state == RAGState.FINALIZE
    assert ctx.debate_outcome == outcome


def _judge_ctx(answer="answer"):
    ctx = MagicMock(spec=RAGContext)
    ctx.query = "query"
    ctx.truth_path = "x" * 300
    ctx.full_answer = answer
    ctx.thinking_budget = 0
    ctx.thinking_mode = False
    ctx.knowledge_acquired = False
    ctx.iteration = 1
    ctx.max_judge_cycles = None
    ctx.judge_cycles = 0
    return ctx


def _judge(action):
    mock_debate = MagicMock()
    mock_debate.conduct_debate.return_value = DebateOutcome(
        consensus_action=action, final_reasoning="r", critiques={}
    )
    return JudgeProcessor(mock_debate)


@pytest.mark.parametrize("action", [JudgeAction.RESEARCH_MORE, JudgeAction.REWRITE])
def test_judge_delivers_the_answer_in_hand_when_no_time_is_left_for_another_cycle(
    action,
):
    """Vu en prod le 2026-09-20 : Juge → RESEARCH_MORE → recherche → seconde
    synthèse, coupé à 903 s par le délai de requête (900 s), page vide, alors
    qu'une réponse était rédigée depuis la 8e minute. Sous budget, quand il ne
    reste pas de quoi payer un cycle recherche + synthèse du 27B, la réponse
    en main est livrée, et la pensée le dit."""
    from core.domain.services.rag.processors import judge_processor as jp

    with patch.object(jp, "remaining_seconds", return_value=120.0):
        next_state, steps = consume_aprocess(_judge(action), _judge_ctx())

    assert next_state == RAGState.FINALIZE
    assert any(
        st["type"] == "thought" and "temps" in st["content"].lower() for st in steps
    )


def test_judge_still_loops_when_time_allows():
    from core.domain.services.rag.processors import judge_processor as jp

    with patch.object(jp, "remaining_seconds", return_value=600.0):
        next_state, _ = consume_aprocess(
            _judge(JudgeAction.RESEARCH_MORE), _judge_ctx()
        )
    assert next_state == RAGState.RESEARCH


def test_judge_keeps_its_old_behaviour_outside_any_budget():
    from core.domain.services.rag.processors import judge_processor as jp

    with patch.object(jp, "remaining_seconds", return_value=None):
        next_state, _ = consume_aprocess(
            _judge(JudgeAction.RESEARCH_MORE), _judge_ctx()
        )
    assert next_state == RAGState.RESEARCH


def test_judge_does_not_deliver_an_empty_answer_even_when_time_is_short():
    from core.domain.services.rag.processors import judge_processor as jp

    with patch.object(jp, "remaining_seconds", return_value=120.0):
        next_state, _ = consume_aprocess(
            _judge(JudgeAction.RESEARCH_MORE), _judge_ctx(answer="   ")
        )
    assert next_state == RAGState.RESEARCH


@pytest.mark.parametrize(
    "action", [JudgeAction.RESEARCH_MORE, JudgeAction.REWRITE, JudgeAction.REPLAN]
)
def test_judge_delivers_after_its_only_cycle_when_the_flow_is_capped(action):
    """Tranché le 2026-09-21 : en direct, un seul cycle Juge. Sur ce L4 une
    question « score 2 » coûte deux synthèses du 27B plus un débat, 10 à
    15 min ; le second cycle n'a jamais montré de gain mesuré. Quand la vue
    plafonne à un cycle, la réponse en main est livrée telle quelle, avec la
    pensée qui le dit — même s'il reste tout le temps du monde."""
    from core.domain.services.rag.processors import judge_processor as jp

    ctx = _judge_ctx()
    ctx.max_judge_cycles = 1
    with patch.object(jp, "remaining_seconds", return_value=800.0):
        next_state, steps = consume_aprocess(_judge(action), ctx)

    assert next_state == RAGState.FINALIZE
    assert ctx.judge_cycles == 1
    assert any(
        st["type"] == "thought" and "cycle" in st["content"].lower() for st in steps
    )


def test_judge_counts_its_cycles_and_loops_below_the_cap():
    from core.domain.services.rag.processors import judge_processor as jp

    ctx = _judge_ctx()
    ctx.max_judge_cycles = 2
    with patch.object(jp, "remaining_seconds", return_value=800.0):
        next_state, _ = consume_aprocess(_judge(JudgeAction.RESEARCH_MORE), ctx)
    assert next_state == RAGState.RESEARCH
    assert ctx.judge_cycles == 1


def test_judge_keeps_looking_when_capped_but_no_answer_is_in_hand():
    from core.domain.services.rag.processors import judge_processor as jp

    ctx = _judge_ctx(answer="   ")
    ctx.max_judge_cycles = 1
    with patch.object(jp, "remaining_seconds", return_value=800.0):
        next_state, _ = consume_aprocess(_judge(JudgeAction.RESEARCH_MORE), ctx)
    assert next_state == RAGState.RESEARCH


# 6. FallbackRagProcessor Tests
def test_fallback_rag_processor():
    mock_rag = MagicMock()
    mock_rag.hybrid_search.return_value = [
        {"title": "Fallback Title", "description": "Fallback Description"}
    ]
    mock_inference = MagicMock()
    mock_inference.astream_generate.side_effect = as_async_iter(
        [
            InferenceResponse(text="Fallback"),
            InferenceResponse(text=" "),
            InferenceResponse(text="Result"),
        ]
    )

    processor = FallbackRagProcessor(
        mock_rag, mock_inference, [{"primary_keywords": ["test"], "fact": "Rule Fact"}]
    )
    ctx = MagicMock(spec=RAGContext)
    ctx.query = "test query"
    ctx.media_type = "Anime"
    ctx.language = "Français"

    next_state, steps = consume_aprocess(processor, ctx)

    assert next_state == RAGState.FINALIZE
    assert ctx.full_answer == "Fallback Result"
    mock_rag.hybrid_search.assert_called_once_with("test query", "Anime")
    mock_inference.astream_generate.assert_called_once()


@pytest.mark.parametrize("language", ["Français", "English"])
def test_fallback_prompt_forbids_markdown_like_the_yaml_templates(language):
    """Le repli est le chemin des requêtes SIMPLE (vu en prod le 2026-09-19 :
    « Semantic Router → FALLBACK_RAG »), donc ce que le visiteur lit le plus
    souvent — et son invite vit ici, pas dans prompts.yaml. Même consigne que
    `tests/core/test_visitor_facing_prompts_form.py` : le front affiche le
    texte brut, gras, titres et listes apparaîtraient tels quels."""
    mock_rag = MagicMock()
    mock_rag.hybrid_search.return_value = [{"title": "T", "description": "D"}]
    mock_inference = MagicMock()
    mock_inference.astream_generate.side_effect = as_async_iter(
        [InferenceResponse(text="ok")]
    )
    processor = FallbackRagProcessor(mock_rag, mock_inference, [])
    ctx = MagicMock(spec=RAGContext)
    ctx.query = "q"
    ctx.media_type = "Anime"
    ctx.language = language

    consume_aprocess(processor, ctx)

    prompt, system = mock_inference.astream_generate.call_args.args[:2]
    text = prompt + system
    for marker in (
        ("FORME", "gras", "titre", "liste")
        if language == "Français"
        else ("FORM", "bold", "heading", "list")
    ):
        assert marker in text, f"{language} : la consigne ne nomme pas « {marker} »"
    assert "**" in text and "#" in text


# 7. VlmRerankProcessor Tests
def test_vlm_rerank_processor_no_images():
    processor = VlmRerankProcessor(MagicMock(), MagicMock())
    ctx = MagicMock(spec=RAGContext)
    ctx.candidates = [{"title": "No Image candidate"}]

    next_state, _ = consume_aprocess(processor, ctx)
    assert next_state == RAGState.SYNTHESIZE


def test_vlm_rerank_processor_success():
    mock_pm = MagicMock()
    mock_pm.get_prompt.return_value = ("prompt text", "system prompt")
    mock_inference = MagicMock()
    mock_inference.visual_rerank.return_value = [{"index": 0, "score": 0.85}]

    processor = VlmRerankProcessor(mock_pm, mock_inference)
    ctx = MagicMock(spec=RAGContext)
    ctx.query = "query"
    ctx.truth_path = ""
    ctx.candidates = [{"title": "Candidate 1", "image": "http://img.com/1"}]

    next_state, _ = consume_aprocess(processor, ctx)

    assert next_state == RAGState.SYNTHESIZE
    assert "Candidate 1 (Score Visuel: 0.85)" in ctx.truth_path


# 8. AcquireKnowledgeProcessor Tests
def test_acquire_knowledge_processor_gap_found():
    mock_librarian = MagicMock()
    mock_librarian.identify_gap.return_value = {
        "query": "Gap Query",
        "source_type": "web",
    }
    mock_librarian.fetch_data.return_value = "Fresh Gap Knowledge"

    processor = AcquireKnowledgeProcessor(mock_librarian)
    ctx = MagicMock(spec=RAGContext)
    ctx.query = "query"
    ctx.truth_path = ""

    next_state, _ = consume_aprocess(processor, ctx)

    assert next_state == RAGState.SYNTHESIZE
    assert ctx.knowledge_acquired is True
    assert "Fresh Gap Knowledge" in ctx.truth_path


# 9. Bilingual / Language Tests
def test_rag_context_language():
    from core.domain.entities.ai_schemas import RAGContext  # noqa: E402

    ctx = RAGContext(query="test", media_type="Anime")
    assert ctx.language == "Français"

    ctx_en = RAGContext(query="test", media_type="Anime", language="English")
    assert ctx_en.language == "English"


@pytest.mark.integration  # drives the full agentic RAG service against a live engine (no ollama in CI)
def test_agentic_rag_service_propagates_language(monkeypatch):
    from unittest.mock import MagicMock  # noqa: E402

    from tests.helpers.agentic_rag_factory import (  # noqa: E402
        build_test_agentic_rag_service,
    )

    # Mock dependencies
    mock_engine = MagicMock()
    mock_rag = MagicMock()
    mock_search = MagicMock()
    mock_prompt = MagicMock()
    mock_llm = MagicMock()
    mock_orch = MagicMock()

    service = build_test_agentic_rag_service(
        inference_engine=mock_engine,
        rag_service=mock_rag,
        web_search=mock_search,
        prompt_manager=mock_prompt,
        llm_service=mock_llm,
        workflow_orchestrator=mock_orch,
    )

    # Mock semantic router to trigger standard flow
    service.semantic_router.classify = MagicMock(return_value="COMPLEX")
    service._assess_complexity = MagicMock(return_value=(1000, 2))
    service._check_cache = MagicMock(return_value=None)
    service._get_memories = MagicMock(return_value="")

    # Intercept arun_workflow to verify context language
    async def mock_arun_workflow(ctx, xai_collector=None):
        assert ctx.language == "English"
        for _ in []:
            yield _

    service.orchestrator = MagicMock()
    service.orchestrator.processors = {}
    service.orchestrator.arun_workflow.side_effect = mock_arun_workflow

    # Run stream
    collect_async(
        service.aplan_and_solve_stream("Who is Naruto?", "Anime", language="English")
    )


def test_fallback_processor_english():
    from unittest.mock import MagicMock  # noqa: E402

    from core.domain.entities.ai_schemas import RAGContext  # noqa: E402
    from core.domain.services.rag.processors.fallback_rag_processor import (  # noqa: E402
        FallbackRagProcessor,
    )

    mock_rag = MagicMock()
    mock_rag.hybrid_search.return_value = [{"title": "Title", "description": "Desc"}]
    mock_engine = MagicMock()
    mock_engine.astream_generate.side_effect = as_async_iter(
        [InferenceResponse(text="Answer")]
    )

    processor = FallbackRagProcessor(mock_rag, mock_engine, [])
    ctx = RAGContext(query="What is Naruto?", media_type="Anime", language="English")

    collect_async(processor.aprocess(ctx))

    mock_engine.astream_generate.assert_called_once()
    args = mock_engine.astream_generate.call_args[0]
    assert "Answer the following question" in args[0]
    assert "You are an expert assistant" in args[1]


@pytest.mark.asyncio
async def test_response_synthesizer_respects_language():
    """La langue demandee doit atteindre le gestionnaire de prompts.

    Cette assertion existait sur `synthesize_stream`, la variante synchrone,
    supprimee le 2026-08-15 faute d'appelant en production. Elle ne portait pas
    sur le streaming mais sur la propagation de `language` : la reecrire sur la
    variante async conserve la couverture au lieu de la perdre avec le code
    mort.
    """
    from unittest.mock import MagicMock  # noqa: E402

    from core.domain.services.rag.agents.synthesizer import (  # noqa: E402
        ResponseSynthesizer,
    )

    async def _astream(*args, **kwargs):
        yield InferenceResponse(text="ok")

    mock_engine = MagicMock()
    mock_engine.astream_generate.side_effect = _astream
    mock_prompt_mgr = MagicMock()
    mock_prompt_mgr.get_prompt.return_value = ("formatted_prompt", "system_prompt")

    synthesizer = ResponseSynthesizer(mock_engine, mock_prompt_mgr)
    async for _ in synthesizer.asynthesize_stream(
        "query", "context", language="English"
    ):
        pass

    mock_prompt_mgr.get_prompt.assert_called_with(
        "synthesizer_final",
        query="query",
        context="context",
        feedback=None,
        language="English",
        thinking_instruction="",
    )


@pytest.mark.asyncio
async def test_synthesizer_asks_for_a_thought_tag_only_in_thinking_mode():
    """Vu en prod le 2026-09-20 : le gabarit disait « Si `thinking_mode` est
    activé, commence par `<thought>` » — le modèle ne sait pas si le mode est
    activé, le fine-tune obéissait une fois sur trois, et quand il mettait toute
    sa réponse dans la balise, le processeur la cachait : page vide. La consigne
    n'est envoyée que si le mode est réellement actif."""
    from core.domain.services.rag.agents.synthesizer import ResponseSynthesizer

    mock_engine = MagicMock()
    mock_engine.astream_generate.side_effect = as_async_iter([])
    mock_prompt_mgr = MagicMock()
    mock_prompt_mgr.get_prompt.return_value = ("p", "s")
    synthesizer = ResponseSynthesizer(mock_engine, mock_prompt_mgr)

    async for _ in synthesizer.asynthesize_stream("q", "c", thinking_mode=True):
        pass
    sent = mock_prompt_mgr.get_prompt.call_args.kwargs["thinking_instruction"]
    assert "<thought>" in sent and "</thought>" in sent

    async for _ in synthesizer.asynthesize_stream("q", "c", thinking_mode=False):
        pass
    assert mock_prompt_mgr.get_prompt.call_args.kwargs["thinking_instruction"] == ""
