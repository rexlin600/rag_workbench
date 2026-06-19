import asyncio
from unittest.mock import MagicMock, AsyncMock, patch


def _without_trace(d: dict) -> dict:
    """graph_node_tracer 向所有节点返回值注入 trace 键；测试时排除它以验证业务逻辑。"""
    return {k: v for k, v in d.items() if k != "trace"}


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
            assert _without_trace(result) == {}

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
            assert _without_trace(result) == {}

        asyncio.get_event_loop().run_until_complete(_run())

    def test_empty_results_returns_empty(self):
        async def _run():
            from graphrag_app.graph.nodes import inject_parent
            state = self._make_state(results=[])
            result = await inject_parent(
                state, service=MagicMock(), session=MagicMock(), request=MagicMock()
            )
            assert _without_trace(result) == {}

        asyncio.get_event_loop().run_until_complete(_run())

    def test_enabled_replaces_results_and_writes_stats(self):
        async def _run():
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


class TestGradeDocumentsNode:
    """grade_documents LangGraph 节点单元测试（三档离散分流，与 CRAG 论文对齐）"""

    def _make_search_results(self, count: int = 2):
        from graphrag_app.services.retrieval.search_types import (
            VectorSearchResponseData,
            VectorSearchResultItem,
        )
        results = [
            VectorSearchResultItem(id=f"doc{i}", content=f"content {i}", score=0.8, rank=i + 1)
            for i in range(count)
        ]
        return VectorSearchResponseData(results=results, total=count)

    def _make_config(self, enabled: bool = True):
        config = MagicMock()
        if enabled:
            grading_scene = MagicMock()
            grading_scene.enabled = True
            config.grading_scene = grading_scene
            config.grading_llm = MagicMock()
        else:
            config.grading_scene = MagicMock(enabled=False)
            config.grading_llm = None
        return config

    def test_no_config_returns_empty(self):
        async def _run():
            from graphrag_app.graph.nodes import grade_documents
            result = await grade_documents(
                {"config": None}, service=MagicMock(), session=MagicMock(), request=MagicMock()
            )
            assert _without_trace(result) == {}

        asyncio.run(_run())

    def test_disabled_scene_returns_empty(self):
        async def _run():
            from graphrag_app.graph.nodes import grade_documents
            config = self._make_config(enabled=False)
            result = await grade_documents(
                {"config": config, "search_results": self._make_search_results()},
                service=MagicMock(), session=MagicMock(), request=MagicMock(),
            )
            assert _without_trace(result) == {}

        asyncio.run(_run())

    def test_no_search_results_returns_empty(self):
        async def _run():
            from graphrag_app.graph.nodes import grade_documents
            result = await grade_documents(
                {"config": self._make_config(), "search_results": None},
                service=MagicMock(), session=MagicMock(), request=MagicMock(),
            )
            assert _without_trace(result) == {}

        asyncio.run(_run())

    def test_all_relevant_high_confidence_no_fallback(self):
        """全部 relevant + 可回答性=yes → confidence=high，不触发纠错"""
        async def _run():
            from graphrag_app.graph.nodes import grade_documents
            mock_service = MagicMock()
            mock_service._grade_chunks = AsyncMock(return_value=[
                {"label": "relevant", "score": 0.9},
                {"label": "relevant", "score": 0.8},
            ])
            mock_service._check_answerability = AsyncMock(return_value="yes")
            state = {
                "config": self._make_config(),
                "search_results": self._make_search_results(2),
                "query_text": "what is X?",
            }
            result = await grade_documents(
                state, service=mock_service, session=MagicMock(), request=MagicMock()
            )
            assert result["grading_triggered_fallback"] is False
            assert result["confidence_level"] == "high"
            assert result["answerability"] == "yes"
            assert result["grading_stats"]["total"] == 2
            assert result["grading_stats"]["irrelevant"] == 0
            assert result["grading_stats"]["answerability"] == "yes"
            assert "early_answer" not in result
            assert len(result["search_results"].results) == 2

        asyncio.run(_run())

    def test_relevant_and_partial_high_confidence_irrelevant_filtered(self):
        """relevant + partial 混合 + 可回答性=yes → confidence=high，irrelevant 被过滤"""
        async def _run():
            from graphrag_app.graph.nodes import grade_documents
            mock_service = MagicMock()
            mock_service._grade_chunks = AsyncMock(return_value=[
                {"label": "relevant",          "score": 0.9},
                {"label": "partially_relevant", "score": 0.5},
                {"label": "irrelevant",         "score": 0.05},
            ])
            mock_service._check_answerability = AsyncMock(return_value="yes")
            state = {
                "config": self._make_config(),
                "search_results": self._make_search_results(3),
                "query_text": "q",
            }
            result = await grade_documents(
                state, service=mock_service, session=MagicMock(), request=MagicMock()
            )
            assert result["grading_triggered_fallback"] is False
            assert result["confidence_level"] == "high"
            assert result["answerability"] == "yes"
            # irrelevant 被过滤，剩余 2 条
            assert len(result["search_results"].results) == 2
            assert result["grading_stats"]["filtered"] == 1

        asyncio.run(_run())

    def test_only_partial_low_confidence_no_fallback(self):
        """仅有 partially_relevant + 可回答性=partial → confidence=low，不触发纠错"""
        async def _run():
            from graphrag_app.graph.nodes import grade_documents
            mock_service = MagicMock()
            mock_service._grade_chunks = AsyncMock(return_value=[
                {"label": "partially_relevant", "score": 0.5},
                {"label": "partially_relevant", "score": 0.4},
            ])
            mock_service._check_answerability = AsyncMock(return_value="partial")
            state = {
                "config": self._make_config(),
                "search_results": self._make_search_results(2),
                "query_text": "q",
            }
            result = await grade_documents(
                state, service=mock_service, session=MagicMock(), request=MagicMock()
            )
            assert result["grading_triggered_fallback"] is False
            assert result["confidence_level"] == "low"
            assert result["answerability"] == "partial"
            assert "early_answer" not in result
            assert len(result["search_results"].results) == 2

        asyncio.run(_run())

    def test_all_irrelevant_triggers_crag_fallback(self):
        """全部 irrelevant → 快速路径触发，无需聚合判断，_check_answerability 不被调用"""
        async def _run():
            from graphrag_app.graph.nodes import grade_documents
            mock_service = MagicMock()
            mock_service._grade_chunks = AsyncMock(return_value=[
                {"label": "irrelevant", "score": 0.05},
                {"label": "irrelevant", "score": 0.05},
            ])
            mock_service._check_answerability = AsyncMock(return_value="yes")  # 不会被调用
            state = {
                "config": self._make_config(),
                "search_results": self._make_search_results(2),
                "query_text": "q",
            }
            result = await grade_documents(
                state, service=mock_service, session=MagicMock(), request=MagicMock()
            )
            assert result["grading_triggered_fallback"] is True
            assert result["confidence_level"] == "low"
            assert result["answerability"] == "no"
            assert len(result["search_results"].results) == 0
            assert "early_answer" not in result
            # 全部 irrelevant 走快速路径，聚合判断不触发
            mock_service._check_answerability.assert_not_called()

        asyncio.run(_run())

    def test_relevant_but_unanswerable_triggers_crag(self):
        """relevant chunk 存在但可回答性=no → 触发 CRAG（主题相关但答不上来）"""
        async def _run():
            from graphrag_app.graph.nodes import grade_documents
            mock_service = MagicMock()
            mock_service._grade_chunks = AsyncMock(return_value=[
                {"label": "relevant", "score": 0.8},
                {"label": "relevant", "score": 0.7},
            ])
            mock_service._check_answerability = AsyncMock(return_value="no")
            state = {
                "config": self._make_config(),
                "search_results": self._make_search_results(2),
                "query_text": "具体数据是多少？",
            }
            result = await grade_documents(
                state, service=mock_service, session=MagicMock(), request=MagicMock()
            )
            assert result["grading_triggered_fallback"] is True
            assert result["confidence_level"] == "low"
            assert result["answerability"] == "no"
            # relevant chunk 不被过滤，仍保留（方便 CRAG 负样本提取）
            assert len(result["search_results"].results) == 2

        asyncio.run(_run())

    def test_relevant_answerability_partial_low_confidence(self):
        """relevant chunk 存在但可回答性=partial → confidence=low，不触发纠错"""
        async def _run():
            from graphrag_app.graph.nodes import grade_documents
            mock_service = MagicMock()
            mock_service._grade_chunks = AsyncMock(return_value=[
                {"label": "relevant", "score": 0.8},
            ])
            mock_service._check_answerability = AsyncMock(return_value="partial")
            state = {
                "config": self._make_config(),
                "search_results": self._make_search_results(1),
                "query_text": "q",
            }
            result = await grade_documents(
                state, service=mock_service, session=MagicMock(), request=MagicMock()
            )
            assert result["grading_triggered_fallback"] is False
            assert result["confidence_level"] == "low"
            assert result["answerability"] == "partial"

        asyncio.run(_run())

    def test_grades_written_to_custom_fields_before_filter(self):
        """grading_label 写入所有原始 chunk（含 irrelevant），过滤后仅 relevant 留在 results 中"""
        async def _run():
            from graphrag_app.graph.nodes import grade_documents
            search_results = self._make_search_results(2)
            mock_service = MagicMock()
            mock_service._grade_chunks = AsyncMock(return_value=[
                {"label": "relevant",   "score": 0.9},
                {"label": "irrelevant", "score": 0.05},
            ])
            mock_service._check_answerability = AsyncMock(return_value="yes")
            state = {
                "config": self._make_config(),
                "search_results": search_results,
                "query_text": "q",
            }
            result = await grade_documents(
                state, service=mock_service, session=MagicMock(), request=MagicMock()
            )
            chunks = result["search_results"].results
            assert len(chunks) == 1
            assert chunks[0].custom_fields["grading_label"] == "relevant"

        asyncio.run(_run())

    def test_graph_topology_contains_grade_documents(self):
        from graphrag_app.graph.graph import build_rag_graph
        graph = build_rag_graph(session=None, service=None, request=None)
        nodes = set(graph.get_graph().nodes.keys())
        assert "grade_documents" in nodes


class TestCRAGCorrectNode:
    """crag_correct LangGraph 节点单元测试"""

    def _make_search_results(self):
        from graphrag_app.services.retrieval.search_types import (
            VectorSearchResponseData,
            VectorSearchResultItem,
        )
        return VectorSearchResponseData(
            results=[VectorSearchResultItem(id="r1", content="c", score=0.5, rank=1)],
            total=1,
        )

    def test_increments_correction_round(self):
        async def _run():
            from graphrag_app.graph.nodes import crag_correct
            state = {
                "correction_round": 0,
                "question": "original?",
                "original_query": "original?",
                "config": None,
                "trace_id": "t1",
            }
            result = await crag_correct(state, service=MagicMock(), session=MagicMock(), request=MagicMock())
            assert result["correction_round"] == 1

        asyncio.run(_run())

    def test_increments_from_nonzero_round(self):
        async def _run():
            from graphrag_app.graph.nodes import crag_correct
            state = {
                "correction_round": 1,
                "question": "q",
                "original_query": "q",
                "config": None,
                "trace_id": "t2",
            }
            result = await crag_correct(state, service=MagicMock(), session=MagicMock(), request=MagicMock())
            assert result["correction_round"] == 2

        asyncio.run(_run())

    def test_resets_query_to_original(self):
        async def _run():
            from graphrag_app.graph.nodes import crag_correct
            state = {
                "correction_round": 0,
                "question": "original question",
                "original_query": "original question",
                "query_text": "rewritten query from last round",
                "config": None,
                "trace_id": "t3",
            }
            result = await crag_correct(state, service=MagicMock(), session=MagicMock(), request=MagicMock())
            assert result["query_text"] == "original question"

        asyncio.run(_run())

    def test_falls_back_to_question_when_no_original_query(self):
        async def _run():
            from graphrag_app.graph.nodes import crag_correct
            state = {
                "correction_round": 0,
                "question": "fallback question",
                "config": None,
                "trace_id": "t4",
            }
            result = await crag_correct(state, service=MagicMock(), session=MagicMock(), request=MagicMock())
            assert result["query_text"] == "fallback question"

        asyncio.run(_run())

    def test_clears_grading_state(self):
        async def _run():
            from graphrag_app.graph.nodes import crag_correct
            state = {
                "correction_round": 0,
                "question": "q",
                "original_query": "q",
                "grading_triggered_fallback": True,
                "grading_stats": {"total": 3, "irrelevant": 3, "relevant": 0},
                "early_answer": "some fallback answer",
                "early_reason": "document_grading_fallback",
                "config": None,
                "trace_id": "t5",
            }
            result = await crag_correct(state, service=MagicMock(), session=MagicMock(), request=MagicMock())
            assert result["grading_triggered_fallback"] is False
            assert result["grading_stats"] == {}
            assert result["early_answer"] is None
            assert result["early_reason"] is None

        asyncio.run(_run())

    def test_clears_search_results(self):
        async def _run():
            from graphrag_app.graph.nodes import crag_correct
            state = {
                "correction_round": 0,
                "question": "q",
                "original_query": "q",
                "search_results": self._make_search_results(),
                "config": None,
                "trace_id": "t6",
            }
            result = await crag_correct(state, service=MagicMock(), session=MagicMock(), request=MagicMock())
            assert result["search_results"] is None
            assert result["search_time"] == 0.0

        asyncio.run(_run())

    def test_graph_topology_contains_crag_correct(self):
        from graphrag_app.graph.graph import build_rag_graph
        graph = build_rag_graph(session=None, service=None, request=None)
        nodes = set(graph.get_graph().nodes.keys())
        assert "crag_correct" in nodes


class TestCragRewriteNode:
    """crag_rewrite LangGraph 节点单元测试"""

    def _make_config(self):
        config = MagicMock()
        config.fast_llm = MagicMock()
        config.fast_llm_config = MagicMock()
        config.fast_llm_config.llm_parameters = {}
        return config

    def test_pivot_applied_when_query_changes(self):
        """_crag_pivot_query 返回不同问句 → rewrite_applied=True，query_text 更新"""
        async def _run():
            from graphrag_app.graph.nodes import crag_rewrite
            mock_service = MagicMock()
            mock_service._crag_pivot_query = AsyncMock(return_value="宋蒙内功心法")
            state = {
                "config": self._make_config(),
                "question": "宋蒙修行的什么功法",
                "correction_round": 1,
                "failed_queries": ["宋蒙修行的什么功法"],
                "crag_irrelevant_context": '- "某段无关内容..."',
            }
            result = await crag_rewrite(
                state, service=mock_service, session=MagicMock(), request=MagicMock()
            )
            assert result["query_text"] == "宋蒙内功心法"
            assert result["rewrite_applied"] is True

        asyncio.run(_run())

    def test_rewrite_not_applied_when_llm_returns_same(self):
        """_crag_pivot_query fail-open 返回原始问题 → rewrite_applied=False"""
        async def _run():
            from graphrag_app.graph.nodes import crag_rewrite
            mock_service = MagicMock()
            mock_service._crag_pivot_query = AsyncMock(return_value="宋蒙修行的什么功法")
            state = {
                "config": self._make_config(),
                "question": "宋蒙修行的什么功法",
                "correction_round": 1,
                "failed_queries": [],
                "crag_irrelevant_context": "",
            }
            result = await crag_rewrite(
                state, service=mock_service, session=MagicMock(), request=MagicMock()
            )
            assert result["query_text"] == "宋蒙修行的什么功法"
            assert result["rewrite_applied"] is False

        asyncio.run(_run())

    def test_passes_failed_queries_and_irrelevant_context(self):
        """正确将 failed_queries 和 crag_irrelevant_context 传递给 _crag_pivot_query"""
        async def _run():
            from graphrag_app.graph.nodes import crag_rewrite
            mock_service = MagicMock()
            mock_service._crag_pivot_query = AsyncMock(return_value="新查询")
            state = {
                "config": self._make_config(),
                "question": "原始问题",
                "correction_round": 2,
                "failed_queries": ["第一轮失败查询", "第二轮失败查询"],
                "crag_irrelevant_context": '- "无关片段1"\n- "无关片段2"',
            }
            await crag_rewrite(
                state, service=mock_service, session=MagicMock(), request=MagicMock()
            )
            mock_service._crag_pivot_query.assert_called_once()
            call_kwargs = mock_service._crag_pivot_query.call_args.kwargs
            assert call_kwargs["question"] == "原始问题"
            assert call_kwargs["failed_queries"] == ["第一轮失败查询", "第二轮失败查询"]
            assert "无关片段1" in call_kwargs["irrelevant_context"]

        asyncio.run(_run())

    def test_empty_state_fields_handled_gracefully(self):
        """state 中缺少 failed_queries / crag_irrelevant_context 时不抛出异常"""
        async def _run():
            from graphrag_app.graph.nodes import crag_rewrite
            mock_service = MagicMock()
            mock_service._crag_pivot_query = AsyncMock(return_value="换向查询")
            state = {
                "config": self._make_config(),
                "question": "问题",
                "correction_round": 1,
                # failed_queries 和 crag_irrelevant_context 故意缺失
            }
            result = await crag_rewrite(
                state, service=mock_service, session=MagicMock(), request=MagicMock()
            )
            assert result["query_text"] == "换向查询"

        asyncio.run(_run())

    def test_graph_topology_contains_crag_rewrite(self):
        from graphrag_app.graph.graph import build_rag_graph
        graph = build_rag_graph(session=None, service=None, request=None)
        nodes = set(graph.get_graph().nodes.keys())
        assert "crag_rewrite" in nodes

    def test_graph_edge_crag_correct_to_crag_rewrite(self):
        """crag_correct 的出边应指向 crag_rewrite，而不是 rewrite_query"""
        from graphrag_app.graph.graph import build_rag_graph
        graph = build_rag_graph(session=None, service=None, request=None)
        edges = {(e.source, e.target) for e in graph.get_graph().edges}
        assert ("crag_correct", "crag_rewrite") in edges
        assert ("crag_correct", "rewrite_query") not in edges


class TestClassifyIntentAdaptive:
    """classify_intent 节点 — 自适应路由相关测试"""

    def _make_config(self, adaptive_enabled: bool | None):
        mock_config = MagicMock()
        mock_config.fast_llm = MagicMock()
        mock_config.fast_llm_config = MagicMock()
        mock_config.fast_llm_config.llm_parameters = {}
        mock_config.intent_llm = None
        mock_config.intent_llm_config = None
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
            from graphrag_app.graph.nodes import classify_intent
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
            from graphrag_app.graph.nodes import classify_intent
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
            from graphrag_app.graph.nodes import classify_intent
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
            from graphrag_app.graph.nodes import classify_intent
            mock_service = MagicMock()
            mock_service._classify_intent = AsyncMock(return_value="web_search")
            state = {"question": "今日新闻", "config": self._make_config(adaptive_enabled=False)}
            result = await classify_intent(state, service=mock_service)
            assert result["intent"] == "rag"

        asyncio.run(_run())
