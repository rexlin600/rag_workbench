"""Self-RAG 生成自检（3.1）与长上下文重排（3.3）单元测试。

覆盖：
- _litm_reorder V 形重排算法正确性
- _build_prompts 重排集成（重排 + [doc:N] 连续重编号 / min_chunks 阈值 / 开关关闭保持原序）
- _normalize_self_check_verdict 标签归一化
- _self_rag_disclaimer / _self_rag_reinforcement_suffix 文案
- _self_check 解析、fail-open、空上下文短路
- DTO 默认值与 RetrievalConfig 接入
- 解析器 ContextReorder 默认开启 / SelfCheck 解析
"""
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from graphrag_app.services.chat.qa_service import DocumentQAService, _litm_reorder
from graphrag_app.services.retrieval.search_types import VectorSearchResultItem


def _make_mock_session():
    session = AsyncMock()
    session.execute = AsyncMock()
    session.close = AsyncMock()
    return session


@pytest.fixture
def qa_service():
    return DocumentQAService(_make_mock_session())


def _make_llm_cfg(max_input_tokens=30720):
    from graphrag_app.schemas.common.runtime_config import LLMRuntimeConfig
    return LLMRuntimeConfig(
        id=1, provider="openai", model_name="gpt-4o",
        model_display_name="GPT-4o", base_url=None, api_key_env=None,
        max_input_tokens=max_input_tokens, max_output_tokens=4096,
        context_window=max_input_tokens,
        supports_reasoning=False, supports_streaming=True, supports_vision=False,
        supports_function=True, default_parameters={}, provider_extra={},
        extra_headers=None, is_enabled=True, deleted_flag=False,
    )


def _make_search_results(count=5):
    results = []
    for i in range(count):
        results.append(VectorSearchResultItem(
            id=f"doc_{i}",
            content=f"内容片段{i}",
            score=round(0.9 - i * 0.05, 4),
            raw_score=round(0.9 - i * 0.05, 4),
            rank=i + 1,
        ))
    sr = MagicMock()
    sr.results = results
    return sr


# ── 3.3 长上下文重排算法 ────────────────────────────────────────────────────


class TestLitmReorder:
    def test_five_elements_v_shape(self):
        # d0 最相关 .. d4 最不相关 → 最相关居首尾，最不相关居中
        assert _litm_reorder(["d0", "d1", "d2", "d3", "d4"]) == ["d0", "d2", "d4", "d3", "d1"]

    def test_four_elements_canonical(self):
        # 偶数长度：canonical LITM 将最相关 d0 置尾、次相关 d1 置首（两端仍为最相关两条）
        assert _litm_reorder(["d0", "d1", "d2", "d3"]) == ["d1", "d3", "d2", "d0"]

    def test_two_most_relevant_at_ends_least_in_middle(self):
        out = _litm_reorder(["d0", "d1", "d2", "d3", "d4"])
        # 两端为最相关的两条（d0/d1），最不相关 d4 落在中部
        assert set([out[0], out[-1]]) == {"d0", "d1"}
        assert out[len(out) // 2] == "d4"

    def test_single_and_empty(self):
        assert _litm_reorder(["only"]) == ["only"]
        assert _litm_reorder([]) == []

    def test_preserves_all_elements(self):
        src = list(range(9))
        out = _litm_reorder(src)
        assert sorted(out) == src
        assert len(out) == 9


# ── 3.3 _build_prompts 重排集成 ──────────────────────────────────────────────


class TestBuildPromptsReorder:
    def test_reorder_renumbers_doc_refs_sequentially(self, qa_service):
        llm_cfg = _make_llm_cfg()
        search_results = _make_search_results(5)
        with patch("graphrag_app.services.chat.qa_service.count_llm_tokens", return_value=5):
            _, _, eff_ctx, _ = qa_service._build_prompts(
                question="问题",
                search_results=search_results,
                prompt_template=None,
                llm_config=llm_cfg,
                llm_parameters={},
                memory_context="",
                memory_tokens=0,
                context_reorder_enabled=True,
                reorder_min_chunks=3,
            )
        # 重排后引用序号必须连续 1..N
        refs = [c.doc_ref for c in eff_ctx]
        assert refs == [f"[doc:{i}]" for i in range(1, len(eff_ctx) + 1)]
        # 首条为最相关 doc_0，尾条为次相关 doc_1（V 形）
        assert eff_ctx[0].doc_id == "doc_0"
        assert eff_ctx[-1].doc_id == "doc_1"

    def test_disabled_keeps_original_order(self, qa_service):
        llm_cfg = _make_llm_cfg()
        search_results = _make_search_results(5)
        with patch("graphrag_app.services.chat.qa_service.count_llm_tokens", return_value=5):
            _, _, eff_ctx, _ = qa_service._build_prompts(
                question="问题",
                search_results=search_results,
                prompt_template=None,
                llm_config=llm_cfg,
                llm_parameters={},
                memory_context="",
                memory_tokens=0,
                context_reorder_enabled=False,
            )
        assert [c.doc_id for c in eff_ctx] == [f"doc_{i}" for i in range(5)]

    def test_below_min_chunks_not_reordered(self, qa_service):
        llm_cfg = _make_llm_cfg()
        search_results = _make_search_results(3)  # 等于 min_chunks，不触发
        with patch("graphrag_app.services.chat.qa_service.count_llm_tokens", return_value=5):
            _, _, eff_ctx, _ = qa_service._build_prompts(
                question="问题",
                search_results=search_results,
                prompt_template=None,
                llm_config=llm_cfg,
                llm_parameters={},
                memory_context="",
                memory_tokens=0,
                context_reorder_enabled=True,
                reorder_min_chunks=3,
            )
        assert [c.doc_id for c in eff_ctx] == ["doc_0", "doc_1", "doc_2"]


# ── 3.1 Self-RAG 静态辅助 ────────────────────────────────────────────────────


class TestSelfCheckHelpers:
    @pytest.mark.parametrize("raw,expected", [
        ("supported", "supported"),
        ("Supported", "supported"),
        ("partial", "partial"),
        ("Partially Supported", "partial"),
        ("unsupported", "unsupported"),
        ("Unsupported", "unsupported"),
        ("不支持", "unsupported"),
        ("部分", "partial"),
        ("支持", "supported"),
        ("乱七八糟", "supported"),  # 未知 → fail-open supported
        ("", "supported"),
    ])
    def test_normalize_verdict(self, raw, expected):
        assert DocumentQAService._normalize_self_check_verdict(raw) == expected

    def test_disclaimer(self):
        un = DocumentQAService._self_rag_disclaimer()
        assert "⚠️" in un and un.endswith("\n\n")
        assert "权威资料" in un

    def test_reinforcement_suffix(self):
        suffix = DocumentQAService._self_rag_reinforcement_suffix()
        assert "重生成" in suffix
        assert "[doc:N]" in suffix


# ── 3.1 _self_check 行为 ─────────────────────────────────────────────────────


class TestSelfCheck:
    @pytest.mark.asyncio
    async def test_no_llm_fail_open_supported(self, qa_service):
        verdict, reasoning = await qa_service._self_check(
            "q", "some answer", _make_search_results(3), None, SimpleNamespace(prompt_template_id=None),
        )
        assert verdict == "supported"

    @pytest.mark.asyncio
    async def test_empty_answer_short_circuits(self, qa_service):
        verdict, _ = await qa_service._self_check(
            "q", "", _make_search_results(3), _make_llm_cfg(), SimpleNamespace(prompt_template_id=None),
        )
        assert verdict == "supported"

    @pytest.mark.asyncio
    async def test_empty_context_short_circuits(self, qa_service):
        empty = MagicMock()
        empty.results = []
        verdict, _ = await qa_service._self_check(
            "q", "answer", empty, _make_llm_cfg(), SimpleNamespace(prompt_template_id=None),
        )
        assert verdict == "supported"

    @pytest.mark.asyncio
    async def test_parses_unsupported_json(self, qa_service):
        resp = SimpleNamespace(content='{"reasoning": "缺乏依据", "support": "unsupported"}')
        with patch.object(qa_service, "_call_llm", new=AsyncMock(return_value=resp)):
            verdict, reasoning = await qa_service._self_check(
                "q", "answer", _make_search_results(3), _make_llm_cfg(),
                SimpleNamespace(prompt_template_id=None, llm_parameters={}),
            )
        assert verdict == "unsupported"
        assert reasoning == "缺乏依据"

    @pytest.mark.asyncio
    async def test_parses_supported_with_surrounding_text(self, qa_service):
        resp = SimpleNamespace(content='这是分析\n{"support": "supported", "reasoning": "ok"}\n结束')
        with patch.object(qa_service, "_call_llm", new=AsyncMock(return_value=resp)):
            verdict, _ = await qa_service._self_check(
                "q", "answer", _make_search_results(3), _make_llm_cfg(),
                SimpleNamespace(prompt_template_id=None, llm_parameters={}),
            )
        assert verdict == "supported"

    @pytest.mark.asyncio
    async def test_llm_exception_fail_open(self, qa_service):
        with patch.object(qa_service, "_call_llm", new=AsyncMock(side_effect=RuntimeError("boom"))):
            verdict, _ = await qa_service._self_check(
                "q", "answer", _make_search_results(3), _make_llm_cfg(),
                SimpleNamespace(prompt_template_id=None, llm_parameters={}),
            )
        assert verdict == "supported"


# ── DTO / 解析器 ─────────────────────────────────────────────────────────────


class TestQASelfCheckIntegration:
    """qa() 非流式路径的 Self-RAG 集成：unsupported 触发重生成 + 免责声明。"""

    def _make_resolved(self, *, sc_enabled, max_retries=1):
        resolved = MagicMock()
        resolved.answer_llm = _make_llm_cfg()
        resolved.answer_llm_config = MagicMock()
        resolved.answer_llm_config.llm_parameters = {}
        resolved.prompt_template = None
        resolved.context_reorder = None
        resolved.self_check_llm = None
        resolved.self_check_cfg = SimpleNamespace(
            enabled=sc_enabled, max_retries=max_retries,
            llm_config_id=None, llm_parameters={}, prompt_template_id=None,
        ) if sc_enabled else None
        return resolved

    def _make_ctx(self, resolved):
        from graphrag_app.services.chat.qa_service import _QAContext
        sr = MagicMock()
        sr.results = [_make_search_results(1).results[0]]
        return _QAContext(
            resolved=resolved, memory_context="", memory_tokens=0, memory_stats={},
            query_text="q", search_results=sr, search_time=0.1,
            rerank_time=None, rerank_tokens=None, intent="rag",
        )

    def _make_request(self):
        from graphrag_app.schemas.chat.req.document_qa_req import DocumentQARequest
        return DocumentQARequest(
            provider="Milvus", vector_db_name="db", collection_name="col",
            question="什么是RAG", embedding_provider="OpenAI",
            embedding_model="text-embedding-ada-002",
            llm_provider="openai", llm_model="gpt-4o",
        )

    def _llm_resp(self, content):
        return SimpleNamespace(
            content=content, input_tokens=10, output_tokens=5, total_tokens=15,
            reasoning_content=None, reasoning_tokens=None,
        )

    @pytest.mark.asyncio
    async def test_unsupported_triggers_regen_and_disclaimer(self, qa_service):
        resolved = self._make_resolved(sc_enabled=True, max_retries=1)
        ctx = self._make_ctx(resolved)
        request = self._make_request()

        call_llm = AsyncMock(side_effect=[self._llm_resp("初版回答"), self._llm_resp("加固版回答")])
        # 首检 unsupported → 重生成 → 复检仍 unsupported
        self_check = AsyncMock(side_effect=[("unsupported", "无依据"), ("unsupported", "仍无依据")])

        with patch.object(qa_service, "_prepare_qa_context_graph", AsyncMock(return_value=ctx)), \
             patch.object(qa_service.session, "close", AsyncMock()), \
             patch.object(qa_service, "_call_llm", call_llm), \
             patch.object(qa_service, "_self_check", self_check), \
             patch("graphrag_app.services.chat.qa_service.count_llm_tokens", return_value=5):
            result = await qa_service.qa(request)

        assert call_llm.await_count == 2          # 初版 + 1 次加固重生成
        assert result["answer"].startswith("⚠️")  # 追加免责声明
        assert "加固版回答" in result["answer"]
        assert result["stats"].self_check_stats["verdict"] == "unsupported"
        assert result["stats"].self_check_stats["retries"] == 1

    @pytest.mark.asyncio
    async def test_supported_no_regen_no_disclaimer(self, qa_service):
        resolved = self._make_resolved(sc_enabled=True, max_retries=1)
        ctx = self._make_ctx(resolved)
        request = self._make_request()

        call_llm = AsyncMock(return_value=self._llm_resp("可信回答"))
        self_check = AsyncMock(return_value=("supported", "有依据"))

        with patch.object(qa_service, "_prepare_qa_context_graph", AsyncMock(return_value=ctx)), \
             patch.object(qa_service.session, "close", AsyncMock()), \
             patch.object(qa_service, "_call_llm", call_llm), \
             patch.object(qa_service, "_self_check", self_check), \
             patch("graphrag_app.services.chat.qa_service.count_llm_tokens", return_value=5):
            result = await qa_service.qa(request)

        assert call_llm.await_count == 1          # 无重生成
        assert result["answer"] == "可信回答"
        assert result["stats"].self_check_stats["verdict"] == "supported"
        assert result["stats"].self_check_stats["retries"] == 0

    @pytest.mark.asyncio
    async def test_disabled_self_check_no_stats(self, qa_service):
        resolved = self._make_resolved(sc_enabled=False)
        ctx = self._make_ctx(resolved)
        request = self._make_request()

        call_llm = AsyncMock(return_value=self._llm_resp("普通回答"))
        self_check = AsyncMock()

        with patch.object(qa_service, "_prepare_qa_context_graph", AsyncMock(return_value=ctx)), \
             patch.object(qa_service.session, "close", AsyncMock()), \
             patch.object(qa_service, "_call_llm", call_llm), \
             patch.object(qa_service, "_self_check", self_check), \
             patch("graphrag_app.services.chat.qa_service.count_llm_tokens", return_value=5):
            result = await qa_service.qa(request)

        self_check.assert_not_awaited()
        assert result["answer"] == "普通回答"
        assert result["stats"].self_check_stats is None


class TestConfigDTO:
    def test_context_reorder_defaults_enabled(self):
        from graphrag_app.schemas.configuration.dto.qa_config_sections_dto import ContextReorderConfig
        cfg = ContextReorderConfig()
        assert cfg.enabled is True
        assert cfg.min_chunks == 3

    def test_self_check_defaults_disabled(self):
        from graphrag_app.schemas.configuration.dto.qa_config_sections_dto import SelfCheckConfig
        cfg = SelfCheckConfig()
        assert cfg.enabled is False
        assert cfg.max_retries == 1

    def test_retrieval_config_accepts_new_fields(self):
        from graphrag_app.schemas.configuration.dto.qa_config_sections_dto import RetrievalConfig
        rc = RetrievalConfig.model_validate({
            "context_reorder": {"enabled": True, "min_chunks": 5},
            "self_check": {"enabled": True, "llm_config_id": 7, "max_retries": 2},
        })
        assert rc.context_reorder.min_chunks == 5
        assert rc.self_check.llm_config_id == 7
        assert rc.self_check.max_retries == 2
