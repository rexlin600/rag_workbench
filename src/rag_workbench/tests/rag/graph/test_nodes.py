import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

from rag_workbench.rag.services.chat.query_plan import QueryPlan
from rag_workbench.tests.rag.graph.conftest import without_trace as _without_trace


class TestResolveConfigNode:
    def test_selects_enabled_answer_llm_by_config_id(self):
        async def _run():
            from rag_workbench.rag.graph.nodes import resolve_config
            from rag_workbench.rag.services.configuration.qa_config_resolver import (
                ResolvedQAConfig,
            )
            from rag_workbench.schemas.configuration.dto.qa_config_sections_dto import (
                AnswerLLMConfig,
                IntentLLMConfig,
                MemoryConfig,
                RetrievalConfig,
            )

            selected_llm = SimpleNamespace(
                id=7,
                provider="openai",
                model_name="gpt-selected",
                supports_reasoning=False,
            )
            base = ResolvedQAConfig(
                answer_llm_config=AnswerLLMConfig(
                    llm_config_id=1,
                    llm_parameters={"provider_extra": {"old": True}},
                    prompt_template_id=11,
                ),
                intent_llm_config=IntentLLMConfig(),
                retrieval_config=RetrievalConfig(),
                memory_config=MemoryConfig(),
                prompt_template=SimpleNamespace(id=11),
                answer_llm=SimpleNamespace(id=1),
                intent_llm=None,
                summary_llm=None,
                rewrite_llm=None,
                summary_scene=None,
                rewrite_scene=None,
                rerank_model=None,
            )
            request = SimpleNamespace(
                answer_llm_config_id=7,
                thinking_enabled=None,
                llm_provider=None,
                llm_model=None,
                top_k=5,
                threshold=None,
                rerank_provider=None,
                rerank_model=None,
                force_rag=False,
                prompt_template_id=None,
                prompt_template_mode="system",
            )

            with patch(
                "rag_workbench.rag.graph.nodes.QAConfigResolver.resolve_active",
                AsyncMock(return_value=base),
            ), patch(
                "rag_workbench.rag.graph.nodes.LLMConfigService.get_by_id",
                AsyncMock(return_value=selected_llm),
            ):
                result = _without_trace(
                    await resolve_config({}, session=MagicMock(), request=request)
                )

            resolved = result["config"]
            assert resolved.answer_llm is selected_llm
            assert resolved.answer_llm_config.llm_config_id == 7
            assert resolved.answer_llm_config.llm_parameters == {}
            assert resolved.prompt_template.id == 11

        asyncio.get_event_loop().run_until_complete(_run())


class TestClassifyIntentNode:
    def test_classify_intent_rag_returns_no_early_answer(self):
        async def _run():
            from rag_workbench.rag.graph.nodes import classify_intent

            mock_service = MagicMock()
            mock_service._classify_intent = AsyncMock(return_value="rag")

            mock_config = MagicMock()
            mock_config.intent_llm = MagicMock()
            mock_config.intent_llm_config = MagicMock(llm_parameters={})
            mock_config.intent_prompt_template = MagicMock()

            state = {"question": "What is RAG?", "config": mock_config}
            result = await classify_intent(state, service=mock_service)

            assert result["intent"] == "rag"
            assert result["early_answer"] is None
            assert result["query_text"] == "What is RAG?"

        asyncio.get_event_loop().run_until_complete(_run())

    def test_classify_intent_quick_reply_defers_generation(self):
        async def _run():
            from rag_workbench.rag.graph.nodes import classify_intent

            mock_service = MagicMock()
            mock_service._classify_intent = AsyncMock(return_value="quick_reply")

            mock_config = MagicMock()
            mock_config.intent_llm = MagicMock()
            mock_config.intent_llm_config = MagicMock(llm_parameters={})
            mock_config.intent_prompt_template = MagicMock()

            state = {"question": "Hello!", "config": mock_config}
            result = await classify_intent(state, service=mock_service)

            assert result["intent"] == "quick_reply"
            assert result["early_answer"] is None
            assert result["early_reason"] is None

        asyncio.get_event_loop().run_until_complete(_run())

    def test_classify_intent_never_embeds_fixed_answer(self):
        async def _run():
            from rag_workbench.rag.graph.nodes import classify_intent

            mock_service = MagicMock()
            mock_service._classify_intent = AsyncMock(return_value="quick_reply")

            mock_config = MagicMock()
            mock_config.intent_llm = MagicMock()
            mock_config.intent_llm_config = MagicMock(llm_parameters={})
            mock_config.intent_prompt_template = MagicMock()

            state = {"question": "What is the weather?", "config": mock_config}
            result = await classify_intent(state, service=mock_service)

            assert result["intent"] == "quick_reply"
            assert result["early_answer"] is None
            assert result["early_reason"] is None

        asyncio.get_event_loop().run_until_complete(_run())


class TestRewriteQueryNode:
    def test_planner_runs_for_self_contained_question(self):
        async def _run():
            from rag_workbench.rag.graph.nodes import rewrite_query

            mock_service = MagicMock()
            mock_service._rewrite_query = AsyncMock(
                return_value=QueryPlan(
                    retrieval_query="韩立击杀过的敌人有哪些？",
                    use_history=False,
                )
            )
            mock_config = MagicMock()
            mock_config.memory_config = MagicMock()
            mock_config.rewrite_scene = MagicMock(enabled=True, max_query_chars=1000)
            mock_config.rewrite_llm = MagicMock()
            mock_config.rewrite_prompt_template = MagicMock()
            mock_request = MagicMock(session_id=1, eval_mode=False)
            state = {
                "question": "韩立的敌人有哪些？",
                "config": mock_config,
                "preloaded_context_for_rewrite": "旧问题：韩立如何击杀天哭",
                "preloaded_long_term_memories": [],
                "preloaded_core_memory_block": "",
            }

            result = await rewrite_query(
                state, service=mock_service, session=MagicMock(), request=mock_request
            )

            assert result["query_text"] == "韩立击杀过的敌人有哪些？"
            assert result["use_history"] is False
            mock_service._rewrite_query.assert_awaited_once()

        asyncio.get_event_loop().run_until_complete(_run())

    def test_rewrite_query_changed(self):
        async def _run():
            from rag_workbench.rag.graph.nodes import rewrite_query

            mock_service = MagicMock()
            mock_service._rewrite_query = AsyncMock(
                return_value=QueryPlan(
                    retrieval_query="rewritten query",
                    use_history=True,
                )
            )

            mock_config = MagicMock()
            mock_config.rewrite_llm = MagicMock()
            mock_config.rewrite_prompt_template = MagicMock()
            mock_config.rewrite_scene = MagicMock(
                enabled=True,
                llm_parameters={},
                max_query_chars=1000,
            )
            mock_config.memory_config = MagicMock(rewrite_context_enabled=True)

            mock_request = MagicMock()
            mock_request.session_id = "test-session"
            mock_request.eval_mode = False

            state = {
                "question": "它后来怎么样了？",
                "config": mock_config,
                "memory_context": "",
                "preloaded_context_for_rewrite": "Q: RAG\nA: 检索增强生成",
            }
            result = await rewrite_query(state, service=mock_service, session=MagicMock(), request=mock_request)

            assert result["query_text"] == "rewritten query"
            assert result["rewrite_applied"] is True
            assert result["use_history"] is True

        asyncio.get_event_loop().run_until_complete(_run())

    def test_rewrite_query_unchanged(self):
        async def _run():
            from rag_workbench.rag.graph.nodes import rewrite_query

            mock_service = MagicMock()
            mock_service._rewrite_query = AsyncMock(
                return_value=QueryPlan(
                    retrieval_query="original question",
                    use_history=False,
                )
            )

            mock_config = MagicMock()
            mock_config.rewrite_llm = MagicMock()
            mock_config.rewrite_prompt_template = MagicMock()
            mock_config.rewrite_scene = MagicMock(
                enabled=True,
                llm_parameters={},
                max_query_chars=1000,
            )
            mock_config.memory_config = None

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
            from rag_workbench.rag.graph.nodes import complete

            mock_results = MagicMock()
            mock_results.results = ["r1", "r2"]
            state = {"search_results": mock_results, "search_time": 0.5}
            result = await complete(state)
            assert _without_trace(result) == {}

        asyncio.get_event_loop().run_until_complete(_run())

    def test_use_history_false_does_not_inject_any_preloaded_memory(self):
        async def _run():
            from rag_workbench.rag.graph.nodes import complete

            memory_config = SimpleNamespace(
                stm_enabled=True,
                inject_enabled=False,
                enabled=False,
                stm_tail_turns=4,
                memory_token_budget=2000,
            )
            state = {
                "config": SimpleNamespace(memory_config=memory_config, answer_llm=None),
                "question": "new independent question",
                "use_history": False,
                "preloaded_summary": None,
                "preloaded_turns": [{"q": "old question", "a": "old answer"}],
                "preloaded_long_term_memories": ["old long-term fact"],
                "preloaded_core_memory_block": "old profile",
            }
            request = SimpleNamespace(session_id=1, eval_mode=False)

            result = _without_trace(await complete(state, request=request))

            assert result == {}

        asyncio.get_event_loop().run_until_complete(_run())

    def test_use_history_true_injects_configured_preloaded_turns(self):
        async def _run():
            from rag_workbench.rag.graph.nodes import complete

            memory_config = SimpleNamespace(
                stm_enabled=True,
                inject_enabled=False,
                enabled=False,
                stm_tail_turns=4,
                memory_token_budget=2000,
            )
            state = {
                "config": SimpleNamespace(memory_config=memory_config, answer_llm=None),
                "question": "follow-up",
                "use_history": True,
                "preloaded_summary": None,
                "preloaded_turns": [{"q": "old question", "a": "old answer"}],
                "preloaded_long_term_memories": [],
                "preloaded_core_memory_block": "",
            }
            request = SimpleNamespace(session_id=1, eval_mode=False)

            result = _without_trace(await complete(state, request=request))

            assert result["use_history"] is True
            assert result["assembled_memory"]["tail"] == [
                {
                    "user": "old question",
                    "assistant": "old answer",
                    "assistant_rating": None,
                    "turn_id": None,
                    "user_message_id": None,
                    "assistant_message_id": None,
                }
            ]

        asyncio.get_event_loop().run_until_complete(_run())


class TestMergeResultsNode:
    @staticmethod
    def _response(result_ids, required_ids=()):
        from rag_workbench.rag.services.retrieval.search_types import (
            VectorSearchResponseData,
            VectorSearchResultItem,
        )

        def item(doc_id, rank, *, required=False):
            return VectorSearchResultItem(
                id=doc_id,
                content=f"content_{doc_id}",
                score=1.0 / rank,
                raw_score=1.0 / rank,
                rank=rank,
                custom_fields={"must_recall": True} if required else {},
            )

        results = [item(doc_id, rank) for rank, doc_id in enumerate(result_ids, 1)]
        required = [
            item(doc_id, rank, required=True)
            for rank, doc_id in enumerate(required_ids, 1)
        ]
        return VectorSearchResponseData(
            results=results,
            total=len(results),
            must_recall_candidates=required,
        )

    @staticmethod
    def _state(vector_results, bm25_results, retrieve_n=3):
        config = MagicMock()
        config.retrieval_config.retrieve_n = retrieve_n
        return {
            "config": config,
            "search_results": vector_results,
            "bm25_results": bm25_results,
        }

    def test_rrf_then_required_candidates_are_reserved(self):
        async def _run():
            from rag_workbench.rag.graph.nodes import merge_results

            vector = self._response(["dense-a", "dense-b", "dense-c"])
            bm25 = self._response(["sparse-a", "sparse-b"], ["target"])
            result = _without_trace(
                await merge_results(self._state(vector, bm25, retrieve_n=3))
            )

            merged = result["merged_results"]
            assert [item.id for item in merged.results] == [
                "target",
                "dense-a",
                "sparse-a",
            ]
            assert merged.candidates == merged.results
            assert result["merge_stats"]["must_recall_count"] == 1

        asyncio.get_event_loop().run_until_complete(_run())

    def test_vector_only_fallback_keeps_required_candidates(self):
        async def _run():
            from rag_workbench.rag.graph.nodes import merge_results

            vector = self._response(["a", "b", "c"], ["target"])
            result = _without_trace(
                await merge_results(self._state(vector, None, retrieve_n=2))
            )

            merged = result["merged_results"]
            assert [item.id for item in merged.results] == ["target", "a"]
            assert merged.candidates == merged.results
            assert result["merge_stats"]["must_recall_count"] == 1

        asyncio.get_event_loop().run_until_complete(_run())

    def test_bm25_only_fallback_keeps_required_candidates(self):
        async def _run():
            from rag_workbench.rag.graph.nodes import merge_results

            bm25 = self._response(["a", "b", "c"], ["target"])
            result = _without_trace(
                await merge_results(self._state(None, bm25, retrieve_n=2))
            )

            merged = result["merged_results"]
            assert [item.id for item in merged.results] == ["target", "a"]
            assert merged.candidates == merged.results
            assert result["merge_stats"]["must_recall_count"] == 1
            assert result["merge_stats"]["fallback_reason"] == "one_path_failed"

        asyncio.get_event_loop().run_until_complete(_run())

    def test_graph_must_recall_not_rrf_third_path(self):
        async def _run():
            from rag_workbench.rag.graph.nodes import merge_results
            from rag_workbench.rag.services.retrieval.search_types import (
                VectorSearchResponseData,
                VectorSearchResultItem,
            )

            vector = self._response(["v1", "v2"])
            g = VectorSearchResultItem(
                id="graph:r1",
                content="图块",
                score=0.0,
                raw_score=0.0,
                rank=1,
                custom_fields={
                    "doc_id": "d1",
                    "chunk_id": "c1",
                    "source": "graph",
                    "must_recall": True,
                },
            )
            graph = VectorSearchResponseData(
                results=[g],
                total=1,
                must_recall_candidates=[g],
            )
            state = self._state(vector, None, retrieve_n=10)
            state["graph_results"] = graph
            result = _without_trace(await merge_results(state))
            ids = [item.id for item in result["merged_results"].results]
            assert "graph:r1" in ids
            graph_item = next(
                x for x in result["merged_results"].results if x.id == "graph:r1"
            )
            assert (graph_item.custom_fields or {}).get("must_recall") is True
            assert result["merge_stats"]["graph_required_count"] == 1

        asyncio.get_event_loop().run_until_complete(_run())

    def test_graph_retrieve_skipped_when_disabled(self):
        async def _run():
            from rag_workbench.rag.graph.nodes import graph_retrieve

            config = MagicMock()
            config.retrieval_config.enable_graph_retrieve = False
            out = _without_trace(
                await graph_retrieve(
                    {"config": config, "query_text": "甲的师傅是谁"},
                    service=None,
                    session=None,
                    request=None,
                )
            )
            assert out.get("graph_trace", {}).get("status") == "skipped"

        asyncio.get_event_loop().run_until_complete(_run())


class TestRerankNode:
    def test_scores_parent_windows_but_returns_original_children(self):
        async def _run():
            from rag_workbench.engine.rerank.types import RerankResponse, RerankResult
            from rag_workbench.rag.graph.nodes import rerank
            from rag_workbench.rag.services.retrieval.search_types import (
                VectorSearchResponseData,
                VectorSearchResultItem,
            )

            child = VectorSearchResultItem(
                id="c1",
                content="天哭现身",
                metadata={"source": "chapter"},
                custom_fields={"parent_id": "p1", "child_start": 10, "child_end": 14},
                score=0.4,
                raw_score=0.35,
                rank=1,
            )
            expanded = child.model_copy(update={"content": "天哭现身。韩立用辟邪神雷灭杀其元婴。"})
            rerank_response = RerankResponse(
                results=[RerankResult(
                    id="c1",
                    original_rank=1,
                    original_score=0.4,
                    original_raw_score=0.35,
                    content=expanded.content,
                    metadata={"temporary": True},
                    custom_fields={"temporary": True},
                    rerank_score=0.95,
                    rerank_rank=1,
                    score_delta=0.55,
                    rank_delta=0,
                    provider_raw_data={"rerank_score": 0.95},
                )],
                total=1,
                query="韩立如何击杀天哭",
                model_used="reranker",
                execution_time=5.0,
                provider="test",
                recall_count=1,
                rerank_count=1,
                rerank_tokens=42,
            )
            strategy = MagicMock()
            strategy.rerank = AsyncMock(return_value=rerank_response)

            retrieval = MagicMock()
            retrieval.enable_rerank = True
            retrieval.enable_parent_context = True
            retrieval.enable_hybrid_search = True
            retrieval.top_k = 1
            retrieval.rerank_top_n = 1
            retrieval.rerank_threshold = None
            retrieval.parent_window_tokens = 1000
            config = MagicMock()
            config.retrieval_config = retrieval
            config.rerank_model = MagicMock(
                provider="test", model_name="reranker", tokenizer_path=None
            )
            config.answer_llm = MagicMock(provider="alibaba", model_name="qwen-max")
            response = VectorSearchResponseData(results=[child], total=1)
            request = MagicMock(
                provider="Alibaba",
                vector_db_name="DashVector",
                collection_name="fanren_story",
            )

            with (
                patch(
                    "rag_workbench.rag.graph.nodes.RerankStrategyFactory.create",
                    return_value=strategy,
                ),
                patch(
                    "rag_workbench.rag.services.retrieval.parent_context_service."
                    "ParentContextService.expand_for_rerank",
                    new=AsyncMock(return_value=(
                        [expanded], {"contextualized": 1, "fallback": 0}
                    )),
                ) as expand,
            ):
                result = _without_trace(await rerank(
                    {
                        "question": "韩立如何击杀天哭",
                        "query_text": "韩立击杀天哭的过程",
                        "config": config,
                        "merged_results": response,
                    },
                    service=MagicMock(),
                    session=MagicMock(),
                    request=request,
                ))

            assert strategy.rerank.await_args.kwargs["search_results"] == [expanded]
            assert result["search_results"].results[0].content == child.content
            assert result["search_results"].results[0].metadata == child.metadata
            assert result["search_results"].results[0].custom_fields == child.custom_fields
            assert result["rerank_context_stats"] == {"contextualized": 1, "fallback": 0}
            assert expand.await_args.kwargs["window_tokens"] == 1000
            assert expand.await_args.kwargs["llm_provider"] == "alibaba"
            assert expand.await_args.kwargs["llm_model"] == "qwen-max"

        asyncio.get_event_loop().run_until_complete(_run())


class TestCheckRetrievalHit:
    def test_no_hit_returns_early_return(self):
        async def _run():
            from rag_workbench.rag.graph.nodes import check_retrieval_hit
            state = {"early_reason": "no_retrieval_hit"}
            result = await check_retrieval_hit(state)
            assert result == "early_return"

        asyncio.get_event_loop().run_until_complete(_run())

    def test_has_results_returns_generate(self):
        async def _run():
            from rag_workbench.rag.graph.nodes import check_retrieval_hit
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

        from rag_workbench.rag.services.retrieval.search_types import (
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
            from rag_workbench.rag.graph.nodes import inject_parent
            state = self._make_state(enable_parent_context=False)
            result = await inject_parent(
                state, service=MagicMock(), session=MagicMock(), request=MagicMock()
            )
            assert _without_trace(result) == {}

        asyncio.get_event_loop().run_until_complete(_run())

    def test_empty_results_returns_empty(self):
        async def _run():
            from rag_workbench.rag.graph.nodes import inject_parent
            state = self._make_state(results=[])
            result = await inject_parent(
                state, service=MagicMock(), session=MagicMock(), request=MagicMock()
            )
            assert _without_trace(result) == {}

        asyncio.get_event_loop().run_until_complete(_run())

    def test_enabled_replaces_results_and_writes_stats(self):
        async def _run():
            from rag_workbench.rag.graph.nodes import inject_parent

            state = self._make_state()
            new_results = ["parent1", "parent2"]
            stats = {"parent_context_applied": True, "injected": 2}

            with patch(
                "rag_workbench.rag.services.retrieval.parent_context_service.ParentContextService.inject",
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
        from rag_workbench.rag.graph.graph import build_rag_graph

        graph = build_rag_graph(session=None, service=None, request=None)
        nodes = set(graph.get_graph().nodes.keys())
        assert "inject_parent" in nodes


class TestRemovedQualityNodes:
    """七项质量节点已从主链物理删除。"""

    def test_graph_no_longer_contains_removed_nodes(self):
        from rag_workbench.rag.graph.graph import build_rag_graph

        graph = build_rag_graph(session=None, service=None, request=None)
        nodes = set(graph.get_graph().nodes.keys())
        removed = {
            "expand_query",
            "grade_documents",
            "crag_correct",
            "crag_rewrite",
            "compress_context",
            "context_reorder",
            "self_check",
            "conflict_check",
            "retrieve",
        }
        assert removed.isdisjoint(nodes)

    def test_graph_keeps_core_path(self):
        from rag_workbench.rag.graph.graph import build_rag_graph

        graph = build_rag_graph(session=None, service=None, request=None)
        nodes = set(graph.get_graph().nodes.keys())
        assert {
            "classify_intent",
            "rewrite_query",
            "vector_retrieve",
            "complete",
            "web_search_retrieve",
        } <= nodes
        assert "intent_gate" not in nodes

    def test_graph_aligns_runtime_edges(self):
        from rag_workbench.rag.graph.graph import build_rag_graph

        graph = build_rag_graph(session=None, service=None, request=None)
        pairs = {(e.source, e.target) for e in graph.get_graph().edges}
        assert ("classify_intent", "preload_memory") in pairs
        assert ("classify_intent", "early_return") in pairs
        assert ("rewrite_query", "vector_retrieve") in pairs
        assert ("rewrite_query", "bm25_retrieve") in pairs
        assert ("vector_retrieve", "merge_results") in pairs
        assert ("bm25_retrieve", "merge_results") in pairs
        assert ("vector_retrieve", "bm25_retrieve") not in pairs
        assert ("classify_intent", "intent_gate") not in pairs


class TestClassifyIntentAdaptive:
    """classify_intent 节点 — 自适应路由相关测试"""

    def _make_config(self, adaptive_enabled: bool | None):
        mock_config = MagicMock()
        mock_config.intent_llm = MagicMock()
        mock_config.intent_llm_config = MagicMock(llm_parameters={})
        mock_config.intent_prompt_template = MagicMock()
        if adaptive_enabled is None:
            mock_config.retrieval_config = None
        else:
            adaptive = MagicMock()
            adaptive.enabled = adaptive_enabled
            retrieval = MagicMock()
            retrieval.adaptive_routing = adaptive
            mock_config.retrieval_config = retrieval
        return mock_config

    def test_no_retrieval_no_early_answer(self):
        """no_retrieval 意图不设置 early_answer"""
        async def _run():
            from rag_workbench.rag.graph.nodes import classify_intent
            mock_service = MagicMock()
            mock_service._classify_intent = AsyncMock(return_value="no_retrieval")
            state = {"question": "什么是TCP三次握手", "config": self._make_config(adaptive_enabled=True)}
            result = await classify_intent(state, service=mock_service)
            assert result["intent"] == "no_retrieval"
            assert result["early_answer"] is None

        asyncio.run(_run())

    def test_web_search_no_early_answer(self):
        """web_search 意图不设置 early_answer"""
        async def _run():
            from rag_workbench.rag.graph.nodes import classify_intent
            mock_service = MagicMock()
            mock_service._classify_intent = AsyncMock(return_value="web_search")
            state = {"question": "今天天气如何", "config": self._make_config(adaptive_enabled=True)}
            result = await classify_intent(state, service=mock_service)
            assert result["intent"] == "web_search"
            assert result["early_answer"] is None

        asyncio.run(_run())

    def test_no_retrieval_downgrades_to_rag_when_disabled(self):
        """adaptive_routing.enabled=False 时 no_retrieval 降级为 rag"""
        async def _run():
            from rag_workbench.rag.graph.nodes import classify_intent
            mock_service = MagicMock()
            mock_service._classify_intent = AsyncMock(return_value="no_retrieval")
            state = {"question": "1+1等于几", "config": self._make_config(adaptive_enabled=False)}
            result = await classify_intent(state, service=mock_service)
            assert result["intent"] == "rag"
            assert result["early_answer"] is None

        asyncio.run(_run())

    def test_web_search_downgrades_to_rag_when_disabled(self):
        """adaptive_routing.enabled=False 时 web_search 降级为 rag"""
        async def _run():
            from rag_workbench.rag.graph.nodes import classify_intent
            mock_service = MagicMock()
            mock_service._classify_intent = AsyncMock(return_value="web_search")
            state = {"question": "今日新闻", "config": self._make_config(adaptive_enabled=False)}
            result = await classify_intent(state, service=mock_service)
            assert result["intent"] == "rag"

        asyncio.run(_run())

    def test_classify_intent_passes_kb_snapshot(self):
        """分类节点把会话 kb_snapshot 传给意图分类"""
        async def _run():
            from rag_workbench.rag.graph.nodes import classify_intent
            mock_service = MagicMock()
            mock_service._classify_intent = AsyncMock(return_value="rag")
            snapshot = {
                "collection_name": "story",
                "vector_db_name": "default",
                "provider": "Milvus",
            }
            state = {
                "question": "韩立是如何秒杀天哭的",
                "config": self._make_config(adaptive_enabled=True),
                "kb_snapshot": snapshot,
            }
            result = await classify_intent(state, service=mock_service)
            assert result["intent"] == "rag"
            kwargs = mock_service._classify_intent.await_args.kwargs
            assert kwargs["kb_snapshot"] is snapshot

        asyncio.run(_run())
