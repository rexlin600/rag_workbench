"""
Additional tests for DocumentQAService helper methods.
"""

from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from src.schemas.document.document_qa import DocumentQARequest
from src.services.workflow.document_qa_service import DocumentQAService


@pytest.fixture
def qa_svc(mock_session):
    return DocumentQAService(mock_session)


# ---------------------------------------------------------------------------
# _build_citation_instruction
# ---------------------------------------------------------------------------

class TestBuildCitationInstruction:
    def test_includes_doc_range(self, qa_svc):
        result = qa_svc._build_citation_instruction(5)
        assert "[doc:1]" in result
        assert "[doc:5]" in result

    def test_single_doc(self, qa_svc):
        result = qa_svc._build_citation_instruction(1)
        assert "[doc:1]" in result


# ---------------------------------------------------------------------------
# _get_fast_prompt_template
# ---------------------------------------------------------------------------

class TestGetFastPromptTemplate:
    @pytest.mark.asyncio
    async def test_returns_none_when_no_config(self, qa_svc, mock_session):
        result = await qa_svc._get_fast_prompt_template(None, 1)
        assert result is None

    @pytest.mark.asyncio
    async def test_returns_none_when_no_bindings(self, qa_svc, mock_session):
        config = MagicMock()
        config.prompt_template_config = None
        result = await qa_svc._get_fast_prompt_template(config, 1)
        assert result is None

    @pytest.mark.asyncio
    async def test_returns_none_when_no_matching_binding(self, qa_svc, mock_session):
        binding = MagicMock(category=2, enabled=True, prompt_template_id=1)
        config = MagicMock()
        config.prompt_template_config = [binding]
        result = await qa_svc._get_fast_prompt_template(config, 1)
        assert result is None

    @pytest.mark.asyncio
    async def test_returns_none_when_binding_disabled(self, qa_svc, mock_session):
        binding = MagicMock(category=1, enabled=False, prompt_template_id=1)
        config = MagicMock()
        config.prompt_template_config = [binding]
        result = await qa_svc._get_fast_prompt_template(config, 1)
        assert result is None

    @pytest.mark.asyncio
    async def test_returns_none_when_no_template_id(self, qa_svc, mock_session):
        binding = MagicMock(category=1, enabled=True, prompt_template_id=None)
        config = MagicMock()
        config.prompt_template_config = [binding]
        result = await qa_svc._get_fast_prompt_template(config, 1)
        assert result is None

    @pytest.mark.asyncio
    async def test_returns_template_when_found(self, qa_svc, mock_session):
        mock_template = MagicMock()
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = mock_template
        mock_session.execute = AsyncMock(return_value=mock_result)

        binding = MagicMock(category=1, enabled=True, prompt_template_id=10)
        config = MagicMock()
        config.prompt_template_config = [binding]
        result = await qa_svc._get_fast_prompt_template(config, 1)
        assert result is mock_template


# ---------------------------------------------------------------------------
# _should_rewrite_query
# ---------------------------------------------------------------------------

class TestShouldRewriteQuery:
    def test_empty_returns_false(self):
        assert DocumentQAService._should_rewrite_query("") is False

    def test_short_query_returns_true(self):
        assert DocumentQAService._should_rewrite_query("重答") is True

    def test_trigger_phrase_returns_true(self):
        assert DocumentQAService._should_rewrite_query("请重新回答") is True
        assert DocumentQAService._should_rewrite_query("换个说法") is True
        assert DocumentQAService._should_rewrite_query("继续") is True

    def test_normal_query_returns_false(self):
        assert DocumentQAService._should_rewrite_query("什么是向量数据库？") is False


# ---------------------------------------------------------------------------
# _is_valid_rewrite
# ---------------------------------------------------------------------------

class TestIsValidRewrite:
    def test_empty_returns_false(self):
        assert DocumentQAService._is_valid_rewrite("orig", "") is False

    def test_too_short_returns_false(self):
        assert DocumentQAService._is_valid_rewrite("long question here", "ab") is False

    def test_refuse_keyword_returns_false(self):
        assert DocumentQAService._is_valid_rewrite("q", "无法回答") is False

    def test_valid_rewrite_returns_true(self):
        assert DocumentQAService._is_valid_rewrite("short q", "what is the vector database") is True


# ---------------------------------------------------------------------------
# _render_rewrite_template
# ---------------------------------------------------------------------------

class TestRenderRewriteTemplate:
    def test_substitutes_known_keys(self):
        result = DocumentQAService._render_rewrite_template(
            "Context: {context}, Q: {question}",
            memory_context="some context",
            question="what is RAG?",
        )
        assert "some context" in result
        assert "what is RAG?" in result

    def test_unknown_key_preserved(self):
        result = DocumentQAService._render_rewrite_template(
            "Hello {unknown_key}",
            memory_context="ctx",
            question="q",
        )
        assert "{unknown_key}" in result


# ---------------------------------------------------------------------------
# _log_memory_injection
# ---------------------------------------------------------------------------

class TestLogMemoryInjection:
    def test_empty_context(self, qa_svc):
        # Just verify it doesn't crash
        qa_svc._log_memory_injection("", {})

    def test_with_summary_preview(self, qa_svc):
        qa_svc._log_memory_injection("context", {"summary_preview": "test summary"})

    def test_with_related_top_n(self, qa_svc):
        qa_svc._log_memory_injection("context", {
            "related_top_n": [
                {"q_id": 1, "q_preview": "hello", "a_id": 2, "a_preview": "hi"}
            ]
        })

    def test_no_related_top_n(self, qa_svc):
        qa_svc._log_memory_injection("context", {"related_top_n": []})


# ---------------------------------------------------------------------------
# _rewrite_query
# ---------------------------------------------------------------------------

class TestRewriteQuery:
    @pytest.mark.asyncio
    async def test_no_fast_llm_returns_original(self, qa_svc):
        result = await qa_svc._rewrite_query("hello", "", None, {}, None)
        assert result == "hello"

    @pytest.mark.asyncio
    async def test_no_trigger_returns_original(self, qa_svc):
        fast_llm = MagicMock()
        result = await qa_svc._rewrite_query(
            "什么是向量数据库？", "", fast_llm, {}, None
        )
        assert result == "什么是向量数据库？"

    @pytest.mark.asyncio
    async def test_rewrite_with_trigger_no_template(self, qa_svc, mock_session):
        fast_llm = MagicMock()
        config = MagicMock()
        config.prompt_template_config = []

        mock_response = MagicMock()
        mock_response.content = "改写后的问题"

        mock_session.execute = AsyncMock(return_value=MagicMock(
            scalar_one_or_none=MagicMock(return_value=None)
        ))

        with patch.object(qa_svc, "_call_llm", new=AsyncMock(return_value=mock_response)):
            result = await qa_svc._rewrite_query(
                "重新回答", "", fast_llm, {}, config
            )

        assert result == "改写后的问题"

    @pytest.mark.asyncio
    async def test_rewrite_llm_failure_returns_original(self, qa_svc, mock_session):
        fast_llm = MagicMock()
        config = MagicMock()
        config.prompt_template_config = []

        with patch.object(qa_svc, "_call_llm", new=AsyncMock(side_effect=RuntimeError("fail"))):
            result = await qa_svc._rewrite_query(
                "重新回答", "", fast_llm, {}, config
            )

        assert result == "重新回答"

    @pytest.mark.asyncio
    async def test_rewrite_with_user_preferences(self, qa_svc, mock_session):
        fast_llm = MagicMock()
        config = MagicMock()
        config.prompt_template_config = []

        mock_response = MagicMock()
        mock_response.content = "向量检索"

        mock_session.execute = AsyncMock(return_value=MagicMock(
            scalar_one_or_none=MagicMock(return_value=None)
        ))

        with patch.object(qa_svc, "_call_llm", new=AsyncMock(return_value=mock_response)):
            result = await qa_svc._rewrite_query(
                "继续", "", fast_llm, {}, config,
                user_preferences=["向量", "检索"],
            )

        assert result == "向量检索"


class TestPrepareQAContext:
    @pytest.mark.asyncio
    async def test_no_retrieval_hit_returns_early_answer(self, qa_svc):
        request = DocumentQARequest(
            provider="Milvus",
            vector_db_name="test_db",
            collection_name="docs",
            question="科比布莱恩特是谁",
            session_id=1,
            scenario="qa",
            embedding_provider="MockEmbedding",
            embedding_model="mock-embed",
            dimension=1024,
            top_k=5,
            llm_provider="MockLLM",
            llm_model="mock-answer",
            llm_parameters={},
        )

        resolved = SimpleNamespace(
            retrieval_config=MagicMock(),
            memory_config=SimpleNamespace(enabled=False),
            fast_llm=MagicMock(),
            fast_llm_config=SimpleNamespace(llm_parameters={}),
            rerank_model=MagicMock(),
        )
        search_results = SimpleNamespace(results=[], execution_time=800.0, rerank_tokens=0)

        with patch("src.services.workflow.document_qa_service.QAConfigResolver.resolve_active", new=AsyncMock(return_value=resolved)):
            with patch.object(qa_svc, "_classify_intent", new=AsyncMock(return_value="rag")):
                with patch.object(qa_svc, "_rewrite_query", new=AsyncMock(return_value=request.question)):
                    with patch.object(qa_svc, "_build_search_request", return_value=MagicMock()):
                        with patch.object(qa_svc, "_load_session_preferences", new=AsyncMock(return_value=[])):
                            qa_svc.search_service.search = AsyncMock(return_value=search_results)
                            ctx = await qa_svc._prepare_qa_context(request)

        assert ctx.early_reason == "no_retrieval_hit"
        assert ctx.early_answer is not None
        assert "未检索到" in ctx.early_answer
        assert ctx.search_results is search_results


# ---------------------------------------------------------------------------
# _count_context_injected_trigrams
# ---------------------------------------------------------------------------

class TestCountContextInjectedTrigrams:
    def test_zero_injected_clean_rewrite(self):
        original = "分析《剑来》中贵人在主角成长中的作用"
        rewritten = "《剑来》贵人角色在主角成长过程中的作用分析"
        context = "Q: 纳兰彩焕是谁 A: 她是一位贵人"
        count = DocumentQAService._count_context_injected_trigrams(original, rewritten, context)
        assert count == 0

    def test_two_injected_entity_from_context(self):
        """复现 bug：纳兰彩焕出现在改写中但不在原问题里，且来自上下文。"""
        original = "分析《剑来》中'贵人'在主角成长中的作用"
        rewritten = "分析《剑来》中纳兰彩焕作为贵人在主角成长中的作用"
        context = "Q: 简答：纳兰彩衣是《剑来》中的谁？ A: 纳兰彩焕在《剑来"
        count = DocumentQAService._count_context_injected_trigrams(original, rewritten, context)
        assert count >= 2

    def test_single_injected_below_threshold(self):
        original = "分析主角的成长历程"
        rewritten = "分析主角陈平安的成长历程"
        context = "陈平安是主角"
        count = DocumentQAService._count_context_injected_trigrams(original, rewritten, context)
        assert count == 1

    def test_empty_context_returns_zero(self):
        original = "分析主角成长"
        rewritten = "分析陈平安主角的成长历程"
        count = DocumentQAService._count_context_injected_trigrams(original, rewritten, "")
        assert count == 0

    def test_latin_only_text_returns_zero(self):
        count = DocumentQAService._count_context_injected_trigrams(
            "what is RAG?", "what is retrieval augmented generation?",
            "RAG stands for retrieval"
        )
        assert count == 0


# ---------------------------------------------------------------------------
# _rewrite_query — G6 entity injection guard
# ---------------------------------------------------------------------------

class TestRewriteQueryEntityInjectionGuard:
    @pytest.mark.asyncio
    async def test_entity_injection_rejected(self, qa_svc, mock_session):
        """LLM 将上下文实体注入改写问题时，应拒绝并返回原问题。"""
        fast_llm = MagicMock()
        config = MagicMock()
        config.prompt_template_config = []

        mock_response = MagicMock()
        mock_response.input_tokens = 10
        mock_response.output_tokens = 5
        mock_response.content = "分析《剑来》中纳兰彩焕作为贵人在主角成长中的作用"

        original_question = "分析《剑来》中'贵人'在主角成长中的作用"
        memory_context = "Q: 简答：纳兰彩衣是《剑来》中的谁？ A: 纳兰彩焕在《剑来"

        mock_session.execute = AsyncMock(return_value=MagicMock(
            scalar_one_or_none=MagicMock(return_value=None)
        ))

        with patch.object(qa_svc, "_call_llm", new=AsyncMock(return_value=mock_response)):
            result = await qa_svc._rewrite_query(
                original_question,
                memory_context,
                fast_llm,
                {},
                config,
            )

        assert result == original_question

    @pytest.mark.asyncio
    async def test_clean_rewrite_accepted(self, qa_svc, mock_session):
        """合法改写（无新实体）应被接受。"""
        fast_llm = MagicMock()
        config = MagicMock()
        config.prompt_template_config = []

        mock_response = MagicMock()
        mock_response.input_tokens = 10
        mock_response.output_tokens = 5
        mock_response.content = "《剑来》贵人角色在主角成长中的作用是什么"

        original_question = "分析《剑来》中'贵人'在主角成长中的作用"
        memory_context = "Q: 纳兰彩焕是谁 A: 她是贵人之一"

        mock_session.execute = AsyncMock(return_value=MagicMock(
            scalar_one_or_none=MagicMock(return_value=None)
        ))

        with patch.object(qa_svc, "_call_llm", new=AsyncMock(return_value=mock_response)):
            result = await qa_svc._rewrite_query(
                original_question,
                memory_context,
                fast_llm,
                {},
                config,
            )

        assert result == "《剑来》贵人角色在主角成长中的作用是什么"
