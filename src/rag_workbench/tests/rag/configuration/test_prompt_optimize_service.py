import pytest
from unittest.mock import AsyncMock, MagicMock, patch

from rag_workbench.rag.services.configuration.prompt_optimize_service import (
    PromptOptimizeService,
    _placeholder_hint,
    _playbook_hint,
    _extract_placeholders,
    _count_placeholders,
    _extract_final,
    _strip_wrappers,
    _build_runtime_params,
    PLAYBOOK_FALLBACK_NONE,
    PLAYBOOK_FALLBACK_UNKNOWN,
    PH_HINT_FALLBACK_NONE,
    PH_HINT_FALLBACK_UNKNOWN,
)


@pytest.fixture
def mock_session():
    return AsyncMock()


def _make_llm_runtime(provider="openai", model_name="gpt-4"):
    runtime = MagicMock()
    runtime.provider = provider
    runtime.model_name = model_name
    runtime.model_display_name = "GPT-4"
    runtime.default_parameters = {}
    runtime.provider_extra = {}
    return runtime


def _make_active_config(llm_config_id=1):
    return {
        "id": 1,
        "answer_llm_config": {"llm_config_id": llm_config_id},
        "fast_llm_config": {
            "prompt_optimize": {
                "llm_config_id": llm_config_id,
            }
        },
        "retrieval_config": {},
        "memory_config": {},
    }


VALID_SYSTEM_OPTIMIZED = """# 角色
你是一名专业的知识库问答助手。

# 任务
1. 基于检索上下文回答用户问题。

# 约束
1. 仅基于检索上下文回答，禁止编造。
2. 无法回答时明确说明。

# 输出
1. 先结论，再依据。"""


VALID_USER_OPTIMIZED = """# 任务
根据检索上下文回答用户问题。

# 约束
1. 仅使用检索上下文中的信息。

# 参数
## 检索上下文
用于回答问题的参考资料。
```
{{context}}
```
## 用户问题
用户输入的问题。
```
{{question}}
```"""


class TestPromptOptimizeService:
    async def test_optimize_system_scope_success(self, mock_session):
        service = PromptOptimizeService(mock_session)
        llm_runtime = _make_llm_runtime()
        resp = MagicMock()
        resp.content = VALID_SYSTEM_OPTIMIZED
        resp.input_tokens = 100
        resp.output_tokens = 200

        with patch(
            "rag_workbench.rag.services.configuration.prompt_optimize_service.QAConfigDefaultsService"
        ) as mock_qa_cls, patch(
            "rag_workbench.rag.services.configuration.prompt_optimize_service.LLMConfigService"
        ) as mock_llm_cls, patch(
            "rag_workbench.rag.services.configuration.prompt_optimize_service.LLMRunnable"
        ) as mock_runnable_cls:
            mock_qa_inst = AsyncMock()
            mock_qa_inst.get_active_config = AsyncMock(return_value=_make_active_config())
            mock_qa_cls.return_value = mock_qa_inst

            mock_llm_inst = AsyncMock()
            mock_llm_inst.get_by_id = AsyncMock(return_value=llm_runtime)
            mock_llm_cls.return_value = mock_llm_inst

            mock_runnable = AsyncMock()
            mock_runnable.ainvoke = AsyncMock(return_value=resp)
            mock_runnable_cls.return_value = mock_runnable

            result = await service.optimize(
                scope="system",
                content="You are a helpful assistant. Answer based on {{context}}.",
                template_type=1,
                language=1,
            )

        assert result["scope"] == "system"
        assert "optimized" in result
        assert result["provider"] == "openai"

    async def test_optimize_user_scope_success(self, mock_session):
        service = PromptOptimizeService(mock_session)
        llm_runtime = _make_llm_runtime()
        resp = MagicMock()
        resp.content = VALID_USER_OPTIMIZED
        resp.input_tokens = 100
        resp.output_tokens = 200

        with patch(
            "rag_workbench.rag.services.configuration.prompt_optimize_service.QAConfigDefaultsService"
        ) as mock_qa_cls, patch(
            "rag_workbench.rag.services.configuration.prompt_optimize_service.LLMConfigService"
        ) as mock_llm_cls, patch(
            "rag_workbench.rag.services.configuration.prompt_optimize_service.LLMRunnable"
        ) as mock_runnable_cls:
            mock_qa_inst = AsyncMock()
            mock_qa_inst.get_active_config = AsyncMock(return_value=_make_active_config())
            mock_qa_cls.return_value = mock_qa_inst

            mock_llm_inst = AsyncMock()
            mock_llm_inst.get_by_id = AsyncMock(return_value=llm_runtime)
            mock_llm_cls.return_value = mock_llm_inst

            mock_runnable = AsyncMock()
            mock_runnable.ainvoke = AsyncMock(return_value=resp)
            mock_runnable_cls.return_value = mock_runnable

            result = await service.optimize(
                scope="user",
                content="Context: {{context}}\nQuestion: {{question}}",
                template_type=1,
                language=1,
            )

        assert result["scope"] == "user"

    async def test_optimize_raises_on_invalid_scope(self, mock_session):
        service = PromptOptimizeService(mock_session)
        with pytest.raises(ValueError, match="scope 仅支持"):
            await service.optimize(scope="invalid", content="some content")

    async def test_optimize_raises_on_empty_content(self, mock_session):
        service = PromptOptimizeService(mock_session)
        with pytest.raises(ValueError, match="不能为空"):
            await service.optimize(scope="system", content="   ")

    async def test_optimize_raises_when_no_active_config(self, mock_session):
        service = PromptOptimizeService(mock_session)
        with patch(
            "rag_workbench.rag.services.configuration.prompt_optimize_service.QAConfigDefaultsService"
        ) as mock_qa_cls:
            mock_qa_inst = AsyncMock()
            mock_qa_inst.get_active_config = AsyncMock(return_value=None)
            mock_qa_cls.return_value = mock_qa_inst

            with pytest.raises(ValueError, match="未找到激活的问答默认配置"):
                await service.optimize(scope="system", content="some content")

    async def test_optimize_raises_when_no_llm_config_id(self, mock_session):
        service = PromptOptimizeService(mock_session)
        with patch(
            "rag_workbench.rag.services.configuration.prompt_optimize_service.QAConfigDefaultsService"
        ) as mock_qa_cls:
            mock_qa_inst = AsyncMock()
            mock_qa_inst.get_active_config = AsyncMock(return_value={
                "answer_llm_config": {"llm_config_id": 1},
                "fast_llm_config": {"prompt_optimize": {"llm_config_id": None}},
            })
            mock_qa_cls.return_value = mock_qa_inst

            with pytest.raises(ValueError, match="提示词优化模型未配置"):
                await service.optimize(scope="system", content="some content")

    async def test_optimize_raises_on_missing_structure(self, mock_session):
        service = PromptOptimizeService(mock_session)
        llm_runtime = _make_llm_runtime()
        resp = MagicMock()
        resp.content = "# 角色\n只有角色没有其他标题"
        resp.input_tokens = 10
        resp.output_tokens = 10

        with patch(
            "rag_workbench.rag.services.configuration.prompt_optimize_service.QAConfigDefaultsService"
        ) as mock_qa_cls, patch(
            "rag_workbench.rag.services.configuration.prompt_optimize_service.LLMConfigService"
        ) as mock_llm_cls, patch(
            "rag_workbench.rag.services.configuration.prompt_optimize_service.LLMRunnable"
        ) as mock_runnable_cls:
            mock_qa_inst = AsyncMock()
            mock_qa_inst.get_active_config = AsyncMock(return_value=_make_active_config())
            mock_qa_cls.return_value = mock_qa_inst

            mock_llm_inst = AsyncMock()
            mock_llm_inst.get_by_id = AsyncMock(return_value=llm_runtime)
            mock_llm_cls.return_value = mock_llm_inst

            mock_runnable = AsyncMock()
            mock_runnable.ainvoke = AsyncMock(return_value=resp)
            mock_runnable_cls.return_value = mock_runnable

            with pytest.raises(ValueError, match="缺少必备标题"):
                await service.optimize(
                    scope="system",
                    content="You are helpful.",
                )

    async def test_optimize_raises_when_system_scope_has_placeholders(self, mock_session):
        service = PromptOptimizeService(mock_session)
        llm_runtime = _make_llm_runtime()
        resp = MagicMock()
        resp.content = "# 角色\n助手。\n\n# 任务\n1. 回答。\n\n# 约束\n1. 限制。\n\n# 输出\n1. {{context}} 输出。"
        resp.input_tokens = 10
        resp.output_tokens = 10

        with patch(
            "rag_workbench.rag.services.configuration.prompt_optimize_service.QAConfigDefaultsService"
        ) as mock_qa_cls, patch(
            "rag_workbench.rag.services.configuration.prompt_optimize_service.LLMConfigService"
        ) as mock_llm_cls, patch(
            "rag_workbench.rag.services.configuration.prompt_optimize_service.LLMRunnable"
        ) as mock_runnable_cls:
            mock_qa_inst = AsyncMock()
            mock_qa_inst.get_active_config = AsyncMock(return_value=_make_active_config())
            mock_qa_cls.return_value = mock_qa_inst

            mock_llm_inst = AsyncMock()
            mock_llm_inst.get_by_id = AsyncMock(return_value=llm_runtime)
            mock_llm_cls.return_value = mock_llm_inst

            mock_runnable = AsyncMock()
            mock_runnable.ainvoke = AsyncMock(return_value=resp)
            mock_runnable_cls.return_value = mock_runnable

            with pytest.raises(ValueError, match="不应包含占位符"):
                await service.optimize(
                    scope="system",
                    content="You are a helpful assistant.",
                )

    async def test_optimize_raises_when_user_scope_has_duplicate_placeholder(self, mock_session):
        service = PromptOptimizeService(mock_session)
        llm_runtime = _make_llm_runtime()
        resp = MagicMock()
        resp.content = """# 任务
回答问题，基于 {{context}}。

# 约束
1. 仅使用 {{context}} 中的信息。

# 参数
## 检索上下文
```
{{context}}
```
## 用户问题
```
{{question}}
```"""
        resp.input_tokens = 10
        resp.output_tokens = 10

        with patch(
            "rag_workbench.rag.services.configuration.prompt_optimize_service.QAConfigDefaultsService"
        ) as mock_qa_cls, patch(
            "rag_workbench.rag.services.configuration.prompt_optimize_service.LLMConfigService"
        ) as mock_llm_cls, patch(
            "rag_workbench.rag.services.configuration.prompt_optimize_service.LLMRunnable"
        ) as mock_runnable_cls:
            mock_qa_inst = AsyncMock()
            mock_qa_inst.get_active_config = AsyncMock(return_value=_make_active_config())
            mock_qa_cls.return_value = mock_qa_inst

            mock_llm_inst = AsyncMock()
            mock_llm_inst.get_by_id = AsyncMock(return_value=llm_runtime)
            mock_llm_cls.return_value = mock_llm_inst

            mock_runnable = AsyncMock()
            mock_runnable.ainvoke = AsyncMock(return_value=resp)
            mock_runnable_cls.return_value = mock_runnable

            with pytest.raises(ValueError, match="重复"):
                await service.optimize(
                    scope="user",
                    content="{{context}} {{question}}",
                )

    async def test_optimize_raises_when_user_scope_loses_placeholder(self, mock_session):
        service = PromptOptimizeService(mock_session)
        llm_runtime = _make_llm_runtime()
        resp = MagicMock()
        resp.content = """# 任务
回答问题。

# 约束
1. 仅使用上下文。

# 参数
## 检索上下文
```
{{context}}
```"""
        resp.input_tokens = 10
        resp.output_tokens = 10

        with patch(
            "rag_workbench.rag.services.configuration.prompt_optimize_service.QAConfigDefaultsService"
        ) as mock_qa_cls, patch(
            "rag_workbench.rag.services.configuration.prompt_optimize_service.LLMConfigService"
        ) as mock_llm_cls, patch(
            "rag_workbench.rag.services.configuration.prompt_optimize_service.LLMRunnable"
        ) as mock_runnable_cls:
            mock_qa_inst = AsyncMock()
            mock_qa_inst.get_active_config = AsyncMock(return_value=_make_active_config())
            mock_qa_cls.return_value = mock_qa_inst

            mock_llm_inst = AsyncMock()
            mock_llm_inst.get_by_id = AsyncMock(return_value=llm_runtime)
            mock_llm_cls.return_value = mock_llm_inst

            mock_runnable = AsyncMock()
            mock_runnable.ainvoke = AsyncMock(return_value=resp)
            mock_runnable_cls.return_value = mock_runnable

            with pytest.raises(ValueError, match="缺失占位符"):
                await service.optimize(
                    scope="user",
                    content="{{context}} {{question}}",
                )


class TestPlaceholderHint:
    def test_user_scope_no_template_type_returns_fallback_none(self):
        result = _placeholder_hint(None, "user")
        assert result == PH_HINT_FALLBACK_NONE

    def test_user_scope_unknown_template_type_returns_fallback_unknown(self):
        result = _placeholder_hint(999, "user")
        assert result == PH_HINT_FALLBACK_UNKNOWN

    def test_user_scope_known_template_type_returns_params(self):
        result = _placeholder_hint(1, "user")
        assert "占位符" in result or "模板类型" in result

    def test_system_scope_no_template_type_uses_generic_forbid_list(self):
        result = _placeholder_hint(None, "system")
        assert "严禁" in result or "系统提示词" in result

    def test_system_scope_known_template_type_uses_param_names(self):
        result = _placeholder_hint(1, "system")
        assert "严禁" in result


class TestPlaybookHint:
    def test_none_template_type_returns_fallback_none(self):
        result = _playbook_hint(None)
        assert result == PLAYBOOK_FALLBACK_NONE

    def test_unknown_template_type_returns_fallback_unknown(self):
        result = _playbook_hint(999)
        assert result == PLAYBOOK_FALLBACK_UNKNOWN

    def test_known_template_type_returns_playbook(self):
        result = _playbook_hint(1)
        assert len(result) > 0
        assert "必须做" in result or "RAG" in result


class TestExtractPlaceholders:
    def test_extracts_single_placeholder(self):
        result = _extract_placeholders("Hello {{name}}")
        assert result == {"name"}

    def test_extracts_multiple_placeholders(self):
        result = _extract_placeholders("{{context}} and {{question}} and {{history}}")
        assert result == {"context", "question", "history"}

    def test_empty_string_returns_empty_set(self):
        result = _extract_placeholders("")
        assert result == set()

    def test_none_like_empty_returns_empty_set(self):
        result = _extract_placeholders(None)
        assert result == set()


class TestCountPlaceholders:
    def test_counts_duplicates(self):
        result = _count_placeholders("{{context}} and {{context}} and {{question}}")
        assert result["context"] == 2
        assert result["question"] == 1

    def test_empty_string_returns_empty_dict(self):
        result = _count_placeholders("")
        assert result == {}


class TestExtractFinal:
    def test_extracts_content_from_final_tags(self):
        text = "<thinking>分析过程</thinking>\n<final>最终内容</final>"
        result = _extract_final(text)
        assert result == "最终内容"

    def test_fallback_to_open_final_tag(self):
        text = "<final>这是最终内容，没有闭合标签"
        result = _extract_final(text)
        assert "最终内容" in result

    def test_returns_raw_when_no_tags(self):
        text = "直接输出的提示词内容"
        result = _extract_final(text)
        assert "直接输出" in result

    def test_strips_code_block_wrapper(self):
        text = "```\n# 角色\n内容\n```"
        result = _extract_final(text)
        assert "```" not in result
        assert "# 角色" in result

    def test_removes_thinking_tag(self):
        text = "<thinking>思考过程</thinking>\n直接输出内容"
        result = _extract_final(text)
        assert "思考过程" not in result
        assert "直接输出内容" in result

    def test_removes_leading_intro(self):
        text = "以下是优化后的提示词：\n\n# 角色\n内容"
        result = _extract_final(text)
        assert "以下是" not in result


class TestStripWrappers:
    def test_strips_backtick_wrapper(self):
        text = "```\n内容\n```"
        result = _strip_wrappers(text)
        assert result == "内容"

    def test_strips_backtick_with_language(self):
        text = "```markdown\n内容\n```"
        result = _strip_wrappers(text)
        assert result == "内容"

    def test_no_wrapper_returned_unchanged(self):
        text = "直接内容"
        result = _strip_wrappers(text)
        assert result == "直接内容"


class TestBuildRuntimeParams:
    def test_non_alibaba_provider_no_thinking(self):
        llm_config = _make_llm_runtime("openai", "gpt-4")
        result = _build_runtime_params(llm_config)
        assert "provider_extra" not in result
        assert result["default_parameters"]["temperature"] == 0.2

    def test_alibaba_qwen_plus_enables_thinking_false(self):
        llm_config = _make_llm_runtime("alibaba", "qwen-plus")
        result = _build_runtime_params(llm_config)
        assert result.get("provider_extra", {}).get("enable_thinking") is False

    def test_alibaba_qwen_max_enables_thinking_false(self):
        llm_config = _make_llm_runtime("dashscope", "qwen-max-2025")
        result = _build_runtime_params(llm_config)
        assert result.get("provider_extra", {}).get("enable_thinking") is False

    def test_alibaba_unknown_model_no_thinking(self):
        llm_config = _make_llm_runtime("alibaba", "other-model")
        result = _build_runtime_params(llm_config)
        assert "provider_extra" not in result
