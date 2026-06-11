import asyncio
import pytest
from unittest.mock import MagicMock, AsyncMock, patch


class TestClassifyIntentNode:
    def test_classify_intent_rag_returns_no_early_answer(self):
        async def _run():
            from graphrag_app.graph.nodes import classify_intent

            mock_service = MagicMock()
            mock_service._classify_intent = AsyncMock(return_value="rag")

            mock_config = MagicMock()
            mock_config.fast_llm = MagicMock()
            mock_config.fast_llm_config = MagicMock()
            mock_config.fast_llm_config.llm_parameters = {}

            state = {"question": "What is RAG?", "config": mock_config}
            result = await classify_intent(state, service=mock_service)

            assert result["intent"] == "rag"
            assert result["early_answer"] is None
            assert result["query_text"] == "What is RAG?"

        asyncio.get_event_loop().run_until_complete(_run())

    def test_classify_intent_chitchat_sets_early_answer(self):
        async def _run():
            from graphrag_app.graph.nodes import classify_intent

            mock_service = MagicMock()
            mock_service._classify_intent = AsyncMock(return_value="chitchat")

            mock_config = MagicMock()
            mock_config.fast_llm = MagicMock()
            mock_config.fast_llm_config = MagicMock()
            mock_config.fast_llm_config.llm_parameters = {}

            state = {"question": "Hello!", "config": mock_config}
            result = await classify_intent(state, service=mock_service)

            assert result["intent"] == "chitchat"
            assert result["early_answer"] is not None
            assert result["early_reason"] == "chitchat"

        asyncio.get_event_loop().run_until_complete(_run())

    def test_classify_intent_out_of_scope_sets_early_answer(self):
        async def _run():
            from graphrag_app.graph.nodes import classify_intent

            mock_service = MagicMock()
            mock_service._classify_intent = AsyncMock(return_value="out_of_scope")

            mock_config = MagicMock()
            mock_config.fast_llm = MagicMock()
            mock_config.fast_llm_config = MagicMock()
            mock_config.fast_llm_config.llm_parameters = {}

            state = {"question": "What is the weather?", "config": mock_config}
            result = await classify_intent(state, service=mock_service)

            assert result["intent"] == "out_of_scope"
            assert result["early_answer"] is not None

        asyncio.get_event_loop().run_until_complete(_run())


class TestRewriteQueryNode:
    def test_rewrite_query_changed(self):
        async def _run():
            from graphrag_app.graph.nodes import rewrite_query

            mock_service = MagicMock()
            mock_service._rewrite_query = AsyncMock(return_value="rewritten query")
            mock_service._load_session_preferences = AsyncMock(return_value=[])

            mock_config = MagicMock()
            mock_config.fast_llm = MagicMock()
            mock_config.fast_llm_config = MagicMock()
            mock_config.fast_llm_config.llm_parameters = {}
            mock_config.rewrite_scene = None

            mock_request = MagicMock()
            mock_request.session_id = "test-session"

            state = {
                "question": "original question",
                "config": mock_config,
                "memory_context": "",
            }
            result = await rewrite_query(state, service=mock_service, session=MagicMock(), request=mock_request)

            assert result["query_text"] == "rewritten query"
            assert result["rewrite_applied"] is True

        asyncio.get_event_loop().run_until_complete(_run())

    def test_rewrite_query_unchanged(self):
        async def _run():
            from graphrag_app.graph.nodes import rewrite_query

            mock_service = MagicMock()
            mock_service._rewrite_query = AsyncMock(return_value="original question")
            mock_service._load_session_preferences = AsyncMock(return_value=[])

            mock_config = MagicMock()
            mock_config.fast_llm = MagicMock()
            mock_config.fast_llm_config = MagicMock()
            mock_config.fast_llm_config.llm_parameters = {}
            mock_config.rewrite_scene = None

            mock_request = MagicMock()
            mock_request.session_id = None

            state = {
                "question": "original question",
                "config": mock_config,
                "memory_context": "",
            }
            result = await rewrite_query(state, service=mock_service, session=MagicMock(), request=mock_request)

            assert result["rewrite_applied"] is False

        asyncio.get_event_loop().run_until_complete(_run())


class TestCompleteNode:
    def test_complete_returns_empty_dict(self):
        async def _run():
            from graphrag_app.graph.nodes import complete

            mock_results = MagicMock()
            mock_results.results = ["r1", "r2"]
            state = {"search_results": mock_results, "search_time": 0.5}
            result = await complete(state)
            assert result == {}

        asyncio.get_event_loop().run_until_complete(_run())


class TestCheckRetrievalHit:
    def test_no_hit_returns_early_return(self):
        async def _run():
            from graphrag_app.graph.nodes import check_retrieval_hit
            state = {"early_reason": "no_retrieval_hit"}
            result = await check_retrieval_hit(state)
            assert result == "early_return"

        asyncio.get_event_loop().run_until_complete(_run())

    def test_has_results_returns_generate(self):
        async def _run():
            from graphrag_app.graph.nodes import check_retrieval_hit
            state = {"early_reason": None}
            result = await check_retrieval_hit(state)
            assert result == "generate"

        asyncio.get_event_loop().run_until_complete(_run())


class TestInjectParentNode:
    def _make_state(self, enable_parent_context=True, results=None):
        mock_config = MagicMock()
        mock_config.retrieval_config.enable_parent_context = enable_parent_context
        mock_config.retrieval_config.enable_rerank = False
        mock_config.retrieval_config.top_k = 5
        mock_config.retrieval_config.rerank_top_n = 3
        mock_config.retrieval_config.parent_max_tokens = 8000
        mock_config.rerank_model = None
        mock_config.answer_llm = MagicMock(provider="alibaba", model_name="qwen-max")

        from graphrag_app.services.retrieval.search_types import (
            VectorSearchResponseData,
            VectorSearchResultItem,
        )
        if results is None:
            results = [VectorSearchResultItem(id="r1", content="c", score=0.9, rank=1)]
        search_results = VectorSearchResponseData(results=results, total=len(results))
        return {
            "config": mock_config,
            "search_results": search_results,
            "trace_id": "t-1",
        }

    def test_disabled_returns_empty(self):
        async def _run():
            from graphrag_app.graph.nodes import inject_parent
            state = self._make_state(enable_parent_context=False)
            result = await inject_parent(
                state, service=MagicMock(), session=MagicMock(), request=MagicMock()
            )
            assert result == {}

        asyncio.get_event_loop().run_until_complete(_run())

    def test_empty_results_returns_empty(self):
        async def _run():
            from graphrag_app.graph.nodes import inject_parent
            state = self._make_state(results=[])
            result = await inject_parent(
                state, service=MagicMock(), session=MagicMock(), request=MagicMock()
            )
            assert result == {}

        asyncio.get_event_loop().run_until_complete(_run())

    def test_enabled_replaces_results_and_writes_stats(self):
        async def _run():
            from unittest.mock import patch
            from graphrag_app.graph.nodes import inject_parent

            state = self._make_state()
            new_results = ["parent1", "parent2"]
            stats = {"parent_context_applied": True, "injected": 2}

            with patch(
                "graphrag_app.services.retrieval.parent_context_service.ParentContextService.inject",
                new=AsyncMock(return_value=(new_results, stats)),
            ):
                result = await inject_parent(
                    state, service=MagicMock(), session=MagicMock(), request=MagicMock()
                )

            assert result["parent_stats"] == stats
            assert result["search_results"].results == new_results
            assert result["search_results"].total == 2

        asyncio.get_event_loop().run_until_complete(_run())

    def test_graph_topology_contains_inject_parent(self):
        from graphrag_app.graph.graph import build_rag_graph

        graph = build_rag_graph(session=None, service=None, request=None)
        nodes = set(graph.get_graph().nodes.keys())
        assert "inject_parent" in nodes
