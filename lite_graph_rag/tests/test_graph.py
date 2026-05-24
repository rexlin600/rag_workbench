"""
Tests for lite_graph_rag.graph (LangGraph DAG)
"""
from __future__ import annotations

import pytest
from unittest.mock import AsyncMock, MagicMock, patch

from lite_graph_rag.graph.graph import build_rag_graph
from lite_graph_rag.graph.state import RAGState
from lite_graph_rag.config.resolver import QAConfigResolver, ResolvedQAConfig
from lite_graph_rag.config.sections import MemoryConfig, RetrievalConfig, AnswerLLMConfig


def make_resolved_config(**kwargs):
    """Create a minimal ResolvedQAConfig for testing."""
    from lite_graph_rag.config.sections import MemoryConfig, RetrievalConfig, AnswerLLMConfig

    memory_config = MemoryConfig(
        enabled=False,  # Disable memory for simpler tests
        related_top_n=3,
        scan_limit_turns=3,
        denoise_enabled=True,
        dedup_threshold=0.9,
        relevance_min_score=0.0,
    )
    retrieval_config = RetrievalConfig(
        retrieve_n=100,
        top_k=10,
        similarity_threshold=0.0,
        enable_rerank=False,
        rerank_top_n=5,
        rerank_threshold=0.0,
        enable_bm25=False,
        query_expansion_enabled=False,
        query_expansion_count=2,
    )
    answer_llm_config = AnswerLLMConfig(
        llm_config_id=None,
        llm_parameters={},
        prompt_template_mode="system",
    )

    return ResolvedQAConfig(
        answer_llm_config=answer_llm_config,
        evaluation_llm_config=answer_llm_config,
        retrieval_config=retrieval_config,
        memory_config=memory_config,
        prompt_template=None,
        evaluation_prompt_template=None,
        answer_llm=None,
        evaluation_llm=None,
        summary_llm=None,
        rewrite_llm=None,
        summary_scene=None,
        rewrite_scene=None,
        rerank_model=None,
    )


class TestRagGraphBuild:
    def test_graph_builds_successfully(self, mock_search_fn):
        """build_rag_graph should return a compiled graph."""
        resolved = make_resolved_config()
        config_resolver = MagicMock()
        config_resolver.resolve = MagicMock(return_value=resolved)

        graph = build_rag_graph(
            config_resolver=config_resolver,
            search_fn=mock_search_fn,
        )
        assert graph is not None

    def test_graph_has_correct_nodes(self, mock_search_fn):
        """Compiled graph should contain all expected nodes."""
        resolved = make_resolved_config()
        config_resolver = MagicMock()
        config_resolver.resolve = MagicMock(return_value=resolved)

        graph = build_rag_graph(
            config_resolver=config_resolver,
            search_fn=mock_search_fn,
        )
        # Check that graph has nodes (LangGraph compiled graph)
        graph_def = graph.get_graph()
        node_names = list(graph_def.nodes.keys())
        assert "resolve_config" in node_names
        assert "classify_intent" in node_names
        assert "build_memory" in node_names
        assert "retrieve" in node_names
        assert "complete" in node_names


class TestRagIntentRouting:
    async def test_rag_intent_full_path(self, mock_search_fn):
        """RAG intent should go through full retrieval path."""
        resolved = make_resolved_config()
        config_resolver = MagicMock()
        config_resolver.resolve = MagicMock(return_value=resolved)

        # classify_fn returns "rag"
        async def classify_fn(question, llm_config, llm_params):
            return "rag"

        graph = build_rag_graph(
            config_resolver=config_resolver,
            search_fn=mock_search_fn,
            classify_fn=classify_fn,
        )

        result = await graph.ainvoke({"question": "如何退款？"})

        assert result.get("intent") == "rag"
        assert result.get("search_results") is not None
        # Should have results (not early return)
        search_results = result.get("search_results")
        if search_results:
            assert len(getattr(search_results, "results", []) or []) > 0

    async def test_chitchat_intent_early_return(self, mock_search_fn):
        """Chitchat intent should return early without retrieval."""
        resolved = make_resolved_config()
        config_resolver = MagicMock()
        config_resolver.resolve = MagicMock(return_value=resolved)

        async def classify_fn(question, llm_config, llm_params):
            return "chitchat"

        graph = build_rag_graph(
            config_resolver=config_resolver,
            search_fn=mock_search_fn,
            classify_fn=classify_fn,
        )

        result = await graph.ainvoke({"question": "你好"})

        assert result.get("intent") == "chitchat"
        assert result.get("early_answer") is not None
        assert result.get("early_reason") == "chitchat"
        # Search should NOT have been called (no search_results set)
        assert result.get("search_results") is None

    async def test_out_of_scope_intent_early_return(self, mock_search_fn):
        """Out-of-scope intent should return early without retrieval."""
        resolved = make_resolved_config()
        config_resolver = MagicMock()
        config_resolver.resolve = MagicMock(return_value=resolved)

        async def classify_fn(question, llm_config, llm_params):
            return "out_of_scope"

        graph = build_rag_graph(
            config_resolver=config_resolver,
            search_fn=mock_search_fn,
            classify_fn=classify_fn,
        )

        result = await graph.ainvoke({"question": "谁会赢得世界杯？"})

        assert result.get("intent") == "out_of_scope"
        assert result.get("early_answer") is not None
        assert result.get("early_reason") == "out_of_scope"

    async def test_empty_question_does_not_crash(self, mock_search_fn):
        """Empty question should not crash the graph."""
        resolved = make_resolved_config()
        config_resolver = MagicMock()
        config_resolver.resolve = MagicMock(return_value=resolved)

        graph = build_rag_graph(
            config_resolver=config_resolver,
            search_fn=mock_search_fn,
        )

        # Should not raise
        result = await graph.ainvoke({"question": ""})
        assert result is not None

    async def test_no_retrieval_hit_returns_early(self, mock_empty_search_fn):
        """When search returns no results, early_reason should be no_retrieval_hit."""
        resolved = make_resolved_config()
        config_resolver = MagicMock()
        config_resolver.resolve = MagicMock(return_value=resolved)

        graph = build_rag_graph(
            config_resolver=config_resolver,
            search_fn=mock_empty_search_fn,
        )

        result = await graph.ainvoke({"question": "非常晦涩的问题"})

        assert result.get("early_reason") == "no_retrieval_hit"
        assert result.get("early_answer") is not None


class TestRagGraphRouting:
    async def test_graph_default_intent_is_rag(self, mock_search_fn):
        """Without classify_fn, default intent should be rag."""
        resolved = make_resolved_config()
        config_resolver = MagicMock()
        config_resolver.resolve = MagicMock(return_value=resolved)

        graph = build_rag_graph(
            config_resolver=config_resolver,
            search_fn=mock_search_fn,
            classify_fn=None,  # No classifier = default rag
        )

        result = await graph.ainvoke({"question": "测试问题"})
        assert result.get("intent") == "rag"
