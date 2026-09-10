"""graphrag_app DocumentQAService 单元测试

聚焦可纯单元测试的静态方法与辅助逻辑；
涉及 LangGraph / DB 的整合流程在集成测试层覆盖。
"""
from unittest.mock import AsyncMock, MagicMock, patch

import asyncio
import pytest

from rag_workbench.rag.services.chat.qa_service import (
    DocumentQAService,
    _build_intent_system_prompt,
    _kb_context_from_snapshot,
)
from rag_workbench.rag.services.retrieval.search_types import (
    VectorSearchResultItem,
    RerankResultItem,
)


def _make_mock_session():
    session = AsyncMock()
    session.execute = AsyncMock()
    session.close = AsyncMock()
    return session


def _make_vector_result(doc_id: str, score: float, rank: int = 1) -> VectorSearchResultItem:
    return VectorSearchResultItem(
        id=doc_id,
        content=f"content of {doc_id}",
        score=score,
        raw_score=score,
        rank=rank,
    )


def _make_rerank_result(doc_id: str, rerank_score: float, original_score: float = 0.8) -> RerankResultItem:
    return RerankResultItem(
        id=doc_id,
        original_rank=1,
        original_score=original_score,
        original_raw_score=original_score,
        score=rerank_score,
        content=f"content of {doc_id}",
        rerank_score=rerank_score,
        rerank_rank=1,
        score_delta=rerank_score - original_score,
        rank_delta=0,
    )


@pytest.fixture
def mock_session():
    return _make_mock_session()


@pytest.fixture
def qa_service(mock_session):
    return DocumentQAService(mock_session)


class TestShouldRewriteQuery:
    def test_should_rewrite_with_context_always_true(self):
        """有对话上下文时始终触发重写"""
        result = DocumentQAService._should_rewrite_query("什么是机器学习", has_context=True)
        assert result is True

    def test_should_rewrite_very_short_query(self):
        """极短问题（≤4字）触发重写"""
        result = DocumentQAService._should_rewrite_query("你好", has_context=False)
        assert result is True

    def test_should_rewrite_trigger_phrase_present(self):
        """含触发短语时触发重写"""
        result = DocumentQAService._should_rewrite_query("重新回答上面的问题", has_context=False)
        assert result is True

    def test_should_not_rewrite_normal_question(self):
        """正常无歧义问题且无上下文时不触发重写"""
        result = DocumentQAService._should_rewrite_query("什么是向量数据库的工作原理", has_context=False)
        assert result is False

    def test_should_not_rewrite_empty_question(self):
        """空问题不触发重写"""
        result = DocumentQAService._should_rewrite_query("", has_context=False)
        assert result is False


class TestIsValidRewrite:
    def test_valid_rewrite_passes(self):
        """合法改写通过校验"""
        original = "它是什么东西"
        rewritten = "向量数据库是什么"
        assert DocumentQAService._is_valid_rewrite(original, rewritten) is True

    def test_rewrite_too_short_fails(self):
        """改写结果过短（<4字）校验失败"""
        assert DocumentQAService._is_valid_rewrite("这个问题的答案是什么", "无") is False

    def test_rewrite_with_refuse_keyword_fails(self):
        """改写结果含拒绝词校验失败"""
        assert DocumentQAService._is_valid_rewrite("这是什么", "无法回答该问题") is False

    def test_rewrite_too_long_fails(self):
        """改写结果远超原文长度时校验失败"""
        original = "这是什么"
        rewritten = "x" * 300
        assert DocumentQAService._is_valid_rewrite(original, rewritten) is False

    def test_rewrite_empty_fails(self):
        """改写结果为空时校验失败"""
        assert DocumentQAService._is_valid_rewrite("这是什么问题", "") is False


class TestClassifyIntent:
    async def test_classify_intent_returns_rag_when_no_fast_llm(self, qa_service):
        """无 fast_llm 时默认返回 rag 意图"""
        result = await qa_service._classify_intent(
            question="什么是 RAG",
            fast_llm=None,
            fast_llm_parameters={},
        )
        assert result == "rag"

    async def test_classify_intent_chitchat(self, qa_service):
        """fast_llm 返回 chitchat（旧标签）时统一映射为 quick_reply"""
        mock_llm_config = MagicMock()
        mock_llm_config.model_name = "test-model"
        mock_llm_config.provider = "openai"

        mock_response = MagicMock()
        mock_response.content = "chitchat"
        mock_response.input_tokens = 10
        mock_response.output_tokens = 5

        with patch.object(qa_service, "_call_llm", AsyncMock(return_value=mock_response)):
            result = await qa_service._classify_intent(
                question="你好",
                fast_llm=mock_llm_config,
                fast_llm_parameters={},
            )

        assert result == "quick_reply"

    async def test_classify_intent_out_of_scope(self, qa_service):
        """fast_llm 返回 out_of_scope（旧标签）时统一映射为 quick_reply"""
        mock_llm_config = MagicMock()
        mock_llm_config.model_name = "test-model"
        mock_llm_config.provider = "openai"

        mock_response = MagicMock()
        mock_response.content = "out_of_scope"
        mock_response.input_tokens = 10
        mock_response.output_tokens = 5

        with patch.object(qa_service, "_call_llm", AsyncMock(return_value=mock_response)):
            result = await qa_service._classify_intent(
                question="明天天气如何",
                fast_llm=mock_llm_config,
                fast_llm_parameters={},
            )

        assert result == "quick_reply"

    async def test_classify_intent_falls_back_to_rag_on_exception(self, qa_service):
        """fast_llm 调用异常时降级返回 rag"""
        mock_llm_config = MagicMock()
        mock_llm_config.model_name = "test-model"
        mock_llm_config.provider = "openai"

        with patch.object(qa_service, "_call_llm", AsyncMock(side_effect=Exception("timeout"))):
            result = await qa_service._classify_intent(
                question="什么是 Milvus",
                fast_llm=mock_llm_config,
                fast_llm_parameters={},
            )

        assert result == "rag"

    async def test_classify_intent_unknown_response_defaults_to_rag(self, qa_service):
        """fast_llm 返回未知意图字符串时默认 rag"""
        mock_llm_config = MagicMock()
        mock_llm_config.model_name = "test-model"
        mock_llm_config.provider = "openai"

        mock_response = MagicMock()
        mock_response.content = "unknown_value"
        mock_response.input_tokens = 5
        mock_response.output_tokens = 3

        with patch.object(qa_service, "_call_llm", AsyncMock(return_value=mock_response)):
            result = await qa_service._classify_intent(
                question="什么是检索增强",
                fast_llm=mock_llm_config,
                fast_llm_parameters={},
            )

        assert result == "rag"

    async def test_classify_intent_no_retrieval_when_adaptive_enabled(self, qa_service):
        """adaptive_routing 启用时 no_retrieval 意图正确返回"""
        mock_llm_config = MagicMock()
        mock_llm_config.model_name = "test-model"
        mock_llm_config.provider = "openai"

        mock_response = MagicMock()
        mock_response.content = "no_retrieval"
        mock_response.input_tokens = 10
        mock_response.output_tokens = 3

        adaptive = MagicMock()
        adaptive.enabled = True

        with patch.object(qa_service, "_call_llm", AsyncMock(return_value=mock_response)):
            result = await qa_service._classify_intent(
                question="什么是TCP三次握手",
                fast_llm=mock_llm_config,
                fast_llm_parameters={},
                adaptive_routing=adaptive,
            )

        assert result == "no_retrieval"

    async def test_classify_intent_web_search_when_adaptive_enabled(self, qa_service):
        """adaptive_routing 启用时 LLM 返回 web_search（提示词中不再包含此选项）→ 默认降级为 rag"""
        mock_llm_config = MagicMock()
        mock_llm_config.model_name = "test-model"
        mock_llm_config.provider = "openai"

        mock_response = MagicMock()
        mock_response.content = "web_search"
        mock_response.input_tokens = 10
        mock_response.output_tokens = 3

        adaptive = MagicMock()
        adaptive.enabled = True

        with patch.object(qa_service, "_call_llm", AsyncMock(return_value=mock_response)):
            result = await qa_service._classify_intent(
                question="今天上海天气怎么样",
                fast_llm=mock_llm_config,
                fast_llm_parameters={},
                adaptive_routing=adaptive,
            )

        assert result == "rag"

    async def test_classify_intent_no_retrieval_ignored_when_adaptive_disabled(self, qa_service):
        """adaptive_routing 未启用时 LLM 返回 no_retrieval → 默认为 rag"""
        mock_llm_config = MagicMock()
        mock_llm_config.model_name = "test-model"
        mock_llm_config.provider = "openai"

        mock_response = MagicMock()
        mock_response.content = "no_retrieval"
        mock_response.input_tokens = 10
        mock_response.output_tokens = 3

        # adaptive_routing=None（未传）→ adaptive 关闭
        with patch.object(qa_service, "_call_llm", AsyncMock(return_value=mock_response)):
            result = await qa_service._classify_intent(
                question="1+1等于几",
                fast_llm=mock_llm_config,
                fast_llm_parameters={},
            )

        assert result == "rag"

    async def test_classify_intent_prompt_injects_bound_kb(self, qa_service):
        """绑库时把集合名写入分类 prompt，并改为默认检索"""
        mock_llm_config = MagicMock()
        mock_llm_config.model_name = "test-model"
        mock_llm_config.provider = "openai"

        mock_response = MagicMock()
        mock_response.content = "rag"
        mock_response.input_tokens = 10
        mock_response.output_tokens = 3

        adaptive = MagicMock()
        adaptive.enabled = True
        captured = {}

        async def _capture(system_prompt, user_prompt, *args, **kwargs):
            captured["system"] = system_prompt
            captured["user"] = user_prompt
            return mock_response

        with patch.object(qa_service, "_call_llm", AsyncMock(side_effect=_capture)):
            result = await qa_service._classify_intent(
                question="韩立是如何秒杀天哭的",
                fast_llm=mock_llm_config,
                fast_llm_parameters={},
                adaptive_routing=adaptive,
                kb_snapshot={
                    "collection_name": "story",
                    "vector_db_name": "default",
                    "provider": "Milvus",
                },
            )

        assert result == "rag"
        assert "story" in captured["system"]
        assert "story" in captured["user"]
        assert "拿不准时，归为 `rag`" in captured["system"]
        assert "最大化降低检索开销" not in captured["system"]
        assert "公开静态知识" not in captured["system"]


class TestIntentPromptHelpers:
    def test_kb_context_from_snapshot_formats_collection(self):
        text = _kb_context_from_snapshot({
            "collection_name": "story",
            "vector_db_name": "default",
            "provider": "Milvus",
        })
        assert "story" in text
        assert "default" in text
        assert "Milvus" in text

    def test_kb_context_from_snapshot_empty_without_collection(self):
        assert _kb_context_from_snapshot({}) == ""
        assert _kb_context_from_snapshot(None) == ""

    def test_adaptive_prompt_defaults_to_retrieve_when_kb_bound(self):
        prompt = _build_intent_system_prompt(
            adaptive_enabled=True,
            kb_snapshot={"collection_name": "story"},
        )
        assert "集合「story」" in prompt
        assert "默认检索" in prompt
        assert "纯数学计算" in prompt
        assert "最大化降低检索开销" not in prompt

    def test_adaptive_prompt_without_snapshot_still_prefers_rag(self):
        prompt = _build_intent_system_prompt(adaptive_enabled=True, kb_snapshot=None)
        assert "未提供具体集合信息" in prompt
        assert "拿不准时，归为 `rag`" in prompt


class TestRewriteQuery:
    async def test_rewrite_query_with_user_preferences(self, qa_service):
        """有用户偏好时偏好词拼入 prompt"""
        mock_llm = MagicMock()
        mock_llm.model_name = "test"
        mock_llm.provider = "openai"

        mock_response = MagicMock()
        mock_response.content = "向量数据库如何存储数据"
        mock_response.input_tokens = 20
        mock_response.output_tokens = 10

        with patch.object(qa_service, "_call_llm", AsyncMock(return_value=mock_response)):
            result = await qa_service._rewrite_query(
                question="它如何存储",
                memory_context="讨论了向量数据库",
                fast_llm=mock_llm,
                fast_llm_parameters={},
                fast_llm_config=None,
                user_preferences=["向量", "数据库", "RAG"],
            )

        assert result == "向量数据库如何存储数据"


    async def test_rewrite_query_with_rewrite_scene_template(self, qa_service, mock_session):
        """rewrite_scene 有 prompt_template_id 时查 DB 获取模板"""
        mock_llm = MagicMock()
        mock_llm.model_name = "test"
        mock_llm.provider = "openai"

        rewrite_scene = MagicMock()
        rewrite_scene.prompt_template_id = 42

        from rag_workbench.rag.models.prompt_template import PromptTemplate
        template = MagicMock(spec=PromptTemplate)
        template.system_prompt = "重写系统"
        template.user_prompt_template = "重写用户{question}"

        db_result = MagicMock()
        db_result.scalar_one_or_none.return_value = template
        mock_session.execute = AsyncMock(return_value=db_result)

        mock_response = MagicMock()
        mock_response.content = "向量数据库索引结构"
        mock_response.input_tokens = 10
        mock_response.output_tokens = 5

        with patch("rag_workbench.rag.services.chat.qa_service.render_template", return_value="渲染后"):
            with patch.object(qa_service, "_call_llm", AsyncMock(return_value=mock_response)):
                result = await qa_service._rewrite_query(
                    question="它是什么结构",
                    memory_context="讨论了向量数据库",
                    fast_llm=mock_llm,
                    fast_llm_parameters={},
                    fast_llm_config=None,
                    rewrite_scene=rewrite_scene,
                )

        assert result == "向量数据库索引结构"

    async def test_rewrite_query_returns_original_when_same_content(self, qa_service):
        """重写结果与原文相似度 >= 0.92 时返回原问题"""
        mock_llm = MagicMock()
        mock_llm.model_name = "test"
        mock_llm.provider = "openai"

        original = "什么是向量数据库"
        rewritten = "什么是向量数据库"

        mock_response = MagicMock()
        mock_response.content = rewritten
        mock_response.input_tokens = 10
        mock_response.output_tokens = 5

        with patch.object(qa_service, "_call_llm", AsyncMock(return_value=mock_response)):
            result = await qa_service._rewrite_query(
                question=original,
                memory_context="有上下文",
                fast_llm=mock_llm,
                fast_llm_parameters={},
                fast_llm_config=None,
            )

        assert result == original

    async def test_rewrite_query_returns_original_when_no_fast_llm(self, qa_service):
        """无 fast_llm 时直接返回原问题"""
        result = await qa_service._rewrite_query(
            question="什么是向量数据库",
            memory_context="",
            fast_llm=None,
            fast_llm_parameters={},
            fast_llm_config=None,
        )
        assert result == "什么是向量数据库"

    async def test_rewrite_query_skips_rewrite_for_no_context(self, qa_service):
        """无上下文且问题清晰时跳过重写"""
        mock_llm_config = MagicMock()
        result = await qa_service._rewrite_query(
            question="向量数据库有什么优势",
            memory_context="",
            fast_llm=mock_llm_config,
            fast_llm_parameters={},
            fast_llm_config=None,
        )
        assert result == "向量数据库有什么优势"

    async def test_rewrite_query_returns_original_when_llm_fails(self, qa_service):
        """LLM 调用失败时降级返回原问题"""
        mock_llm_config = MagicMock()
        mock_llm_config.model_name = "test"
        mock_llm_config.provider = "openai"

        with patch.object(qa_service, "_call_llm", AsyncMock(side_effect=Exception("network error"))):
            result = await qa_service._rewrite_query(
                question="它有什么特点",
                memory_context="上文讨论了向量数据库",
                fast_llm=mock_llm_config,
                fast_llm_parameters={},
                fast_llm_config=None,
            )

        assert result == "它有什么特点"

    async def test_rewrite_query_with_long_term_memories_and_profile(self, qa_service):
        """传递长期记忆和用户画像时拼入 prompt 且 LLM 正常返回"""
        mock_llm = MagicMock()
        mock_llm.model_name = "test"
        mock_llm.provider = "openai"

        mock_response = MagicMock()
        mock_response.content = "向量数据库如何存储数据"
        mock_response.input_tokens = 20
        mock_response.output_tokens = 10

        call_llm_mock = AsyncMock(return_value=mock_response)
        with patch.object(qa_service, "_call_llm", call_llm_mock):
            result = await qa_service._rewrite_query(
                question="它如何存储",
                memory_context="讨论了向量数据库",
                fast_llm=mock_llm,
                fast_llm_parameters={},
                fast_llm_config=None,
                user_preferences=["向量", "数据库"],
                long_term_memories=["用户在 2026 年主要使用向量数据库进行 RAG 构建", "偏好使用 Python"],
                user_profile="工作角色为 AI 工程师",
            )

        assert result == "向量数据库如何存储数据"
        # 验证 prompt 中包含了长期记忆与用户画像
        called_args, called_kwargs = call_llm_mock.call_args
        user_prompt = called_args[1]
        assert "【用户长期画像背景】工作角色为 AI 工程师" in user_prompt
        assert "【跨会话长期记忆/事实】用户在 2026 年主要使用向量数据库进行 RAG 构建; 偏好使用 Python" in user_prompt

    async def test_rewrite_query_runs_with_profile_even_without_history(self, qa_service):
        """无 STM 尾巴但有画像/长期记忆时仍进入规划"""
        mock_llm = MagicMock()
        mock_llm.model_name = "test"
        mock_llm.provider = "openai"
        mock_response = MagicMock()
        mock_response.content = "韩立击杀天哭时的修为"
        mock_response.input_tokens = 10
        mock_response.output_tokens = 8

        with patch.object(qa_service, "_call_llm", AsyncMock(return_value=mock_response)):
            result = await qa_service._rewrite_query(
                question="当时才对吧",
                memory_context="",
                fast_llm=mock_llm,
                fast_llm_parameters={},
                fast_llm_config=None,
                long_term_memories=["用户在追问凡人修仙传剧情"],
                user_profile="偏好仙侠设定",
            )
        assert result == "韩立击杀天哭时的修为"


class TestSafeDuration:
    def test_safe_duration_returns_zero_for_negative(self):
        """_safe_duration 对负数返回 0"""
        from rag_workbench.rag.services.chat.qa_service import _safe_duration
        assert _safe_duration(-1.0) == 0.0

    def test_safe_duration_returns_zero_for_none(self):
        """_safe_duration 对 None 返回 0"""
        from rag_workbench.rag.services.chat.qa_service import _safe_duration
        assert _safe_duration(None) == 0.0

    def test_safe_duration_returns_value_when_positive(self):
        """_safe_duration 正数原样返回"""
        from rag_workbench.rag.services.chat.qa_service import _safe_duration
        assert _safe_duration(1.5) == 1.5


class TestGetPureSearchTime:
    def test_returns_search_minus_rerank(self):
        from rag_workbench.rag.services.chat.qa_service import _get_pure_search_time
        assert abs(_get_pure_search_time(2.0, 0.5) - 1.5) < 1e-9

    def test_returns_zero_when_rerank_exceeds_search(self):
        from rag_workbench.rag.services.chat.qa_service import _get_pure_search_time
        assert _get_pure_search_time(0.3, 1.0) == 0.0

    def test_returns_search_when_no_rerank(self):
        from rag_workbench.rag.services.chat.qa_service import _get_pure_search_time
        assert abs(_get_pure_search_time(1.5, None) - 1.5) < 1e-9


class TestGetAnswerGenerationTime:
    def test_returns_llm_minus_reasoning(self):
        from rag_workbench.rag.services.chat.qa_service import _get_answer_generation_time
        assert abs(_get_answer_generation_time(3.0, 1.0) - 2.0) < 1e-9

    def test_returns_zero_when_reasoning_exceeds_total(self):
        from rag_workbench.rag.services.chat.qa_service import _get_answer_generation_time
        assert _get_answer_generation_time(0.5, 2.0) == 0.0

    def test_returns_total_when_no_reasoning(self):
        from rag_workbench.rag.services.chat.qa_service import _get_answer_generation_time
        assert abs(_get_answer_generation_time(2.5, None) - 2.5) < 1e-9


class TestContainsReasoningMarkers:
    def test_detects_think_tag(self):
        assert DocumentQAService._contains_reasoning_markers("<think>分析一下</think>") is True

    def test_detects_chinese_think_label(self):
        assert DocumentQAService._contains_reasoning_markers("【思考】这是推理过程") is True

    def test_returns_false_for_plain_answer(self):
        assert DocumentQAService._contains_reasoning_markers("向量数据库是一种数据库") is False

    def test_returns_false_for_empty(self):
        assert DocumentQAService._contains_reasoning_markers("") is False

    def test_detects_step_by_step_phrase(self):
        assert DocumentQAService._contains_reasoning_markers("让我一步步分析这个问题") is True


class TestCollectThinkingParams:
    def test_collects_from_flat_shape(self):
        params = {"temperature": 0.7, "enable_thinking": True, "max_tokens": 1000}
        result = DocumentQAService._collect_thinking_params(params)
        assert "enable_thinking" in result

    def test_collects_from_nested_provider_extra(self):
        params = {
            "default_parameters": {"max_tokens": 1000},
            "provider_extra": {"enable_thinking": True, "thinking_budget": 8192},
        }
        result = DocumentQAService._collect_thinking_params(params)
        assert "enable_thinking" in result
        assert "thinking_budget" in result

    def test_returns_empty_for_none_params(self):
        result = DocumentQAService._collect_thinking_params({})
        assert result == {}

    def test_ignores_non_thinking_keys(self):
        params = {"temperature": 0.7, "max_tokens": 2048}
        result = DocumentQAService._collect_thinking_params(params)
        assert result == {}


class TestDetectThinkingEnabled:
    def _make_llm_config(self, provider_extra=None):
        from rag_workbench.schemas.common.runtime_config import LLMRuntimeConfig
        return LLMRuntimeConfig(
            id=1, provider="openai", model_name="gpt-4o",
            model_display_name="GPT-4o", base_url=None, api_key_env=None,
            max_input_tokens=128000, max_output_tokens=4096, context_window=128000,
            supports_reasoning=False, supports_streaming=True, supports_vision=False,
            supports_function=True, default_parameters={},
            provider_extra=provider_extra or {},
            extra_headers=None, is_enabled=True, deleted_flag=False,
        )

    def test_returns_false_when_no_thinking(self):
        cfg = self._make_llm_config()
        assert DocumentQAService._detect_thinking_enabled(cfg, {}) is False

    def test_returns_true_when_flat_enable_thinking(self):
        cfg = self._make_llm_config()
        assert DocumentQAService._detect_thinking_enabled(cfg, {"enable_thinking": True}) is True

    def test_returns_true_when_provider_extra_enable_thinking(self):
        cfg = self._make_llm_config(provider_extra={"enable_thinking": True})
        assert DocumentQAService._detect_thinking_enabled(cfg, {}) is True

    def test_returns_true_when_nested_provider_extra(self):
        cfg = self._make_llm_config()
        params = {"provider_extra": {"enable_thinking": True}}
        assert DocumentQAService._detect_thinking_enabled(cfg, params) is True

    def test_supports_reasoning_alone_returns_false(self):
        self._make_llm_config()
        from rag_workbench.schemas.common.runtime_config import LLMRuntimeConfig
        cfg2 = LLMRuntimeConfig(
            id=1, provider="openai", model_name="o1",
            model_display_name="o1", base_url=None, api_key_env=None,
            max_input_tokens=128000, max_output_tokens=4096, context_window=128000,
            supports_reasoning=True, supports_streaming=True, supports_vision=False,
            supports_function=True, default_parameters={}, provider_extra={},
            extra_headers=None, is_enabled=True, deleted_flag=False,
        )
        assert DocumentQAService._detect_thinking_enabled(cfg2, {}) is False


class TestSanitizeLLMParameters:
    def _make_llm_config(self, provider="openai"):
        from rag_workbench.schemas.common.runtime_config import LLMRuntimeConfig
        return LLMRuntimeConfig(
            id=1, provider=provider, model_name="gpt-4o",
            model_display_name="GPT-4o", base_url=None, api_key_env=None,
            max_input_tokens=128000, max_output_tokens=4096, context_window=128000,
            supports_reasoning=False, supports_streaming=True, supports_vision=False,
            supports_function=True, default_parameters={}, provider_extra={},
            extra_headers=None, is_enabled=True, deleted_flag=False,
        )

    def test_strips_legacy_keys_from_flat(self):
        cfg = self._make_llm_config()
        params = {"temperature": 0.7, "stream": True, "api_key": "secret", "max_tokens": 1000}
        result = DocumentQAService._sanitize_llm_parameters(cfg, params)
        assert "stream" not in result
        assert "api_key" not in result
        assert result.get("temperature") == 0.7

    def test_strips_none_values(self):
        cfg = self._make_llm_config()
        params = {"temperature": None, "max_tokens": 1000}
        result = DocumentQAService._sanitize_llm_parameters(cfg, params)
        assert "temperature" not in result

    def test_empty_params_returns_empty(self):
        cfg = self._make_llm_config()
        result = DocumentQAService._sanitize_llm_parameters(cfg, {})
        assert result == {}

    def test_nested_shape_strips_legacy_from_default_parameters(self):
        cfg = self._make_llm_config()
        params = {
            "default_parameters": {"max_tokens": 1000, "stream": True, "result_format": "text"},
            "provider_extra": {},
        }
        result = DocumentQAService._sanitize_llm_parameters(cfg, params)
        defaults = result.get("default_parameters", {})
        assert "stream" not in defaults
        assert "result_format" not in defaults
        assert defaults.get("max_tokens") == 1000

    def test_alibaba_thinking_budget_injected(self):
        cfg = self._make_llm_config(provider="alibaba")
        params = {"enable_thinking": True}
        result = DocumentQAService._sanitize_llm_parameters(cfg, params)
        assert result.get("thinking_budget") == 8192

    def test_alibaba_nested_thinking_budget_injected(self):
        cfg = self._make_llm_config(provider="alibaba")
        params = {
            "default_parameters": {},
            "provider_extra": {"enable_thinking": True},
        }
        result = DocumentQAService._sanitize_llm_parameters(cfg, params)
        extra = result.get("provider_extra", {})
        assert extra.get("thinking_budget") == 8192

    def test_alibaba_max_tokens_raised_above_budget(self):
        cfg = self._make_llm_config(provider="alibaba")
        params = {
            "default_parameters": {"max_tokens": 100},
            "provider_extra": {"enable_thinking": True, "thinking_budget": 8192},
        }
        result = DocumentQAService._sanitize_llm_parameters(cfg, params)
        defaults = result.get("default_parameters", {})
        assert defaults["max_tokens"] > 8192

    def test_top_level_override_folded_into_defaults(self):
        cfg = self._make_llm_config()
        params = {
            "default_parameters": {"temperature": 0.5},
            "provider_extra": {},
            "max_tokens": 2048,
        }
        result = DocumentQAService._sanitize_llm_parameters(cfg, params)
        defaults = result.get("default_parameters", {})
        assert defaults.get("max_tokens") == 2048

    def test_extra_headers_preserved_at_top_level(self):
        cfg = self._make_llm_config()
        params = {
            "default_parameters": {},
            "provider_extra": {},
            "extra_headers": {"X-Custom": "value"},
        }
        result = DocumentQAService._sanitize_llm_parameters(cfg, params)
        assert result.get("extra_headers") == {"X-Custom": "value"}


class TestBuildStats:
    def _make_ctx(self, early_answer=None, early_reason=None, rerank_time=None, rerank_tokens=None):
        from rag_workbench.rag.services.chat.qa_service import _QAContext
        return _QAContext(
            resolved=None,
            memory_context="",
            memory_tokens=0,
            memory_stats={},
            query_text="test",
            search_results=None,
            search_time=0.5,
            rerank_time=rerank_time,
            rerank_tokens=rerank_tokens,
            early_answer=early_answer,
            early_reason=early_reason,
        )

    def test_early_answer_returns_zero_search_time(self):
        ctx = self._make_ctx(early_answer="你好", early_reason="chitchat")
        stats = DocumentQAService._build_stats(ctx, total_time=0.1)
        assert stats.search_time == 0.0
        assert stats.rerank_time is None

    def test_no_retrieval_hit_preserves_search_time(self):
        ctx = self._make_ctx(early_answer="未命中", early_reason="no_retrieval_hit", rerank_time=0.1)
        stats = DocumentQAService._build_stats(ctx, total_time=1.0)
        assert stats.search_time >= 0.0

    def test_normal_flow_populates_stats(self):
        ctx = self._make_ctx()
        stats = DocumentQAService._build_stats(
            ctx,
            total_time=2.0,
            generation_time=1.5,
            input_tokens=100,
            output_tokens=50,
            total_tokens=150,
        )
        assert stats.total_time == 2.0
        assert stats.input_tokens == 100
        assert stats.output_tokens == 50

    def test_rerank_tokens_included_when_has_search(self):
        ctx = self._make_ctx(rerank_tokens=200)
        stats = DocumentQAService._build_stats(ctx, total_time=1.0)
        assert stats.rerank_tokens == 200

    def test_reasoning_tokens_propagated(self):
        ctx = self._make_ctx()
        stats = DocumentQAService._build_stats(ctx, total_time=1.0, reasoning_tokens=300, reasoning_time=0.8)
        assert stats.reasoning_tokens == 300
        assert stats.reasoning_time == 0.8


class TestExtractContentFromResult:
    def test_extracts_from_content_field(self, qa_service):
        result = MagicMock()
        result.content = "正文内容"
        assert qa_service._extract_content_from_result(result) == "正文内容"

    def test_falls_back_to_custom_fields_text(self, qa_service):
        result = MagicMock(spec=["custom_fields", "metadata"])
        result.content = ""
        result.custom_fields = {"text": "来自custom_fields"}
        result.metadata = {}
        assert qa_service._extract_content_from_result(result) == "来自custom_fields"

    def test_falls_back_to_metadata_text(self, qa_service):
        result = MagicMock(spec=["custom_fields", "metadata"])
        result.content = ""
        result.custom_fields = {}
        result.metadata = {"text": "来自metadata"}
        assert qa_service._extract_content_from_result(result) == "来自metadata"

    def test_returns_empty_when_all_fields_empty(self, qa_service):
        result = MagicMock(spec=["custom_fields", "metadata"])
        result.content = ""
        result.custom_fields = {}
        result.metadata = {}
        assert qa_service._extract_content_from_result(result) == ""


class TestBuildCitationInstruction:
    def test_includes_doc_count(self, qa_service):
        instruction = qa_service._build_citation_instruction(5)
        assert "1-5" in instruction
        assert "[doc:N]" in instruction
        assert "[mem]" in instruction

    def test_single_doc(self, qa_service):
        instruction = qa_service._build_citation_instruction(1)
        assert "1-1" in instruction
        assert "[doc:N]" in instruction

    def test_requires_final_answer_doc_markers(self, qa_service):
        instruction = qa_service._build_citation_instruction(3)
        assert "最终回答" in instruction
        assert "禁止用 [mem] 代替" in instruction
        assert "禁止输出「原文依据」章节" in instruction


class TestNormalizeCitationMarkers:
    def test_unwraps_backticked_doc_ref(self, qa_service):
        assert qa_service._normalize_citation_markers("见 `[doc:2]`。") == "见 [doc:2]。"

    def test_unwraps_backticked_mem_ref(self, qa_service):
        assert qa_service._normalize_citation_markers("见 `[mem]`。") == "见 [mem]。"

    def test_converts_fullwidth_brackets(self, qa_service):
        assert qa_service._normalize_citation_markers("见【doc:3】和【mem】") == "见[doc:3]和[mem]"


class TestRepairAnswerCitations:
    def test_keeps_answer_that_already_has_doc_refs(self, qa_service):
        answer = "韩立是炼气期。[doc:2]"
        assert qa_service._repair_answer_citations(answer, "思考 [doc:9]", memory_used=False) == answer

    def test_strips_mem_when_memory_not_used(self, qa_service):
        repaired = qa_service._repair_answer_citations(
            "依据一 [mem]\n依据二 [mem]",
            "检索了 [doc:1] 和 [doc:4]",
            memory_used=False,
        )
        assert "[mem]" not in repaired
        assert "[doc:1]" not in repaired
        assert "[doc:4]" not in repaired
        assert "原文依据" not in repaired

    def test_keeps_mem_when_memory_used(self, qa_service):
        repaired = qa_service._repair_answer_citations(
            "结合上文 [mem]",
            "参考 [doc:2]",
            memory_used=True,
        )
        assert "[mem]" in repaired
        assert "[doc:2]" not in repaired

    def test_does_not_backfill_reasoning_refs(self, qa_service):
        repaired = qa_service._repair_answer_citations(
            "结论：韩立胜了。",
            "根据 [doc:7] 和 [doc:1]",
            memory_used=False,
        )
        assert repaired == "结论：韩立胜了。"
        assert "原文依据" not in repaired
        assert "[doc:" not in repaired

    def test_no_reasoning_refs_leaves_answer(self, qa_service):
        answer = "没有引用的回答。"
        assert qa_service._repair_answer_citations(answer, "纯推理", memory_used=False) == answer

    def test_strips_source_footer_keeps_inline_refs(self, qa_service):
        repaired = qa_service._repair_answer_citations(
            "韩立当时已是炼气期后期。[doc:2]\n\n原文依据：[doc:1] [doc:2] [doc:50]",
            "思考 [doc:1] [doc:2] [doc:50]",
            memory_used=False,
        )
        assert repaired == "韩立当时已是炼气期后期。[doc:2]"
        assert "原文依据" not in repaired
        assert "[doc:1]" not in repaired
        assert "[doc:50]" not in repaired

    def test_strips_heading_source_footer(self, qa_service):
        repaired = qa_service._repair_answer_citations(
            "结论：韩立胜了。[doc:2]\n\n## 原文依据\n[doc:1] [doc:2]",
            "",
            memory_used=False,
        )
        assert repaired == "结论：韩立胜了。[doc:2]"
        assert "原文依据" not in repaired

    def test_strips_trailing_citation_only_lines(self, qa_service):
        repaired = qa_service._repair_answer_citations(
            "韩立胜了。[doc:3]\n\n[doc:1] [doc:2] [doc:3] [doc:4]",
            "",
            memory_used=False,
        )
        assert repaired == "韩立胜了。[doc:3]"

    def test_refuse_answer_skips_reasoning_refs(self, qa_service):
        repaired = qa_service._repair_answer_citations(
            "**无法回答：上下文未提及。**",
            "检索了 [doc:1] [doc:2] [doc:46]",
            memory_used=False,
        )
        assert repaired == "**无法回答：上下文未提及。**"
        assert "原文依据" not in repaired
        assert "[doc:" not in repaired

    def test_refuse_answer_strips_existing_source_footer(self, qa_service):
        repaired = qa_service._repair_answer_citations(
            "无法回答：上下文未提及。\n\n原文依据：[doc:1] [doc:2]",
            "思考 [doc:3]",
            memory_used=False,
        )
        assert repaired == "无法回答：上下文未提及。"
        assert "原文依据" not in repaired

    def test_refuse_after_disclaimer_and_heading_skips_reasoning_refs(self, qa_service):
        repaired = qa_service._repair_answer_citations(
            "本次回答所依赖的知识库内容与问题关联性有限，信息可能不够完整，建议以资料为准。\n\n**结论**\n无法回答：上下文未提及。",
            "检索了 [doc:1] [doc:2] [doc:46]",
            memory_used=False,
        )
        assert "原文依据" not in repaired
        assert "[doc:" not in repaired
        assert "无法回答：上下文未提及。" in repaired

    def test_refuse_footer_after_disclaimer_is_stripped(self, qa_service):
        repaired = qa_service._repair_answer_citations(
            "建议以资料为准。\n\n结论\n无法回答：上下文未提及。\n\n原文依据：[doc:1] [doc:2]",
            "思考 [doc:3]",
            memory_used=False,
        )
        assert repaired.endswith("无法回答：上下文未提及。")
        assert "原文依据" not in repaired

    def test_substantive_answer_with_refuse_phrase_does_not_backfill(self, qa_service):
        repaired = qa_service._repair_answer_citations(
            "关于具体数字上下文未提及，但韩立当时已是炼气期后期。",
            "根据 [doc:2]",
            memory_used=False,
        )
        assert repaired == "关于具体数字上下文未提及，但韩立当时已是炼气期后期。"
        assert "[doc:2]" not in repaired
        assert "原文依据" not in repaired


class TestBuildSearchRequest:
    def _make_retrieval_config(
        self, enable_rerank=False, enable_hybrid=False, top_k=5, retrieve_n=10,
        rerank_top_n=5, enable_parent_context=False,
    ):
        cfg = MagicMock()
        cfg.enable_rerank = enable_rerank
        cfg.enable_hybrid_search = enable_hybrid
        cfg.top_k = top_k
        cfg.retrieve_n = retrieve_n
        cfg.rerank_top_n = rerank_top_n
        cfg.rerank_threshold = None
        cfg.similarity_threshold = None
        cfg.hybrid_fallback_strategy = "dense_only"
        cfg.enable_parent_context = enable_parent_context
        cfg.parent_max_tokens = 8000
        return cfg

    def _make_request(self):
        from rag_workbench.schemas.chat.req.document_qa_req import DocumentQARequest
        return DocumentQARequest(
            provider="Milvus",
            vector_db_name="test_db",
            collection_name="docs",
            question="test question",
            embedding_provider="OpenAI",
            embedding_model="text-embedding-ada-002",
            llm_provider="OpenAI",
            llm_model="gpt-4o",
        )

    def test_no_rerank_no_wider_recall(self, qa_service):
        req = self._make_request()
        retrieval_cfg = self._make_retrieval_config(enable_rerank=False)
        sr = qa_service._build_search_request(req, retrieval_cfg, "query", None)
        assert sr.rerank_provider is None
        assert sr.recall_top_k is None

    def test_rerank_enabled_sets_rerank_fields(self, qa_service):
        req = self._make_request()
        retrieval_cfg = self._make_retrieval_config(enable_rerank=True)
        rerank_model = MagicMock()
        rerank_model.provider = "Cohere"
        rerank_model.model_name = "rerank-v3"
        sr = qa_service._build_search_request(req, retrieval_cfg, "query", rerank_model)
        assert sr.rerank_provider == "Cohere"
        assert sr.rerank_model == "rerank-v3"
        assert sr.recall_top_k == retrieval_cfg.retrieve_n

    def test_hybrid_search_enabled_sets_wider_recall(self, qa_service):
        req = self._make_request()
        retrieval_cfg = self._make_retrieval_config(enable_hybrid=True)
        sr = qa_service._build_search_request(req, retrieval_cfg, "query", None)
        assert sr.recall_top_k == retrieval_cfg.retrieve_n


class TestLoadSessionPreferences:
    async def test_returns_empty_when_session_not_found(self, qa_service, mock_session):
        """_load_session_preferences 会话不存在时返回空列表"""
        db_result = MagicMock()
        db_result.scalar_one_or_none.return_value = None
        mock_session.execute = AsyncMock(return_value=db_result)

        result = await qa_service._load_session_preferences(999)
        assert result == []

    async def test_returns_empty_when_no_preferences(self, qa_service, mock_session):
        """_load_session_preferences 会话无 user_preferences 时返回空列表"""
        from rag_workbench.rag.models.chat_session import ChatSession
        cs = ChatSession(id=1, user_id=1, title="t", deleted_flag=False)
        cs.metadata_json = {}
        db_result = MagicMock()
        db_result.scalar_one_or_none.return_value = cs
        mock_session.execute = AsyncMock(return_value=db_result)

        result = await qa_service._load_session_preferences(1)
        assert result == []

    async def test_returns_top10_sorted_by_frequency(self, qa_service, mock_session):
        """_load_session_preferences 返回频率最高的前10个偏好词"""
        from rag_workbench.rag.models.chat_session import ChatSession
        cs = ChatSession(id=1, user_id=1, title="t", deleted_flag=False)
        prefs = {f"term{i}": i for i in range(15)}
        cs.metadata_json = {"user_preferences": prefs}
        db_result = MagicMock()
        db_result.scalar_one_or_none.return_value = cs
        mock_session.execute = AsyncMock(return_value=db_result)

        result = await qa_service._load_session_preferences(1)
        assert len(result) == 10
        assert result[0] == "term14"


class TestSanitizeLLMParametersEdgeCases:
    def _make_llm_config(self, provider="openai"):
        from rag_workbench.schemas.common.runtime_config import LLMRuntimeConfig
        return LLMRuntimeConfig(
            id=1, provider=provider, model_name="gpt-4o",
            model_display_name="GPT-4o", base_url=None, api_key_env=None,
            max_input_tokens=128000, max_output_tokens=4096, context_window=128000,
            supports_reasoning=False, supports_streaming=True, supports_vision=False,
            supports_function=True, default_parameters={}, provider_extra={},
            extra_headers=None, is_enabled=True, deleted_flag=False,
        )

    def test_flat_alibaba_thinking_max_completion_tokens_raised(self):
        """平铺 shape 下 alibaba thinking 模型 max_completion_tokens 低于 budget 时自动提升"""
        cfg = self._make_llm_config(provider="qwen")
        params = {"enable_thinking": True, "thinking_budget": 8192, "max_completion_tokens": 100}
        result = DocumentQAService._sanitize_llm_parameters(cfg, params)
        assert result["max_completion_tokens"] > 8192

    def test_flat_non_alibaba_no_thinking_budget_injection(self):
        """非 alibaba provider 平铺 shape 不注入 thinking_budget"""
        cfg = self._make_llm_config(provider="openai")
        params = {"enable_thinking": True}
        result = DocumentQAService._sanitize_llm_parameters(cfg, params)
        assert "thinking_budget" not in result

    def test_nested_non_alibaba_no_thinking_budget_injection(self):
        """非 alibaba provider 双层 shape 不注入 thinking_budget"""
        cfg = self._make_llm_config(provider="anthropic")
        params = {
            "default_parameters": {},
            "provider_extra": {"enable_thinking": True},
        }
        result = DocumentQAService._sanitize_llm_parameters(cfg, params)
        extra = result.get("provider_extra", {})
        assert "thinking_budget" not in extra

    def test_top_level_non_std_key_folded_to_provider_extra(self):
        """顶层非标准键折叠到 provider_extra"""
        cfg = self._make_llm_config()
        params = {
            "default_parameters": {},
            "provider_extra": {},
            "custom_param": "value",
        }
        result = DocumentQAService._sanitize_llm_parameters(cfg, params)
        extra = result.get("provider_extra", {})
        assert extra.get("custom_param") == "value"

    def test_empty_string_values_stripped(self):
        """平铺 shape 空字符串值被过滤"""
        cfg = self._make_llm_config()
        params = {"temperature": "", "max_tokens": 1000}
        result = DocumentQAService._sanitize_llm_parameters(cfg, params)
        assert "temperature" not in result
        assert result.get("max_tokens") == 1000


class TestGetFastPromptTemplate:
    async def test_returns_none_when_no_fast_llm_config(self, qa_service):
        result = await qa_service._get_fast_prompt_template(None, 2)
        assert result is None

    async def test_returns_none_when_no_prompt_template_config(self, qa_service):
        fast_llm_config = MagicMock()
        fast_llm_config.prompt_template_config = None
        result = await qa_service._get_fast_prompt_template(fast_llm_config, 2)
        assert result is None

    async def test_returns_none_when_category_not_found(self, qa_service):
        fast_llm_config = MagicMock()
        cfg_item = MagicMock()
        cfg_item.category = 1
        cfg_item.enabled = True
        cfg_item.prompt_template_id = 10
        fast_llm_config.prompt_template_config = [cfg_item]
        result = await qa_service._get_fast_prompt_template(fast_llm_config, 2)
        assert result is None

    async def test_queries_db_when_template_found(self, qa_service, mock_session):
        from rag_workbench.rag.models.prompt_template import PromptTemplate
        fast_llm_config = MagicMock()
        cfg_item = MagicMock()
        cfg_item.category = 2
        cfg_item.enabled = True
        cfg_item.prompt_template_id = 99
        fast_llm_config.prompt_template_config = [cfg_item]

        template = MagicMock(spec=PromptTemplate)
        db_result = MagicMock()
        db_result.scalar_one_or_none.return_value = template
        mock_session.execute = AsyncMock(return_value=db_result)

        result = await qa_service._get_fast_prompt_template(fast_llm_config, 2)
        assert result is template


class TestPrepareQAContextGraph:
    def _make_graph_result(self):
        from rag_workbench.schemas.common.runtime_config import LLMRuntimeConfig
        answer_llm = LLMRuntimeConfig(
            id=1, provider="openai", model_name="gpt-4o",
            model_display_name="GPT-4o", base_url=None, api_key_env=None,
            max_input_tokens=30720, max_output_tokens=4096, context_window=30720,
            supports_reasoning=False, supports_streaming=True, supports_vision=False,
            supports_function=True, default_parameters={}, provider_extra={},
            extra_headers=None, is_enabled=True, deleted_flag=False,
        )
        resolved = MagicMock()
        resolved.answer_llm = answer_llm
        return {
            "config": resolved,
            "memory_context": "",
            "memory_tokens": 0,
            "memory_stats": {},
            "query_text": "什么是RAG",
            "original_query": "什么是RAG",
            "rewrite_applied": False,
            "search_results": MagicMock(),
            "search_time": 0.2,
            "rerank_time": None,
            "rerank_tokens": None,
            "intent": "rag",
            "early_answer": None,
            "early_reason": None,
            "trace_id": "test-trace-001",
        }

    async def test_prepare_qa_context_graph_returns_context(self, qa_service):
        """_prepare_qa_context_graph 正常执行图并返回 _QAContext"""
        from rag_workbench.schemas.chat.req.document_qa_req import DocumentQARequest
        from rag_workbench.rag.services.chat.qa_service import _QAContext

        request = DocumentQARequest(
            provider="Milvus", vector_db_name="db", collection_name="col",
            question="什么是RAG", embedding_provider="OpenAI",
            embedding_model="text-embedding-ada-002",
            llm_provider="openai", llm_model="gpt-4o",
        )

        graph_result = self._make_graph_result()

        async def _mock_astream_events(state, version, **kwargs):
            yield {
                "event": "on_chain_end",
                "name": "LangGraph",
                "data": {"output": graph_result},
            }

        mock_graph = MagicMock()
        mock_graph.astream_events = _mock_astream_events

        with patch("rag_workbench.rag.graph.graph.build_rag_graph", return_value=mock_graph):
            ctx = await qa_service._prepare_qa_context_graph(request)

        assert isinstance(ctx, _QAContext)
        assert ctx.query_text == "什么是RAG"
        assert ctx.intent == "rag"
        assert ctx.trace_id == "test-trace-001"

    async def test_prepare_qa_context_graph_fallback_when_no_result(self, qa_service):
        """_prepare_qa_context_graph astream_events 未返回结果时回退到 ainvoke"""
        from rag_workbench.schemas.chat.req.document_qa_req import DocumentQARequest
        from rag_workbench.rag.services.chat.qa_service import _QAContext

        request = DocumentQARequest(
            provider="Milvus", vector_db_name="db", collection_name="col",
            question="什么是RAG", embedding_provider="OpenAI",
            embedding_model="text-embedding-ada-002",
            llm_provider="openai", llm_model="gpt-4o",
        )

        graph_result = self._make_graph_result()

        async def _mock_astream_events_no_result(state, version, **kwargs):
            yield {"event": "on_chain_start", "name": "classify_intent", "data": {}}

        mock_graph = MagicMock()
        mock_graph.astream_events = _mock_astream_events_no_result
        mock_graph.ainvoke = AsyncMock(return_value=graph_result)

        with patch("rag_workbench.rag.graph.graph.build_rag_graph", return_value=mock_graph):
            ctx = await qa_service._prepare_qa_context_graph(request)

        assert isinstance(ctx, _QAContext)
        mock_graph.ainvoke.assert_called_once()

    async def test_prepare_qa_context_graph_stream_yields_node_progress(self, qa_service):
        """_prepare_qa_context_graph_stream 推送节点进度事件"""
        from rag_workbench.schemas.chat.req.document_qa_req import DocumentQARequest

        request = DocumentQARequest(
            provider="Milvus", vector_db_name="db", collection_name="col",
            question="什么是RAG", embedding_provider="OpenAI",
            embedding_model="text-embedding-ada-002",
            llm_provider="openai", llm_model="gpt-4o",
        )

        graph_result = self._make_graph_result()

        async def _mock_astream_events(state, version, **kwargs):
            yield {"event": "on_chain_start", "name": "classify_intent", "data": {}}
            yield {"event": "on_chain_end", "name": "classify_intent", "data": {}}
            yield {
                "event": "on_chain_end",
                "name": "LangGraph",
                "data": {"output": graph_result},
            }

        mock_graph = MagicMock()
        mock_graph.astream_events = _mock_astream_events

        with patch("rag_workbench.rag.graph.graph.build_rag_graph", return_value=mock_graph):
            events = []
            async for event in qa_service._prepare_qa_context_graph_stream(request):
                events.append(event)

        node_progress = [e for e in events if e.get("type") == "node_progress"]
        context_ready = [e for e in events if e.get("type") == "context_ready"]

        assert len(node_progress) >= 2
        assert len(context_ready) == 1

    async def test_prepare_qa_context_graph_stream_skips_special_nodes(self, qa_service):
        """_prepare_qa_context_graph_stream 跳过 __start__/__end__/LangGraph 节点事件"""
        from rag_workbench.schemas.chat.req.document_qa_req import DocumentQARequest

        request = DocumentQARequest(
            provider="Milvus", vector_db_name="db", collection_name="col",
            question="什么是RAG", embedding_provider="OpenAI",
            embedding_model="text-embedding-ada-002",
            llm_provider="openai", llm_model="gpt-4o",
        )

        graph_result = self._make_graph_result()

        async def _mock_astream_events(state, version, **kwargs):
            yield {"event": "on_chain_start", "name": "__start__", "data": {}}
            yield {"event": "on_chain_end", "name": "__end__", "data": {}}
            yield {
                "event": "on_chain_end",
                "name": "LangGraph",
                "data": {"output": graph_result},
            }

        mock_graph = MagicMock()
        mock_graph.astream_events = _mock_astream_events

        with patch("rag_workbench.rag.graph.graph.build_rag_graph", return_value=mock_graph):
            events = []
            async for event in qa_service._prepare_qa_context_graph_stream(request):
                events.append(event)

        node_progress = [e for e in events if e.get("type") == "node_progress"]
        assert len(node_progress) == 0


class TestQAServiceCallLLM:
    async def test_call_llm_invokes_runnable(self, qa_service):
        from rag_workbench.schemas.common.runtime_config import LLMRuntimeConfig
        llm_cfg = LLMRuntimeConfig(
            id=1, provider="openai", model_name="gpt-4o",
            model_display_name="GPT-4o", base_url=None, api_key_env=None,
            max_input_tokens=128000, max_output_tokens=4096, context_window=128000,
            supports_reasoning=False, supports_streaming=True, supports_vision=False,
            supports_function=True, default_parameters={}, provider_extra={},
            extra_headers=None, is_enabled=True, deleted_flag=False,
        )
        mock_response = MagicMock()
        mock_response.content = "答案"
        mock_response.input_tokens = 10
        mock_response.output_tokens = 5

        with patch("rag_workbench.rag.services.chat.qa_service.LLMRunnable") as mock_runnable_cls:
            instance = AsyncMock()
            instance.ainvoke = AsyncMock(return_value=mock_response)
            mock_runnable_cls.return_value = instance

            result = await qa_service._call_llm(
                "system", "user", llm_cfg, {"max_tokens": 100}, stream=False, purpose="测试"
            )

        assert result.content == "答案"

    async def test_call_llm_stream_yields_chunks(self, qa_service):
        from rag_workbench.schemas.common.runtime_config import LLMRuntimeConfig
        llm_cfg = LLMRuntimeConfig(
            id=1, provider="openai", model_name="gpt-4o",
            model_display_name="GPT-4o", base_url=None, api_key_env=None,
            max_input_tokens=128000, max_output_tokens=4096, context_window=128000,
            supports_reasoning=False, supports_streaming=True, supports_vision=False,
            supports_function=True, default_parameters={}, provider_extra={},
            extra_headers=None, is_enabled=True, deleted_flag=False,
        )

        async def _mock_stream():
            from rag_workbench.engine.llm.types import StreamChunk as LLMStreamChunk, StreamChunkType as LLMStreamChunkType
            yield LLMStreamChunk(type=LLMStreamChunkType.TOKEN, content="Hello")
            yield LLMStreamChunk(type=LLMStreamChunkType.TOKEN, content=" World")

        with patch("rag_workbench.rag.services.chat.qa_service.LLMRunnable") as mock_runnable_cls:
            instance = MagicMock()
            instance.astream_chunks = MagicMock(return_value=_mock_stream())
            mock_runnable_cls.return_value = instance

            chunks = []
            async for chunk in qa_service._call_llm_stream("system", "user", llm_cfg, {}, purpose="测试"):
                chunks.append(chunk)

        assert len(chunks) == 2
        assert chunks[0].content == "Hello"


class TestQAEarlyReturnPath:
    def _make_minimal_llm_config(self, provider="openai"):
        from rag_workbench.schemas.common.runtime_config import LLMRuntimeConfig
        return LLMRuntimeConfig(
            id=1, provider=provider, model_name="gpt-4o",
            model_display_name="GPT-4o", base_url=None, api_key_env=None,
            max_input_tokens=30720, max_output_tokens=4096, context_window=30720,
            supports_reasoning=False, supports_streaming=True, supports_vision=False,
            supports_function=True, default_parameters={},
            provider_extra={}, extra_headers=None, is_enabled=True, deleted_flag=False,
        )

    def _make_resolved(self, provider="openai"):
        answer_llm = self._make_minimal_llm_config(provider)
        resolved = MagicMock()
        resolved.answer_llm = answer_llm
        resolved.answer_llm_config = MagicMock()
        resolved.answer_llm_config.llm_parameters = {}
        resolved.prompt_template = None
        resolved.fast_llm = None
        resolved.fast_llm_config = MagicMock()
        resolved.fast_llm_config.llm_parameters = {}
        resolved.retrieval_config = MagicMock()
        resolved.retrieval_config.enable_rerank = False
        resolved.retrieval_config.enable_hybrid_search = False
        resolved.retrieval_config.top_k = 5
        resolved.retrieval_config.retrieve_n = 10
        resolved.retrieval_config.rerank_top_n = 5
        resolved.retrieval_config.similarity_threshold = None
        resolved.retrieval_config.hybrid_fallback_strategy = None
        resolved.retrieval_config.rerank_threshold = None
        resolved.memory_config = MagicMock()
        resolved.memory_config.enabled = False
        resolved.rerank_model = None
        resolved.rewrite_scene = None
        return resolved

    async def test_qa_returns_early_answer_for_chitchat(self, qa_service):
        from rag_workbench.rag.services.chat.qa_service import _QAContext
        from rag_workbench.schemas.chat.req.document_qa_req import DocumentQARequest
        request = DocumentQARequest(
            provider="Milvus", vector_db_name="db", collection_name="col",
            question="你好", embedding_provider="OpenAI",
            embedding_model="text-embedding-ada-002",
            llm_provider="openai", llm_model="gpt-4o",
        )
        ctx = _QAContext(
            resolved=self._make_resolved(),
            memory_context="", memory_tokens=0, memory_stats={},
            query_text="你好",
            search_results=None, search_time=0.0,
            rerank_time=None, rerank_tokens=None,
            intent="chitchat",
            early_answer="你好！很高兴为你服务。",
            early_reason="chitchat",
        )

        with patch.object(qa_service, "_prepare_qa_context_graph", AsyncMock(return_value=ctx)):
            with patch.object(qa_service.session, "close", AsyncMock()):
                result = await qa_service.qa(request)

        assert result["answer"] == "你好！很高兴为你服务。"
        assert result["search_results"] is None
        assert result["effective_contexts"] == []

    async def test_qa_returns_early_answer_for_no_retrieval_hit(self, qa_service):
        from rag_workbench.rag.services.chat.qa_service import _QAContext
        from rag_workbench.schemas.chat.req.document_qa_req import DocumentQARequest
        from unittest.mock import MagicMock as MM
        request = DocumentQARequest(
            provider="Milvus", vector_db_name="db", collection_name="col",
            question="什么是量子纠缠", embedding_provider="OpenAI",
            embedding_model="text-embedding-ada-002",
            llm_provider="openai", llm_model="gpt-4o",
        )
        mock_search = MM()
        ctx = _QAContext(
            resolved=self._make_resolved(),
            memory_context="", memory_tokens=0, memory_stats={},
            query_text="什么是量子纠缠",
            search_results=mock_search, search_time=0.3,
            rerank_time=None, rerank_tokens=None,
            intent="rag",
            early_answer="当前知识库未检索到相关内容。",
            early_reason="no_retrieval_hit",
        )

        with patch.object(qa_service, "_prepare_qa_context_graph", AsyncMock(return_value=ctx)):
            with patch.object(qa_service.session, "close", AsyncMock()):
                result = await qa_service.qa(request)

        assert result["answer"] == "当前知识库未检索到相关内容。"
        assert result["search_results"] is mock_search

    async def test_qa_stream_early_return_yields_done(self, qa_service):
        from rag_workbench.rag.services.chat.qa_service import _QAContext
        from rag_workbench.schemas.chat.req.document_qa_req import DocumentQARequest
        from rag_workbench.schemas.chat.dto.document_qa_dto import StreamChunkType
        request = DocumentQARequest(
            provider="Milvus", vector_db_name="db", collection_name="col",
            question="你好啊", embedding_provider="OpenAI",
            embedding_model="text-embedding-ada-002",
            llm_provider="openai", llm_model="gpt-4o",
        )
        ctx = _QAContext(
            resolved=self._make_resolved(),
            memory_context="", memory_tokens=0, memory_stats={},
            query_text="你好啊",
            search_results=None, search_time=0.0,
            rerank_time=None, rerank_tokens=None,
            intent="chitchat",
            early_answer="你好！",
            early_reason="chitchat",
        )

        async def _mock_graph_stream(_request):
            yield {"type": "context_ready", "context": ctx}

        with patch.object(qa_service, "_prepare_qa_context_graph_stream", side_effect=_mock_graph_stream):
            with patch.object(qa_service.session, "close", AsyncMock()):
                chunks = []
                async for chunk in qa_service.qa_stream(request):
                    chunks.append(chunk)

        types = [c.type for c in chunks]
        assert StreamChunkType.ANSWER_CHUNK in types
        assert StreamChunkType.DONE in types

    async def test_qa_stream_normal_flow_yields_answer_and_done(self, qa_service):
        from rag_workbench.rag.services.chat.qa_service import _QAContext
        from rag_workbench.schemas.chat.req.document_qa_req import DocumentQARequest
        from rag_workbench.schemas.chat.dto.document_qa_dto import StreamChunkType
        from rag_workbench.engine.llm.types import StreamChunk as LLMStreamChunk, StreamChunkType as LLMSCType

        request = DocumentQARequest(
            provider="Milvus", vector_db_name="db", collection_name="col",
            question="什么是RAG", embedding_provider="OpenAI",
            embedding_model="text-embedding-ada-002",
            llm_provider="openai", llm_model="gpt-4o",
        )

        mock_result = MagicMock()
        mock_result.results = [
            _make_vector_result("doc1", 0.9),
            _make_vector_result("doc2", 0.8),
        ]
        mock_result.results[0].score = 0.9
        mock_result.results[1].score = 0.8

        resolved = self._make_resolved()

        ctx = _QAContext(
            resolved=resolved,
            memory_context="", memory_tokens=0, memory_stats={},
            query_text="什么是RAG",
            search_results=mock_result, search_time=0.3,
            rerank_time=None, rerank_tokens=None,
            intent="rag",
            early_answer=None,
            early_reason=None,
        )

        async def _mock_graph_stream(_request):
            yield {"type": "context_ready", "context": ctx}

        async def _mock_llm_stream(*args, **kwargs):
            yield LLMStreamChunk(type=LLMSCType.TOKEN, content="RAG")
            yield LLMStreamChunk(type=LLMSCType.TOKEN, content="是检索增强生成")

        with patch.object(qa_service, "_prepare_qa_context_graph_stream", side_effect=_mock_graph_stream):
            with patch.object(qa_service.session, "close", AsyncMock()):
                with patch.object(qa_service, "_call_llm_stream", side_effect=_mock_llm_stream):
                    with patch("rag_workbench.rag.services.chat.qa_service.count_llm_tokens", return_value=50):
                        with patch("asyncio.to_thread", new_callable=AsyncMock, return_value=50):
                            chunks = []
                            async for chunk in qa_service.qa_stream(request):
                                chunks.append(chunk)

        types = [c.type for c in chunks]
        assert StreamChunkType.SEARCH_RESULT in types
        assert StreamChunkType.ANSWER_CHUNK in types
        assert StreamChunkType.DONE in types

    async def test_qa_stream_fallback_answer_when_only_reasoning(self, qa_service):
        from rag_workbench.rag.services.chat.qa_service import _QAContext
        from rag_workbench.schemas.chat.req.document_qa_req import DocumentQARequest
        from rag_workbench.schemas.chat.dto.document_qa_dto import StreamChunkType
        from rag_workbench.engine.llm.types import StreamChunk as LLMStreamChunk, StreamChunkType as LLMSCType

        request = DocumentQARequest(
            provider="Milvus", vector_db_name="db", collection_name="col",
            question="什么是RAG", embedding_provider="OpenAI",
            embedding_model="text-embedding-ada-002",
            llm_provider="openai", llm_model="gpt-4o",
        )

        mock_result = MagicMock()
        mock_result.results = [_make_vector_result("doc1", 0.9)]
        resolved = self._make_resolved()

        ctx = _QAContext(
            resolved=resolved,
            memory_context="", memory_tokens=0, memory_stats={},
            query_text="什么是RAG",
            search_results=mock_result, search_time=0.2,
            rerank_time=None, rerank_tokens=None,
            intent="rag",
        )

        async def _mock_graph_stream(_request):
            yield {"type": "context_ready", "context": ctx}

        async def _mock_llm_stream(*args, **kwargs):
            yield LLMStreamChunk(type=LLMSCType.REASONING, content="思考中...")

        with patch.object(qa_service, "_prepare_qa_context_graph_stream", side_effect=_mock_graph_stream):
            with patch.object(qa_service.session, "close", AsyncMock()):
                with patch.object(qa_service, "_call_llm_stream", side_effect=_mock_llm_stream):
                    with patch("asyncio.to_thread", new_callable=AsyncMock, return_value=10):
                        chunks = []
                        async for chunk in qa_service.qa_stream(request):
                            chunks.append(chunk)

        answer_chunks = [c for c in chunks if c.type == StreamChunkType.ANSWER_CHUNK]
        assert any("思考过程过长" in (c.content or "") for c in answer_chunks)

    async def test_qa_stream_fallback_answer_when_no_content(self, qa_service):
        from rag_workbench.rag.services.chat.qa_service import _QAContext
        from rag_workbench.schemas.chat.req.document_qa_req import DocumentQARequest
        from rag_workbench.schemas.chat.dto.document_qa_dto import StreamChunkType
        from rag_workbench.engine.llm.types import StreamChunk as LLMStreamChunk, StreamChunkType as LLMSCType

        request = DocumentQARequest(
            provider="Milvus", vector_db_name="db", collection_name="col",
            question="什么是RAG", embedding_provider="OpenAI",
            embedding_model="text-embedding-ada-002",
            llm_provider="openai", llm_model="gpt-4o",
        )
        mock_result = MagicMock()
        mock_result.results = [_make_vector_result("doc1", 0.9)]
        ctx = _QAContext(
            resolved=self._make_resolved(),
            memory_context="", memory_tokens=0, memory_stats={},
            query_text="什么是RAG",
            search_results=mock_result, search_time=0.2,
            rerank_time=None, rerank_tokens=None,
            intent="rag",
        )

        async def _mock_graph_stream(_request):
            yield {"type": "context_ready", "context": ctx}

        async def _mock_llm_stream(*args, **kwargs):
            yield LLMStreamChunk(type=LLMSCType.USAGE, input_tokens=12, output_tokens=0)

        with patch.object(qa_service, "_prepare_qa_context_graph_stream", side_effect=_mock_graph_stream):
            with patch.object(qa_service.session, "close", AsyncMock()):
                with patch.object(qa_service, "_call_llm_stream", side_effect=_mock_llm_stream):
                    chunks = []
                    async for chunk in qa_service.qa_stream(request):
                        chunks.append(chunk)

        answer_chunks = [c for c in chunks if c.type == StreamChunkType.ANSWER_CHUNK]
        assert any("模型未返回正文" in (c.content or "") for c in answer_chunks)

    def test_stream_search_data_strips_vectors(self):
        from rag_workbench.rag.services.chat.qa_service import _to_stream_search_data
        from rag_workbench.rag.services.retrieval.search_types import VectorSearchResponseData

        payload = VectorSearchResponseData(
            results=[_make_vector_result("doc1", 0.9)],
            total=1,
            query_vector=[0.1, 0.2, 0.3],
        )
        payload.results[0].vector = [0.9] * 8
        dumped = _to_stream_search_data(payload)
        assert "query_vector" not in dumped
        assert dumped["results"][0].get("vector") is None or "vector" not in dumped["results"][0]
        assert dumped["results"][0]["content"] == "content of doc1"

    async def test_qa_stream_error_chunk_stops_stream(self, qa_service):
        from rag_workbench.rag.services.chat.qa_service import _QAContext
        from rag_workbench.schemas.chat.req.document_qa_req import DocumentQARequest
        from rag_workbench.schemas.chat.dto.document_qa_dto import StreamChunkType
        from rag_workbench.engine.llm.types import StreamChunk as LLMStreamChunk, StreamChunkType as LLMSCType

        request = DocumentQARequest(
            provider="Milvus", vector_db_name="db", collection_name="col",
            question="什么是RAG", embedding_provider="OpenAI",
            embedding_model="text-embedding-ada-002",
            llm_provider="openai", llm_model="gpt-4o",
        )
        mock_result = MagicMock()
        mock_result.results = [_make_vector_result("doc1", 0.9)]
        resolved = self._make_resolved()
        ctx = _QAContext(
            resolved=resolved,
            memory_context="", memory_tokens=0, memory_stats={},
            query_text="什么是RAG",
            search_results=mock_result, search_time=0.1,
            rerank_time=None, rerank_tokens=None,
            intent="rag",
        )

        async def _mock_graph_stream(_request):
            yield {"type": "context_ready", "context": ctx}

        async def _mock_llm_stream(*args, **kwargs):
            yield LLMStreamChunk(type=LLMSCType.ERROR, error="LLM网络错误")

        with patch.object(qa_service, "_prepare_qa_context_graph_stream", side_effect=_mock_graph_stream):
            with patch.object(qa_service.session, "close", AsyncMock()):
                with patch.object(qa_service, "_call_llm_stream", side_effect=_mock_llm_stream):
                    chunks = []
                    async for chunk in qa_service.qa_stream(request):
                        chunks.append(chunk)

        types = [c.type for c in chunks]
        assert StreamChunkType.ERROR in types
        assert StreamChunkType.DONE not in types


class TestQANormalFlow:
    def _make_resolved(self):
        from rag_workbench.schemas.common.runtime_config import LLMRuntimeConfig
        answer_llm = LLMRuntimeConfig(
            id=1, provider="openai", model_name="gpt-4o",
            model_display_name="GPT-4o", base_url=None, api_key_env=None,
            max_input_tokens=30720, max_output_tokens=4096, context_window=30720,
            supports_reasoning=False, supports_streaming=True, supports_vision=False,
            supports_function=True, default_parameters={}, provider_extra={},
            extra_headers=None, is_enabled=True, deleted_flag=False,
        )
        resolved = MagicMock()
        resolved.answer_llm = answer_llm
        resolved.answer_llm_config = MagicMock()
        resolved.answer_llm_config.llm_parameters = {}
        resolved.prompt_template = None
        return resolved

    async def test_qa_normal_flow_returns_answer(self, qa_service):
        from rag_workbench.rag.services.chat.qa_service import _QAContext
        from rag_workbench.schemas.chat.req.document_qa_req import DocumentQARequest
        from rag_workbench.rag.services.retrieval.search_types import VectorSearchResultItem

        request = DocumentQARequest(
            provider="Milvus", vector_db_name="db", collection_name="col",
            question="什么是RAG", embedding_provider="OpenAI",
            embedding_model="text-embedding-ada-002",
            llm_provider="openai", llm_model="gpt-4o",
        )

        r1 = VectorSearchResultItem(id="d1", content="RAG内容", score=0.9, raw_score=0.9, rank=1)
        mock_search = MagicMock()
        mock_search.results = [r1]

        resolved = self._make_resolved()
        ctx = _QAContext(
            resolved=resolved,
            memory_context="", memory_tokens=0, memory_stats={},
            query_text="什么是RAG",
            search_results=mock_search, search_time=0.2,
            rerank_time=None, rerank_tokens=None,
            intent="rag",
        )

        mock_llm_response = MagicMock()
        mock_llm_response.content = "RAG是检索增强生成"
        mock_llm_response.input_tokens = 100
        mock_llm_response.output_tokens = 50
        mock_llm_response.total_tokens = 150
        mock_llm_response.reasoning_content = None
        mock_llm_response.reasoning_tokens = None

        with patch.object(qa_service, "_prepare_qa_context_graph", AsyncMock(return_value=ctx)):
            with patch.object(qa_service.session, "close", AsyncMock()):
                with patch.object(qa_service, "_call_llm", AsyncMock(return_value=mock_llm_response)):
                    with patch("rag_workbench.rag.services.chat.qa_service.count_llm_tokens", return_value=5):
                        result = await qa_service.qa(request)

        assert result["answer"] == "RAG是检索增强生成"
        assert result["search_results"] is mock_search
        assert "stats" in result
        assert result["stats"].input_tokens == 100

    async def test_qa_fallback_answer_when_empty_content_only_reasoning(self, qa_service):
        from rag_workbench.rag.services.chat.qa_service import _QAContext
        from rag_workbench.schemas.chat.req.document_qa_req import DocumentQARequest
        from rag_workbench.rag.services.retrieval.search_types import VectorSearchResultItem

        request = DocumentQARequest(
            provider="Milvus", vector_db_name="db", collection_name="col",
            question="什么是RAG", embedding_provider="OpenAI",
            embedding_model="text-embedding-ada-002",
            llm_provider="openai", llm_model="gpt-4o",
        )

        r1 = VectorSearchResultItem(id="d1", content="内容", score=0.9, raw_score=0.9, rank=1)
        mock_search = MagicMock()
        mock_search.results = [r1]
        resolved = self._make_resolved()
        ctx = _QAContext(
            resolved=resolved,
            memory_context="", memory_tokens=0, memory_stats={},
            query_text="什么是RAG",
            search_results=mock_search, search_time=0.1,
            rerank_time=None, rerank_tokens=None,
            intent="rag",
        )

        mock_llm_response = MagicMock()
        mock_llm_response.content = ""
        mock_llm_response.input_tokens = 50
        mock_llm_response.output_tokens = 0
        mock_llm_response.total_tokens = 50
        mock_llm_response.reasoning_content = "很长的思考内容"
        mock_llm_response.reasoning_tokens = None

        with patch.object(qa_service, "_prepare_qa_context_graph", AsyncMock(return_value=ctx)):
            with patch.object(qa_service.session, "close", AsyncMock()):
                with patch.object(qa_service, "_call_llm", AsyncMock(return_value=mock_llm_response)):
                    with patch("rag_workbench.rag.services.chat.qa_service.count_llm_tokens", return_value=5):
                        result = await qa_service.qa(request)

        assert "思考过程过长" in result["answer"]

    async def test_qa_detects_reasoning_markers_in_answer(self, qa_service):
        from rag_workbench.rag.services.chat.qa_service import _QAContext
        from rag_workbench.schemas.chat.req.document_qa_req import DocumentQARequest
        from rag_workbench.rag.services.retrieval.search_types import VectorSearchResultItem

        request = DocumentQARequest(
            provider="Milvus", vector_db_name="db", collection_name="col",
            question="什么是RAG", embedding_provider="OpenAI",
            embedding_model="text-embedding-ada-002",
            llm_provider="openai", llm_model="gpt-4o",
        )

        r1 = VectorSearchResultItem(id="d1", content="内容", score=0.9, raw_score=0.9, rank=1)
        mock_search = MagicMock()
        mock_search.results = [r1]
        resolved = self._make_resolved()
        ctx = _QAContext(
            resolved=resolved,
            memory_context="", memory_tokens=0, memory_stats={},
            query_text="什么是RAG",
            search_results=mock_search, search_time=0.1,
            rerank_time=None, rerank_tokens=None,
            intent="rag",
        )

        mock_llm_response = MagicMock()
        mock_llm_response.content = "<think>让我一步步思考</think>RAG是检索增强生成"
        mock_llm_response.input_tokens = 50
        mock_llm_response.output_tokens = 30
        mock_llm_response.total_tokens = 80
        mock_llm_response.reasoning_content = None
        mock_llm_response.reasoning_tokens = None

        with patch.object(qa_service, "_prepare_qa_context_graph", AsyncMock(return_value=ctx)):
            with patch.object(qa_service.session, "close", AsyncMock()):
                with patch.object(qa_service, "_call_llm", AsyncMock(return_value=mock_llm_response)):
                    with patch("rag_workbench.rag.services.chat.qa_service.count_llm_tokens", return_value=5):
                        result = await qa_service.qa(request)

        assert "<think>" in result["answer"]


class TestQAStreamTokenEstimation:
    def _make_resolved(self):
        from rag_workbench.schemas.common.runtime_config import LLMRuntimeConfig
        answer_llm = LLMRuntimeConfig(
            id=1, provider="openai", model_name="gpt-4o",
            model_display_name="GPT-4o", base_url=None, api_key_env=None,
            max_input_tokens=30720, max_output_tokens=4096, context_window=30720,
            supports_reasoning=False, supports_streaming=True, supports_vision=False,
            supports_function=True, default_parameters={}, provider_extra={},
            extra_headers=None, is_enabled=True, deleted_flag=False,
        )
        resolved = MagicMock()
        resolved.answer_llm = answer_llm
        resolved.answer_llm_config = MagicMock()
        resolved.answer_llm_config.llm_parameters = {}
        resolved.prompt_template = None
        return resolved

    async def test_qa_stream_usage_chunk_sets_input_tokens(self, qa_service):
        from rag_workbench.rag.services.chat.qa_service import _QAContext
        from rag_workbench.schemas.chat.req.document_qa_req import DocumentQARequest
        from rag_workbench.schemas.chat.dto.document_qa_dto import StreamChunkType
        from rag_workbench.engine.llm.types import StreamChunk as LLMStreamChunk, StreamChunkType as LLMSCType
        from rag_workbench.rag.services.retrieval.search_types import VectorSearchResultItem

        request = DocumentQARequest(
            provider="Milvus", vector_db_name="db", collection_name="col",
            question="什么是RAG", embedding_provider="OpenAI",
            embedding_model="text-embedding-ada-002",
            llm_provider="openai", llm_model="gpt-4o",
        )
        r1 = VectorSearchResultItem(id="d1", content="内容", score=0.9, raw_score=0.9, rank=1)
        mock_result = MagicMock()
        mock_result.results = [r1]
        resolved = self._make_resolved()
        ctx = _QAContext(
            resolved=resolved,
            memory_context="", memory_tokens=0, memory_stats={},
            query_text="什么是RAG",
            search_results=mock_result, search_time=0.1,
            rerank_time=None, rerank_tokens=None,
            intent="rag",
        )

        async def _mock_graph_stream(_request):
            yield {"type": "context_ready", "context": ctx}

        async def _mock_llm_stream(*args, **kwargs):
            yield LLMStreamChunk(type=LLMSCType.TOKEN, content="答案")
            usage_chunk = LLMStreamChunk(type=LLMSCType.USAGE, content=None)
            usage_chunk.input_tokens = 120
            yield usage_chunk

        with patch.object(qa_service, "_prepare_qa_context_graph_stream", side_effect=_mock_graph_stream):
            with patch.object(qa_service.session, "close", AsyncMock()):
                with patch.object(qa_service, "_call_llm_stream", side_effect=_mock_llm_stream):
                    with patch("asyncio.to_thread", new_callable=AsyncMock, return_value=10):
                        chunks = []
                        async for chunk in qa_service.qa_stream(request):
                            chunks.append(chunk)

        done_chunks = [c for c in chunks if c.type == StreamChunkType.DONE]
        assert len(done_chunks) == 1
        assert done_chunks[0].stats.input_tokens == 120

    async def test_qa_stream_reasoning_chunk_tracked(self, qa_service):
        from rag_workbench.rag.services.chat.qa_service import _QAContext
        from rag_workbench.schemas.chat.req.document_qa_req import DocumentQARequest
        from rag_workbench.schemas.chat.dto.document_qa_dto import StreamChunkType
        from rag_workbench.engine.llm.types import StreamChunk as LLMStreamChunk, StreamChunkType as LLMSCType
        from rag_workbench.rag.services.retrieval.search_types import VectorSearchResultItem

        request = DocumentQARequest(
            provider="Milvus", vector_db_name="db", collection_name="col",
            question="什么是RAG", embedding_provider="OpenAI",
            embedding_model="text-embedding-ada-002",
            llm_provider="openai", llm_model="gpt-4o",
        )
        r1 = VectorSearchResultItem(id="d1", content="内容", score=0.9, raw_score=0.9, rank=1)
        mock_result = MagicMock()
        mock_result.results = [r1]
        resolved = self._make_resolved()
        ctx = _QAContext(
            resolved=resolved,
            memory_context="", memory_tokens=0, memory_stats={},
            query_text="什么是RAG",
            search_results=mock_result, search_time=0.1,
            rerank_time=None, rerank_tokens=None,
            intent="rag",
        )

        async def _mock_graph_stream(_request):
            yield {"type": "context_ready", "context": ctx}

        async def _mock_llm_stream(*args, **kwargs):
            yield LLMStreamChunk(type=LLMSCType.REASONING, content="推理中")
            yield LLMStreamChunk(type=LLMSCType.TOKEN, content="正式回答")

        with patch.object(qa_service, "_prepare_qa_context_graph_stream", side_effect=_mock_graph_stream):
            with patch.object(qa_service.session, "close", AsyncMock()):
                with patch.object(qa_service, "_call_llm_stream", side_effect=_mock_llm_stream):
                    with patch("asyncio.to_thread", new_callable=AsyncMock, return_value=10):
                        chunks = []
                        async for chunk in qa_service.qa_stream(request):
                            chunks.append(chunk)

        types = [c.type for c in chunks]
        assert StreamChunkType.REASONING_CHUNK in types
        assert StreamChunkType.ANSWER_CHUNK in types

    async def test_qa_stream_graph_fallback_when_no_context_ready(self, qa_service):
        from rag_workbench.rag.services.chat.qa_service import _QAContext
        from rag_workbench.schemas.chat.req.document_qa_req import DocumentQARequest
        from rag_workbench.schemas.chat.dto.document_qa_dto import StreamChunkType

        request = DocumentQARequest(
            provider="Milvus", vector_db_name="db", collection_name="col",
            question="你好", embedding_provider="OpenAI",
            embedding_model="text-embedding-ada-002",
            llm_provider="openai", llm_model="gpt-4o",
        )

        resolved = self._make_resolved()
        ctx = _QAContext(
            resolved=resolved,
            memory_context="", memory_tokens=0, memory_stats={},
            query_text="你好",
            search_results=None, search_time=0.0,
            rerank_time=None, rerank_tokens=None,
            intent="chitchat",
            early_answer="你好！",
            early_reason="chitchat",
        )

        async def _mock_graph_stream_no_context(_request):
            yield {"type": "node_progress", "data": {"node": "classify_intent", "status": "end"}}

        with patch.object(qa_service, "_prepare_qa_context_graph_stream", side_effect=_mock_graph_stream_no_context):
            with patch.object(qa_service, "_prepare_qa_context_graph", AsyncMock(return_value=ctx)):
                with patch.object(qa_service.session, "close", AsyncMock()):
                    chunks = []
                    async for chunk in qa_service.qa_stream(request):
                        chunks.append(chunk)

        types = [c.type for c in chunks]
        assert StreamChunkType.DONE in types


class TestIsValidRewriteEdgeCases:
    def test_orig_very_long_allows_short_rewrite(self):
        orig = "x" * 200
        new = "y" * 25
        assert DocumentQAService._is_valid_rewrite(orig, new) is True

    def test_conversational_event_query_not_rejected_as_drift(self):
        orig = "韩立当时应该只有元婴初期才对吧"
        new = "韩立击杀天哭时的修为"
        assert DocumentQAService._is_valid_rewrite(orig, new) is True

    def test_similarity_below_old_threshold_still_passes(self):
        orig = "什么是机器学习的基本概念和原理"
        new = "机器学习基本概念"
        assert DocumentQAService._is_valid_rewrite(orig, new) is True

    def test_rewrite_same_as_original_passes_g1_g5(self):
        orig = "向量数据库是什么"
        new = "向量数据库有什么作用"
        assert DocumentQAService._is_valid_rewrite(orig, new) is True


class TestQAServiceBuildPrompts:
    def _make_llm_cfg(self, max_input_tokens=30720):
        from rag_workbench.schemas.common.runtime_config import LLMRuntimeConfig
        return LLMRuntimeConfig(
            id=1, provider="openai", model_name="gpt-4o",
            model_display_name="GPT-4o", base_url=None, api_key_env=None,
            max_input_tokens=max_input_tokens, max_output_tokens=4096,
            context_window=max_input_tokens,
            supports_reasoning=False, supports_streaming=True, supports_vision=False,
            supports_function=True, default_parameters={}, provider_extra={},
            extra_headers=None, is_enabled=True, deleted_flag=False,
        )

    def _make_search_results(self, count=3, content_len=50):
        from rag_workbench.rag.services.retrieval.search_types import VectorSearchResultItem
        results = []
        for i in range(count):
            r = VectorSearchResultItem(
                id=f"doc_{i}",
                content=f"内容片段{i} " + "测试" * content_len,
                score=round(0.9 - i * 0.05, 4),
                raw_score=round(0.9 - i * 0.05, 4),
                rank=i + 1,
            )
            results.append(r)
        sr = MagicMock()
        sr.results = results
        return sr

    def test_builds_default_prompt_when_no_template(self, qa_service):
        llm_cfg = self._make_llm_cfg()
        search_results = self._make_search_results(2, content_len=1)
        with patch("rag_workbench.rag.services.chat.qa_service.count_llm_tokens", return_value=5):
            system, user, eff_ctx, mem_used = qa_service._build_prompts(
                question="什么是RAG",
                search_results=search_results,
                prompt_template=None,
                llm_config=llm_cfg,
                llm_parameters={},
                memory_context="",
                memory_tokens=0,
            )
        assert "专业的问答助手" in system
        assert "对话与证据" in system
        assert "什么是RAG" in user
        assert len(eff_ctx) >= 1

    def test_builds_custom_template_prompt(self, qa_service):
        from rag_workbench.rag.models.prompt_template import PromptTemplate
        llm_cfg = self._make_llm_cfg()
        search_results = self._make_search_results(1)

        template = MagicMock(spec=PromptTemplate)
        template.system_prompt = "你是专业助手"
        template.user_prompt_template = "基于{context}回答：{question}"
        template.template_name = "test-template"

        with patch("rag_workbench.rag.services.chat.qa_service.count_llm_tokens", return_value=10):
            with patch("rag_workbench.rag.services.chat.qa_service.render_template", return_value="渲染后的prompt"):
                system, user, eff_ctx, mem_used = qa_service._build_prompts(
                    question="什么是RAG",
                    search_results=search_results,
                    prompt_template=template,
                    llm_config=llm_cfg,
                    llm_parameters={},
                    memory_context="",
                    memory_tokens=0,
                )
        assert "专业助手" in system
        assert user == "渲染后的prompt"

    def test_memory_context_included_in_user_prompt(self, qa_service):
        llm_cfg = self._make_llm_cfg()
        search_results = self._make_search_results(1)
        with patch("rag_workbench.rag.services.chat.qa_service.count_llm_tokens", return_value=10):
            system, user, eff_ctx, mem_used = qa_service._build_prompts(
                question="继续说",
                search_results=search_results,
                prompt_template=None,
                llm_config=llm_cfg,
                llm_parameters={},
                memory_context="上次我们讨论了向量数据库",
                memory_tokens=50,
            )
        assert mem_used == "上次我们讨论了向量数据库"

    def test_split_memory_keeps_history_out_of_default_user_prompt(self, qa_service):
        llm_cfg = self._make_llm_cfg()
        search_results = self._make_search_results(1)
        with patch("rag_workbench.rag.services.chat.qa_service.count_llm_tokens", return_value=10):
            system, user, eff_ctx, mem_used = qa_service._build_prompts(
                question="继续说",
                search_results=search_results,
                prompt_template=None,
                llm_config=llm_cfg,
                llm_parameters={},
                memory_context="上次我们讨论了向量数据库",
                memory_tokens=50,
                split_memory=True,
            )
        assert mem_used == "上次我们讨论了向量数据库"
        assert "上次我们讨论了向量数据库" not in user
        assert "对话与证据" in system

    def test_thinking_mode_appends_instruction(self, qa_service):
        llm_cfg = self._make_llm_cfg()
        search_results = self._make_search_results(1)
        with patch("rag_workbench.rag.services.chat.qa_service.count_llm_tokens", return_value=10):
            with patch.object(DocumentQAService, "_detect_thinking_enabled", return_value=True):
                system, user, eff_ctx, mem_used = qa_service._build_prompts(
                    question="分析一下",
                    search_results=search_results,
                    prompt_template=None,
                    llm_config=llm_cfg,
                    llm_parameters={},
                    memory_context="",
                    memory_tokens=0,
                )
        assert "深度思考模式" in system

    def test_custom_template_with_history(self, qa_service):
        from rag_workbench.rag.models.prompt_template import PromptTemplate
        llm_cfg = self._make_llm_cfg()
        search_results = self._make_search_results(1, content_len=1)

        template = MagicMock(spec=PromptTemplate)
        template.system_prompt = "你是专业助手"
        template.user_prompt_template = "基于{context}及历史{history}回答：{question}"
        template.template_name = "with-history"

        with patch("rag_workbench.rag.services.chat.qa_service.count_llm_tokens", return_value=5):
            with patch("rag_workbench.rag.services.chat.qa_service.render_template", return_value="渲染prompt"):
                system, user, eff_ctx, mem_used = qa_service._build_prompts(
                    question="继续说",
                    search_results=search_results,
                    prompt_template=template,
                    llm_config=llm_cfg,
                    llm_parameters={},
                    memory_context="历史记录",
                    memory_tokens=10,
                )
        assert mem_used == "历史记录"
        assert user == "渲染prompt"

    def test_token_budget_exceeded_truncates_docs(self, qa_service):
        llm_cfg = self._make_llm_cfg(max_input_tokens=5000)
        search_results = self._make_search_results(10, content_len=200)
        token_call_count = [0]

        def _count_tokens(text, *args, **kwargs):
            token_call_count[0] += 1
            return len(text) // 2

        with patch("rag_workbench.rag.services.chat.qa_service.count_llm_tokens", side_effect=_count_tokens):
            system, user, eff_ctx, mem_used = qa_service._build_prompts(
                question="分析",
                search_results=search_results,
                prompt_template=None,
                llm_config=llm_cfg,
                llm_parameters={},
                memory_context="",
                memory_tokens=0,
            )
        assert len(eff_ctx) <= 10


class TestUpdateSessionPreferences:
    async def test_skips_when_no_terms_extracted(self, qa_service):
        mock_inner_session = AsyncMock()
        mock_inner_session.__aenter__ = AsyncMock(return_value=mock_inner_session)
        mock_inner_session.__aexit__ = AsyncMock(return_value=False)
        mock_inner_session.execute = AsyncMock()
        mock_session_factory = MagicMock(return_value=mock_inner_session)

        with patch("rag_workbench.utils.app_context_util.get_async_session_local", return_value=mock_session_factory):
            await qa_service._update_session_preferences(session_id=1, question="!@#$%")

        mock_inner_session.execute.assert_not_called()

    async def test_updates_preferences_for_cjk_bigrams(self, qa_service):
        from rag_workbench.rag.models.chat_session import ChatSession
        cs = ChatSession(id=1, user_id=1, title="t", deleted_flag=False)
        cs.metadata_json = {}

        mock_inner_session = AsyncMock()
        mock_inner_session.__aenter__ = AsyncMock(return_value=mock_inner_session)
        mock_inner_session.__aexit__ = AsyncMock(return_value=False)
        mock_inner_session.commit = AsyncMock()
        mock_inner_session.rollback = AsyncMock()

        db_result = MagicMock()
        db_result.scalar_one_or_none.return_value = cs
        mock_inner_session.execute = AsyncMock(return_value=db_result)

        mock_session_factory = MagicMock(return_value=mock_inner_session)

        with patch("rag_workbench.utils.app_context_util.get_async_session_local", return_value=mock_session_factory):
            await qa_service._update_session_preferences(session_id=1, question="向量数据库检索")

        mock_inner_session.commit.assert_called_once()
        assert "user_preferences" in cs.metadata_json

    async def test_skips_when_session_not_found(self, qa_service):
        mock_inner_session = AsyncMock()
        mock_inner_session.__aenter__ = AsyncMock(return_value=mock_inner_session)
        mock_inner_session.__aexit__ = AsyncMock(return_value=False)
        mock_inner_session.commit = AsyncMock()

        db_result = MagicMock()
        db_result.scalar_one_or_none.return_value = None
        mock_inner_session.execute = AsyncMock(return_value=db_result)

        mock_session_factory = MagicMock(return_value=mock_inner_session)

        with patch("rag_workbench.utils.app_context_util.get_async_session_local", return_value=mock_session_factory):
            await qa_service._update_session_preferences(session_id=999, question="向量数据库")

        mock_inner_session.commit.assert_not_called()

    async def test_rollback_on_exception(self, qa_service):
        mock_inner_session = AsyncMock()
        mock_inner_session.__aenter__ = AsyncMock(return_value=mock_inner_session)
        mock_inner_session.__aexit__ = AsyncMock(return_value=False)
        mock_inner_session.execute = AsyncMock(side_effect=RuntimeError("db error"))
        mock_inner_session.rollback = AsyncMock()

        mock_session_factory = MagicMock(return_value=mock_inner_session)

        with patch("rag_workbench.utils.app_context_util.get_async_session_local", return_value=mock_session_factory):
            await qa_service._update_session_preferences(session_id=1, question="机器学习原理")

        mock_inner_session.rollback.assert_called_once()

    async def test_truncates_preferences_to_50(self, qa_service):
        from rag_workbench.rag.models.chat_session import ChatSession
        cs = ChatSession(id=1, user_id=1, title="t", deleted_flag=False)
        existing_prefs = {f"term{i}": i for i in range(50)}
        cs.metadata_json = {"user_preferences": existing_prefs}

        mock_inner_session = AsyncMock()
        mock_inner_session.__aenter__ = AsyncMock(return_value=mock_inner_session)
        mock_inner_session.__aexit__ = AsyncMock(return_value=False)
        mock_inner_session.commit = AsyncMock()
        mock_inner_session.rollback = AsyncMock()

        db_result = MagicMock()
        db_result.scalar_one_or_none.return_value = cs
        mock_inner_session.execute = AsyncMock(return_value=db_result)

        mock_session_factory = MagicMock(return_value=mock_inner_session)

        with patch("rag_workbench.utils.app_context_util.get_async_session_local", return_value=mock_session_factory):
            await qa_service._update_session_preferences(session_id=1, question="新词向量检索")

        prefs = cs.metadata_json.get("user_preferences", {})
        assert len(prefs) <= 50


class TestIsValidRewriteG2G4Branches:
    def test_long_original_short_rewrite_fails(self):
        orig = "x" * 100
        new = "y" * 5
        assert DocumentQAService._is_valid_rewrite(orig, new) is False

    def test_long_original_meets_minimum_length(self):
        orig = "x" * 100
        new = "x" * 25
        assert DocumentQAService._is_valid_rewrite(orig, new) is True

    def test_conversational_rewrite_not_treated_as_drift(self):
        orig = "向量数据库的特点和工作原理"
        new = "向量数据库工作原理"
        assert DocumentQAService._is_valid_rewrite(orig, new) is True

    def test_over_expansion_triggers_g5_fail(self):
        orig = "什么是向量数据库"
        new = "z" * 300
        assert DocumentQAService._is_valid_rewrite(orig, new) is False


class TestRunBackgroundQATask:
    def _make_minimal_request(self):
        from rag_workbench.schemas.chat.req.document_qa_req import DocumentQARequest
        return DocumentQARequest(
            provider="Milvus", vector_db_name="db", collection_name="col",
            question="什么是RAG", embedding_provider="OpenAI",
            embedding_model="text-embedding-ada-002",
            llm_provider="openai", llm_model="gpt-4o",
        )

    async def test_normal_flow_persists_message_pair(self):
        from rag_workbench.rag.services.chat.qa_service import run_background_qa_task
        from rag_workbench.schemas.chat.dto.document_qa_dto import StreamChunkType
        from rag_workbench.schemas.chat.resp.document_qa_resp import StreamChunk
        from rag_workbench.schemas.chat.dto.document_qa_dto import DocumentQAStats

        request = self._make_minimal_request()
        mock_task_manager = AsyncMock()
        mock_task_manager.set_status = AsyncMock()
        mock_task_manager.append_chunk = AsyncMock()
        mock_task_manager.clear_session_active_task_safe = AsyncMock()
        mock_task_manager.get_session_queued = AsyncMock(return_value=None)

        stats = MagicMock(spec=DocumentQAStats)
        stats.total_tokens = 100
        stats.model_dump = MagicMock(return_value={})

        async def _mock_qa_stream(req):
            search_chunk = StreamChunk(type=StreamChunkType.SEARCH_RESULT, data=None)
            yield search_chunk
            answer_chunk = StreamChunk(type=StreamChunkType.ANSWER_CHUNK, content="答案")
            yield answer_chunk
            done_chunk = StreamChunk(type=StreamChunkType.DONE, stats=stats, data={"effective_contexts": [], "memory_context_used": None})
            yield done_chunk

        mock_chat_svc = AsyncMock()
        mock_chat_svc.append_message_pair = AsyncMock()
        mock_chat_svc.append_message = AsyncMock()

        mock_db_session = AsyncMock()
        mock_db_session.__aenter__ = AsyncMock(return_value=mock_db_session)
        mock_db_session.__aexit__ = AsyncMock(return_value=False)

        mock_session_factory = MagicMock(return_value=mock_db_session)

        with patch("rag_workbench.rag.services.chat.qa_service.DocumentQAService") as mock_svc_cls:
            mock_svc_instance = MagicMock()
            mock_svc_instance.qa_stream = _mock_qa_stream
            mock_svc_cls.return_value = mock_svc_instance

            with patch("rag_workbench.rag.services.chat.chat_service.ChatService", return_value=mock_chat_svc):
                with patch("rag_workbench.utils.app_context_util.get_async_session_local", return_value=mock_session_factory):
                    await run_background_qa_task(
                        task_id="test-task-1",
                        request=request,
                        user_id=1,
                        session_id=10,
                        user_client_id="uid-1",
                        persist_user=True,
                        task_manager=mock_task_manager,
                    )

        mock_task_manager.set_status.assert_any_call("test-task-1", "done")
        mock_chat_svc.append_message_pair.assert_called_once()

    async def test_error_chunk_sets_error_status(self):
        from rag_workbench.rag.services.chat.qa_service import run_background_qa_task
        from rag_workbench.schemas.chat.dto.document_qa_dto import StreamChunkType
        from rag_workbench.schemas.chat.resp.document_qa_resp import StreamChunk

        request = self._make_minimal_request()
        mock_task_manager = AsyncMock()
        mock_task_manager.set_status = AsyncMock()
        mock_task_manager.append_chunk = AsyncMock()
        mock_task_manager.clear_session_active_task_safe = AsyncMock()
        mock_task_manager.get_session_queued = AsyncMock(return_value=None)

        async def _mock_qa_stream_error(req):
            yield StreamChunk(type=StreamChunkType.SEARCH_RESULT, data=None)
            yield StreamChunk(type=StreamChunkType.ERROR, error="生成失败")

        mock_chat_svc = AsyncMock()
        mock_chat_svc.append_message = AsyncMock()
        mock_db_session = AsyncMock()
        mock_db_session.__aenter__ = AsyncMock(return_value=mock_db_session)
        mock_db_session.__aexit__ = AsyncMock(return_value=False)
        mock_session_factory = MagicMock(return_value=mock_db_session)

        with patch("rag_workbench.rag.services.chat.qa_service.DocumentQAService") as mock_svc_cls:
            mock_svc_instance = MagicMock()
            mock_svc_instance.qa_stream = _mock_qa_stream_error
            mock_svc_cls.return_value = mock_svc_instance

            with patch("rag_workbench.rag.services.chat.chat_service.ChatService", return_value=mock_chat_svc):
                with patch("rag_workbench.utils.app_context_util.get_async_session_local", return_value=mock_session_factory):
                    await run_background_qa_task(
                        task_id="error-task",
                        request=request,
                        user_id=1,
                        session_id=10,
                        user_client_id=None,
                        persist_user=True,
                        task_manager=mock_task_manager,
                    )

        mock_task_manager.set_status.assert_any_call("error-task", "error", error="生成失败")
        mock_chat_svc.append_message.assert_called_once()
        assistant_msg = mock_chat_svc.append_message.call_args.args[2]
        assert assistant_msg["content"] == "本次回答生成失败，请重试。"
        assert assistant_msg["statistics_data"]["generation_failed"] is True

    async def test_exception_during_generation_sets_error(self):
        from rag_workbench.rag.services.chat.qa_service import run_background_qa_task

        request = self._make_minimal_request()
        mock_task_manager = AsyncMock()
        mock_task_manager.set_status = AsyncMock()
        mock_task_manager.append_chunk = AsyncMock()
        mock_task_manager.clear_session_active_task_safe = AsyncMock()
        mock_task_manager.get_session_queued = AsyncMock(return_value=None)

        async def _mock_qa_stream_raise(req):
            raise RuntimeError("模拟崩溃")
            yield

        mock_db_session = AsyncMock()
        mock_db_session.__aenter__ = AsyncMock(return_value=mock_db_session)
        mock_db_session.__aexit__ = AsyncMock(return_value=False)
        mock_session_factory = MagicMock(return_value=mock_db_session)

        with patch("rag_workbench.rag.services.chat.qa_service.DocumentQAService") as mock_svc_cls:
            mock_svc_instance = MagicMock()
            mock_svc_instance.qa_stream = _mock_qa_stream_raise
            mock_svc_cls.return_value = mock_svc_instance

            with patch("rag_workbench.utils.app_context_util.get_async_session_local", return_value=mock_session_factory):
                await run_background_qa_task(
                    task_id="crash-task",
                    request=request,
                    user_id=1,
                    session_id=None,
                    user_client_id=None,
                    persist_user=False,
                    task_manager=mock_task_manager,
                )

        mock_task_manager.set_status.assert_any_call("crash-task", "error", error="模拟崩溃")

    async def test_no_session_id_skips_db_persist(self):
        from rag_workbench.rag.services.chat.qa_service import run_background_qa_task
        from rag_workbench.schemas.chat.dto.document_qa_dto import StreamChunkType
        from rag_workbench.schemas.chat.resp.document_qa_resp import StreamChunk
        from rag_workbench.schemas.chat.dto.document_qa_dto import DocumentQAStats

        request = self._make_minimal_request()
        mock_task_manager = AsyncMock()
        mock_task_manager.set_status = AsyncMock()
        mock_task_manager.append_chunk = AsyncMock()

        stats = MagicMock(spec=DocumentQAStats)
        stats.total_tokens = 50
        stats.model_dump = MagicMock(return_value={})

        async def _mock_qa_stream_no_session(req):
            yield StreamChunk(type=StreamChunkType.SEARCH_RESULT, data=None)
            yield StreamChunk(type=StreamChunkType.ANSWER_CHUNK, content="答案")
            yield StreamChunk(type=StreamChunkType.DONE, stats=stats, data={})

        mock_db_session = AsyncMock()
        mock_db_session.__aenter__ = AsyncMock(return_value=mock_db_session)
        mock_db_session.__aexit__ = AsyncMock(return_value=False)
        mock_session_factory = MagicMock(return_value=mock_db_session)

        with patch("rag_workbench.rag.services.chat.qa_service.DocumentQAService") as mock_svc_cls:
            mock_svc_instance = MagicMock()
            mock_svc_instance.qa_stream = _mock_qa_stream_no_session
            mock_svc_cls.return_value = mock_svc_instance

            with patch("rag_workbench.utils.app_context_util.get_async_session_local", return_value=mock_session_factory):
                with patch("rag_workbench.rag.services.chat.chat_service.ChatService") as mock_chat_cls:
                    await run_background_qa_task(
                        task_id="no-session-task",
                        request=request,
                        user_id=1,
                        session_id=None,
                        user_client_id=None,
                        persist_user=False,
                        task_manager=mock_task_manager,
                    )

        mock_chat_cls.assert_not_called()
        mock_task_manager.set_status.assert_any_call("no-session-task", "done")

    async def test_persist_without_user_calls_append_message(self):
        from rag_workbench.rag.services.chat.qa_service import run_background_qa_task
        from rag_workbench.schemas.chat.dto.document_qa_dto import StreamChunkType
        from rag_workbench.schemas.chat.resp.document_qa_resp import StreamChunk
        from rag_workbench.schemas.chat.dto.document_qa_dto import DocumentQAStats

        request = self._make_minimal_request()
        mock_task_manager = AsyncMock()
        mock_task_manager.set_status = AsyncMock()
        mock_task_manager.append_chunk = AsyncMock()
        mock_task_manager.clear_session_active_task_safe = AsyncMock()
        mock_task_manager.get_session_queued = AsyncMock(return_value=None)

        stats = MagicMock(spec=DocumentQAStats)
        stats.total_tokens = 50
        stats.model_dump = MagicMock(return_value={})

        async def _mock_qa_stream(req):
            yield StreamChunk(type=StreamChunkType.SEARCH_RESULT, data=None)
            yield StreamChunk(type=StreamChunkType.ANSWER_CHUNK, content="答案")
            yield StreamChunk(type=StreamChunkType.DONE, stats=stats, data={})

        mock_chat_svc = AsyncMock()
        mock_chat_svc.append_message = AsyncMock()
        mock_chat_svc.append_message_pair = AsyncMock()

        mock_db_session = AsyncMock()
        mock_db_session.__aenter__ = AsyncMock(return_value=mock_db_session)
        mock_db_session.__aexit__ = AsyncMock(return_value=False)
        mock_session_factory = MagicMock(return_value=mock_db_session)

        with patch("rag_workbench.rag.services.chat.qa_service.DocumentQAService") as mock_svc_cls:
            mock_svc_instance = MagicMock()
            mock_svc_instance.qa_stream = _mock_qa_stream
            mock_svc_cls.return_value = mock_svc_instance

            with patch("rag_workbench.rag.services.chat.chat_service.ChatService", return_value=mock_chat_svc):
                with patch("rag_workbench.utils.app_context_util.get_async_session_local", return_value=mock_session_factory):
                    await run_background_qa_task(
                        task_id="no-persist-user-task",
                        request=request,
                        user_id=1,
                        session_id=10,
                        user_client_id=None,
                        persist_user=False,
                        task_manager=mock_task_manager,
                    )

        mock_chat_svc.append_message.assert_called_once()
        mock_chat_svc.append_message_pair.assert_not_called()

    async def test_queued_task_started_after_completion(self):
        from rag_workbench.rag.services.chat.qa_service import run_background_qa_task
        from rag_workbench.schemas.chat.dto.document_qa_dto import StreamChunkType
        from rag_workbench.schemas.chat.resp.document_qa_resp import StreamChunk
        from rag_workbench.schemas.chat.dto.document_qa_dto import DocumentQAStats

        next_request = self._make_minimal_request()
        request = self._make_minimal_request()

        mock_task_manager = AsyncMock()
        mock_task_manager.set_status = AsyncMock()
        mock_task_manager.append_chunk = AsyncMock()
        mock_task_manager.clear_session_active_task_safe = AsyncMock()
        mock_task_manager.try_set_active = AsyncMock(return_value=True)
        mock_task_manager.clear_session_queued = AsyncMock()
        mock_task_manager.get_session_queued = AsyncMock(return_value={
            "task_id": "next-task-id",
            "request": next_request.model_dump(),
            "user_id": 1,
            "session_id": 10,
            "user_client_id": None,
            "persist_user": True,
        })

        stats = MagicMock(spec=DocumentQAStats)
        stats.total_tokens = 50
        stats.model_dump = MagicMock(return_value={})

        async def _mock_qa_stream(req):
            yield StreamChunk(type=StreamChunkType.DONE, stats=stats, data={})

        mock_chat_svc = AsyncMock()
        mock_chat_svc.append_message_pair = AsyncMock()

        mock_db_session = AsyncMock()
        mock_db_session.__aenter__ = AsyncMock(return_value=mock_db_session)
        mock_db_session.__aexit__ = AsyncMock(return_value=False)
        mock_session_factory = MagicMock(return_value=mock_db_session)

        with patch("rag_workbench.rag.services.chat.qa_service.DocumentQAService") as mock_svc_cls:
            mock_svc_instance = MagicMock()
            mock_svc_instance.qa_stream = _mock_qa_stream
            mock_svc_cls.return_value = mock_svc_instance

            with patch("rag_workbench.rag.services.chat.chat_service.ChatService", return_value=mock_chat_svc):
                with patch("rag_workbench.utils.app_context_util.get_async_session_local", return_value=mock_session_factory):
                    with patch("rag_workbench.rag.services.chat.chat_task_manager.create_bg_task", side_effect=lambda coro, **kw: coro.close()) as mock_bg_task:
                        await run_background_qa_task(
                            task_id="main-task",
                            request=request,
                            user_id=1,
                            session_id=10,
                            user_client_id=None,
                            persist_user=True,
                            task_manager=mock_task_manager,
                        )

        mock_task_manager.clear_session_queued.assert_called_once_with(10)
        mock_bg_task.assert_called_once()

    async def test_cancelled_task_persists_partial_answer(self):
        from rag_workbench.rag.services.chat.qa_service import run_background_qa_task
        from rag_workbench.schemas.chat.dto.document_qa_dto import StreamChunkType
        from rag_workbench.schemas.chat.resp.document_qa_resp import StreamChunk

        request = self._make_minimal_request()
        mock_task_manager = AsyncMock()
        mock_task_manager.set_status = AsyncMock()
        mock_task_manager.append_chunk = AsyncMock()
        mock_task_manager.clear_session_active_task_safe = AsyncMock()
        mock_task_manager.get_session_queued = AsyncMock(return_value=None)
        mock_task_manager.refresh_user_generating = AsyncMock()

        started = asyncio.Event()

        async def _mock_qa_stream(req):
            yield StreamChunk(type=StreamChunkType.ANSWER_CHUNK, content="半截答案")
            started.set()
            await asyncio.sleep(30)

        mock_chat_svc = AsyncMock()
        mock_chat_svc.append_message = AsyncMock()
        mock_chat_svc.append_message_pair = AsyncMock()

        mock_db_session = AsyncMock()
        mock_db_session.__aenter__ = AsyncMock(return_value=mock_db_session)
        mock_db_session.__aexit__ = AsyncMock(return_value=False)
        mock_session_factory = MagicMock(return_value=mock_db_session)

        with patch("rag_workbench.rag.services.chat.qa_service.DocumentQAService") as mock_svc_cls:
            mock_svc_instance = MagicMock()
            mock_svc_instance.qa_stream = _mock_qa_stream
            mock_svc_cls.return_value = mock_svc_instance

            with patch("rag_workbench.rag.services.chat.chat_service.ChatService", return_value=mock_chat_svc):
                with patch("rag_workbench.utils.app_context_util.get_async_session_local", return_value=mock_session_factory):
                    bg = asyncio.create_task(
                        run_background_qa_task(
                            task_id="cancel-task",
                            request=request,
                            user_id=1,
                            session_id=10,
                            user_client_id="cid",
                            persist_user=True,
                            task_manager=mock_task_manager,
                        )
                    )
                    await started.wait()
                    bg.cancel()
                    await bg

        mock_chat_svc.append_message.assert_called_once()
        assistant_msg = mock_chat_svc.append_message.call_args.args[2]
        assert assistant_msg["content"] == "半截答案"
        assert assistant_msg["statistics_data"]["cancelled"] is True
        mock_task_manager.set_status.assert_any_call("cancel-task", "cancelled")

