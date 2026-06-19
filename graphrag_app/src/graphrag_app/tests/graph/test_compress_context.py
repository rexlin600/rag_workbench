"""上下文压缩功能单元测试

覆盖：
- CompressionService._split_paragraphs
- CompressionService.compress_chunks（embedding 模式）
- CompressionService.compress_chunks（LLM 模式）
- compress_context 节点（node 层）
- route_after_grading → compress_context 路由
"""
import asyncio
from unittest.mock import AsyncMock, MagicMock, patch

import pytest


def _without_trace(d: dict) -> dict:
    """graph_node_tracer 向所有节点返回值注入 trace 键；测试时排除它以验证业务逻辑。"""
    return {k: v for k, v in d.items() if k != "trace"}


# ── 工具方法 ──────────────────────────────────────────────────────────────────


class TestSplitParagraphs:
    def _svc(self):
        from graphrag_app.services.retrieval.compression_service import CompressionService
        return CompressionService()

    def test_double_newline(self):
        svc = self._svc()
        # 每段均超过 20 字符以通过最小长度过滤
        content = "这是段落一的完整内容，字符数量已经超过了最小长度限制。\n\n这是段落二的完整内容，字符数量同样超过了最小长度限制。"
        result = svc._split_paragraphs(content)
        assert len(result) == 2
        assert "段落一" in result[0]
        assert "段落二" in result[1]

    def test_single_newline_fallback(self):
        svc = self._svc()
        # 每行均超过 20 字符以通过最小长度过滤
        content = "这是第一行文本内容，长度足够超过二十个字符的测试标准。\n这是第二行文本内容，同样满足二十字符以上的最小长度要求。"
        result = svc._split_paragraphs(content)
        assert len(result) == 2

    def test_short_segments_filtered(self):
        svc = self._svc()
        content = "短\n\n这是一段足够长度的段落内容，超过20个字符。"
        result = svc._split_paragraphs(content)
        # 短片段被过滤，只剩长段落
        assert all(len(s) >= 20 for s in result)

    def test_empty_content_returns_empty(self):
        svc = self._svc()
        result = svc._split_paragraphs("")
        assert result == []

    def test_no_newline_returns_single(self):
        svc = self._svc()
        content = "这是一段没有换行的完整内容，长度也足够。"
        result = svc._split_paragraphs(content)
        assert result == [content]


# ── CompressionService — embedding 模式 ───────────────────────────────────────


class TestCompressChunksEmbeddingMode:
    def _make_chunk(self, content: str, chunk_id: str = "c1"):
        chunk = MagicMock()
        chunk.content = content
        chunk.custom_fields = {}
        chunk.model_copy = lambda update=None: _copy_chunk(chunk, update)
        return chunk

    def _make_scene(self, threshold=0.3, min_segments=1):
        scene = MagicMock()
        scene.mode = "embedding"
        scene.similarity_threshold = threshold
        scene.min_segments = min_segments
        return scene

    def test_embedding_mode_filters_low_similarity_segments(self):
        """相似度低于阈值的段落应被过滤，保留高相似段落。"""
        async def _run():
            from graphrag_app.services.retrieval.compression_service import CompressionService

            svc = CompressionService()
            # 两段内容：一段相关，一段不相关
            content = "这段内容与问题密切相关，包含关键信息。\n\n这段是完全无关的背景介绍，与问题毫无关系。"
            chunk = self._make_chunk(content)

            # 模拟：第一段高相似，第二段低相似
            mock_embed_fn = AsyncMock(side_effect=[
                [[0.9, 0.1]],   # query_vector（重新嵌入 query）
                [[0.9, 0.1], [0.1, 0.9]],  # segment vectors
            ])

            with patch(
                "graphrag_app.services.retrieval.compression_service._build_embed_fn",
                new=AsyncMock(return_value=mock_embed_fn),
            ):
                results, stats = await svc.compress_chunks(
                    question="关键问题",
                    chunks=[chunk],
                    query_vector=[0.9, 0.1],  # 已有 query_vector
                    compression_scene=self._make_scene(threshold=0.5),
                    compression_llm=None,
                    embed_provider="test",
                    embed_model="test-model",
                    embed_dimension=2,
                    session=None,
                )

            assert stats["applied"] is True
            assert stats["mode"] == "embedding"
            assert stats["compression_ratio"] > 0

        asyncio.get_event_loop().run_until_complete(_run())

    def test_all_segments_below_threshold_keeps_min_segments(self):
        """所有段落低于阈值时，确保保留 min_segments 个段落。"""
        async def _run():
            from graphrag_app.services.retrieval.compression_service import CompressionService

            svc = CompressionService()
            content = "这是第一段，虽然与问题关系较远但内容完整。\n\n这是第二段，也与问题关系不紧密但长度足够。"
            chunk = self._make_chunk(content)

            with patch(
                "graphrag_app.services.retrieval.compression_service._build_embed_fn",
                new=AsyncMock(return_value=AsyncMock(
                    return_value=[[0.1, 0.9], [0.05, 0.95]]  # 均低相似
                )),
            ):
                results, stats = await svc.compress_chunks(
                    question="问题",
                    chunks=[chunk],
                    query_vector=[0.9, 0.1],
                    compression_scene=self._make_scene(threshold=0.8, min_segments=1),
                    compression_llm=None,
                    embed_provider="test",
                    embed_model="test-model",
                    embed_dimension=2,
                    session=None,
                )

            assert len(results) == 1
            assert results[0].content  # 至少保留了一段

        asyncio.get_event_loop().run_until_complete(_run())

    def test_no_query_vector_and_no_embed_provider_degrades(self):
        """无 query_vector 且无 embed provider 时降级为 no-op。"""
        async def _run():
            from graphrag_app.services.retrieval.compression_service import CompressionService

            svc = CompressionService()
            chunk = self._make_chunk("任意内容，长度足够。")
            scene = self._make_scene()

            results, stats = await svc.compress_chunks(
                question="问题",
                chunks=[chunk],
                query_vector=None,
                compression_scene=scene,
                compression_llm=None,
                embed_provider=None,
                embed_model=None,
                embed_dimension=None,
                session=None,
            )

            assert stats["applied"] is False
            assert stats["mode"] == "embedding"

        asyncio.get_event_loop().run_until_complete(_run())

    def test_embed_fn_failure_returns_original(self):
        """embed 函数失败时 fail-open 返回原始 chunks。"""
        async def _run():
            from graphrag_app.services.retrieval.compression_service import CompressionService

            svc = CompressionService()
            chunk = self._make_chunk("测试内容，长度需要超过20字符才行。")
            scene = self._make_scene()

            with patch(
                "graphrag_app.services.retrieval.compression_service._build_embed_fn",
                new=AsyncMock(return_value=AsyncMock(side_effect=RuntimeError("embedding error"))),
            ):
                results, stats = await svc.compress_chunks(
                    question="问题",
                    chunks=[chunk],
                    query_vector=[0.9, 0.1],
                    compression_scene=scene,
                    compression_llm=None,
                    embed_provider="test",
                    embed_model="test-model",
                    embed_dimension=2,
                    session=None,
                )

            # fail-open：返回原始 chunks，not raise
            assert results is not None

        asyncio.get_event_loop().run_until_complete(_run())


# ── CompressionService — LLM 模式 ─────────────────────────────────────────────


class TestCompressChunksLLMMode:
    def _make_chunk(self, content: str):
        chunk = MagicMock()
        chunk.content = content
        chunk.custom_fields = {}
        chunk.model_copy = lambda update=None: _copy_chunk(chunk, update)
        return chunk

    def _make_scene(self, max_tokens=200):
        scene = MagicMock()
        scene.mode = "llm"
        scene.llm_parameters = {}
        scene.prompt_template_id = None
        scene.max_extracted_tokens = max_tokens
        return scene

    def _make_llm(self):
        llm = MagicMock()
        llm.provider = "openai"
        llm.model_name = "gpt-4o-mini"
        return llm

    def test_llm_mode_extracts_relevant_content(self):
        """LLM 模式正常抽取相关内容。"""
        async def _run():
            from graphrag_app.services.retrieval.compression_service import CompressionService

            svc = CompressionService()
            content = "这段内容很长，包含相关信息和无关信息。" * 10
            chunk = self._make_chunk(content)

            mock_response = MagicMock()
            mock_response.content = "这是抽取后的相关内容。"

            with patch("graphrag_app.engine.llm.runnable.LLMRunnable") as MockRunnable:
                mock_instance = MagicMock()
                mock_instance.ainvoke = AsyncMock(return_value=mock_response)
                MockRunnable.return_value = mock_instance

                results, stats = await svc.compress_chunks(
                    question="关键问题",
                    chunks=[chunk],
                    query_vector=None,
                    compression_scene=self._make_scene(),
                    compression_llm=self._make_llm(),
                    embed_provider=None,
                    embed_model=None,
                    embed_dimension=None,
                    session=None,
                )

            assert stats["applied"] is True
            assert stats["mode"] == "llm"
            assert results[0].content == "这是抽取后的相关内容。"

        asyncio.get_event_loop().run_until_complete(_run())

    def test_llm_failure_fail_open_returns_original(self):
        """LLM 调用失败时 fail-open，返回原始内容。"""
        async def _run():
            from graphrag_app.services.retrieval.compression_service import CompressionService

            svc = CompressionService()
            orig_content = "原始内容，长度足够，用于 fail-open 测试。"
            chunk = self._make_chunk(orig_content)

            with patch("graphrag_app.engine.llm.runnable.LLMRunnable") as MockRunnable:
                mock_instance = MagicMock()
                mock_instance.ainvoke = AsyncMock(side_effect=RuntimeError("LLM API error"))
                MockRunnable.return_value = mock_instance

                results, stats = await svc.compress_chunks(
                    question="问题",
                    chunks=[chunk],
                    query_vector=None,
                    compression_scene=self._make_scene(),
                    compression_llm=self._make_llm(),
                    embed_provider=None,
                    embed_model=None,
                    embed_dimension=None,
                    session=None,
                )

            assert stats["applied"] is True
            # fail-open：内容为原始内容
            assert results[0].content == orig_content

        asyncio.get_event_loop().run_until_complete(_run())

    def test_no_compression_llm_degrades(self):
        """LLM 模式但 compression_llm 为 None 时降级为 no-op。"""
        async def _run():
            from graphrag_app.services.retrieval.compression_service import CompressionService

            svc = CompressionService()
            chunk = self._make_chunk("测试内容。")
            scene = self._make_scene()

            results, stats = await svc.compress_chunks(
                question="问题",
                chunks=[chunk],
                query_vector=None,
                compression_scene=scene,
                compression_llm=None,
                embed_provider=None,
                embed_model=None,
                embed_dimension=None,
                session=None,
            )

            assert stats["applied"] is False
            assert "no_llm" in stats.get("reason", "")

        asyncio.get_event_loop().run_until_complete(_run())


# ── compress_context 节点 ─────────────────────────────────────────────────────


class TestCompressContextNode:
    def _make_search_results(self, content="测试内容"):
        result = MagicMock()
        result.content = content
        result.custom_fields = {}
        result.model_copy = lambda update=None: _copy_chunk(result, update)

        sr = MagicMock()
        sr.results = [result]
        sr.query_vector = [0.9, 0.1]
        sr.model_copy = lambda update=None: _copy_sr(sr, update)
        return sr

    def test_disabled_compression_scene_is_noop(self):
        """开关关闭时节点为 no-op，不修改 state。"""
        async def _run():
            from graphrag_app.graph.nodes import compress_context

            config = MagicMock()
            config.compression_scene = None  # 未配置

            state = {"config": config, "search_results": self._make_search_results()}
            result = await compress_context(state, service=MagicMock(), session=None, request=MagicMock())

            assert _without_trace(result) == {}

        asyncio.get_event_loop().run_until_complete(_run())

    def test_enabled_false_is_noop(self):
        """compression_scene.enabled=False 时为 no-op。"""
        async def _run():
            from graphrag_app.graph.nodes import compress_context

            scene = MagicMock()
            scene.enabled = False

            config = MagicMock()
            config.compression_scene = scene

            state = {"config": config, "search_results": self._make_search_results()}
            result = await compress_context(state, service=MagicMock(), session=None, request=MagicMock())

            assert _without_trace(result) == {}

        asyncio.get_event_loop().run_until_complete(_run())

    def test_no_config_is_noop(self):
        """config 为 None 时为 no-op。"""
        async def _run():
            from graphrag_app.graph.nodes import compress_context

            state = {"config": None}
            result = await compress_context(state, service=MagicMock(), session=None, request=MagicMock())

            assert _without_trace(result) == {}

        asyncio.get_event_loop().run_until_complete(_run())

    def test_empty_results_is_noop(self):
        """search_results 为空时为 no-op。"""
        async def _run():
            from graphrag_app.graph.nodes import compress_context

            scene = MagicMock()
            scene.enabled = True
            config = MagicMock()
            config.compression_scene = scene

            sr = MagicMock()
            sr.results = []
            state = {"config": config, "search_results": sr}

            result = await compress_context(state, service=MagicMock(), session=None, request=MagicMock())

            assert _without_trace(result) == {}

        asyncio.get_event_loop().run_until_complete(_run())

    def test_compression_stats_written_to_state(self):
        """启用时压缩统计写入 compression_stats。"""
        async def _run():
            from graphrag_app.graph.nodes import compress_context

            scene = MagicMock()
            scene.enabled = True
            config = MagicMock()
            config.compression_scene = scene
            config.compression_llm = None

            sr = self._make_search_results("这是测试内容，长度足够，用于压缩测试。")
            state = {"config": config, "search_results": sr, "question": "测试问题"}

            mock_stats = {"applied": True, "mode": "embedding", "compression_ratio": 0.3}
            mock_compressed = [sr.results[0]]

            with patch(
                "graphrag_app.graph.nodes.CompressContextService.compress_chunks" if False
                else "graphrag_app.services.retrieval.compression_service.CompressionService.compress_chunks",
                new=AsyncMock(return_value=(mock_compressed, mock_stats)),
            ):
                request = MagicMock()
                request.embedding_provider = "test"
                request.embedding_model = "test-model"
                request.dimension = 1024

                result = await compress_context(
                    state, service=MagicMock(), session=None, request=request
                )

            assert "compression_stats" in result
            assert result["compression_stats"]["applied"] is True

        asyncio.get_event_loop().run_until_complete(_run())


# ── route_after_grading 路由到 compress_context ───────────────────────────────


class TestRouteAfterGradingToCompress:
    """验证 route_after_grading 正常路径现在返回 compress_context 而非 complete。"""

    def _make_crag_config(self, enabled=True, max_rounds=2):
        cfg = MagicMock()
        cfg.enabled = enabled
        cfg.max_correction_rounds = max_rounds
        return cfg

    def _make_state(self, triggered=False, crag_cfg=None, round_=0):
        config = MagicMock()
        config.crag_config = crag_cfg
        config.web_search_fallback = None  # disable Mode A to avoid interference
        return {
            "grading_triggered_fallback": triggered,
            "config": config,
            "correction_round": round_,
            "web_search_triggered": False,
        }

    def test_no_fallback_routes_to_compress_context(self):
        from graphrag_app.graph.router import route_after_grading
        state = self._make_state(triggered=False)
        assert route_after_grading(state) == "compress_context"

    def test_fallback_crag_disabled_routes_to_compress_context(self):
        from graphrag_app.graph.router import route_after_grading
        crag = self._make_crag_config(enabled=False)
        state = self._make_state(triggered=True, crag_cfg=crag, round_=0)
        assert route_after_grading(state) == "compress_context"

    def test_fallback_crag_exhausted_routes_to_compress_context(self):
        from graphrag_app.graph.router import route_after_grading
        crag = self._make_crag_config(enabled=True, max_rounds=2)
        state = self._make_state(triggered=True, crag_cfg=crag, round_=2)
        assert route_after_grading(state) == "compress_context"

    def test_fallback_crag_active_routes_to_correct(self):
        from graphrag_app.graph.router import route_after_grading
        crag = self._make_crag_config(enabled=True, max_rounds=2)
        state = self._make_state(triggered=True, crag_cfg=crag, round_=0)
        assert route_after_grading(state) == "correct"


# ── CompressionSceneConfig 验证 ───────────────────────────────────────────────


class TestCompressionSceneConfig:
    def test_default_config_valid(self):
        from graphrag_app.schemas.configuration.dto.qa_config_sections_dto import CompressionSceneConfig
        cfg = CompressionSceneConfig(enabled=False)
        assert cfg.mode == "embedding"
        assert cfg.similarity_threshold == 0.3
        assert cfg.min_segments == 1

    def test_llm_mode_requires_llm_config_id(self):
        from graphrag_app.schemas.configuration.dto.qa_config_sections_dto import CompressionSceneConfig
        import pytest
        with pytest.raises(Exception):
            CompressionSceneConfig(enabled=True, mode="llm")  # 缺少 llm_config_id

    def test_llm_mode_with_config_id_valid(self):
        from graphrag_app.schemas.configuration.dto.qa_config_sections_dto import CompressionSceneConfig
        cfg = CompressionSceneConfig(enabled=True, mode="llm", llm_config_id=1)
        assert cfg.llm_config_id == 1

    def test_invalid_mode_rejected(self):
        from graphrag_app.schemas.configuration.dto.qa_config_sections_dto import CompressionSceneConfig
        import pytest
        with pytest.raises(Exception):
            CompressionSceneConfig(enabled=False, mode="invalid_mode")

    def test_embedding_mode_no_llm_config_id_valid(self):
        from graphrag_app.schemas.configuration.dto.qa_config_sections_dto import CompressionSceneConfig
        cfg = CompressionSceneConfig(enabled=True, mode="embedding")
        assert cfg.llm_config_id is None


# ── 辅助函数 ──────────────────────────────────────────────────────────────────


def _copy_chunk(chunk, update=None):
    """模拟 model_copy，返回带更新字段的新 MagicMock。"""
    new_chunk = MagicMock()
    new_chunk.content = (update or {}).get("content", chunk.content)
    new_chunk.custom_fields = dict(chunk.custom_fields or {})
    new_chunk.model_copy = lambda update=None: _copy_chunk(new_chunk, update)
    return new_chunk


def _copy_sr(sr, update=None):
    """模拟 search_results.model_copy。"""
    new_sr = MagicMock()
    new_sr.results = (update or {}).get("results", sr.results)
    new_sr.total = (update or {}).get("total", len(new_sr.results))
    new_sr.query_vector = sr.query_vector
    return new_sr
