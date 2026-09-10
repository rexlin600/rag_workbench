"""graphrag_app memory_summary_service 单元测试"""
from typing import Optional
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from rag_workbench.rag.services.memory.memory_summary_service import (
    build_summary_prompt,
    generate_summary,
    _peek_max_tokens,
    _merge_runtime_params,
)


def _make_llm_config(
    provider: str = "openai",
    model_name: str = "gpt-4o",
    max_output_tokens: Optional[int] = None,
) -> MagicMock:
    cfg = MagicMock()
    cfg.provider = provider
    cfg.model_name = model_name
    cfg.max_output_tokens = max_output_tokens
    return cfg


class TestBuildSummaryPrompt:
    def test_includes_summary_and_turns(self):
        """build_summary_prompt 包含历史摘要和新增对话"""
        prompt = build_summary_prompt("旧摘要", "Q: 问题\nA: 答案")
        assert "旧摘要" in prompt
        assert "Q: 问题" in prompt
        assert "A: 答案" in prompt

    def test_none_summary_renders_empty(self):
        """summary 为 None 时不报错"""
        prompt = build_summary_prompt(None, "Q: 问题\nA: 答案")
        assert "Q: 问题" in prompt


class TestPeekMaxTokens:
    def test_flat_max_tokens(self):
        """从平铺结构提取 max_tokens"""
        result = _peek_max_tokens({"max_tokens": 512})
        assert result == 512

    def test_nested_default_parameters(self):
        """从双层结构提取 max_tokens"""
        result = _peek_max_tokens({"default_parameters": {"max_tokens": 1024}})
        assert result == 1024

    def test_returns_none_for_empty(self):
        """空参数返回 None"""
        result = _peek_max_tokens(None)
        assert result is None

    def test_returns_none_for_bool_value(self):
        """布尔值不视为 max_tokens"""
        result = _peek_max_tokens({"max_tokens": True})
        assert result is None

    def test_string_numeric_value_converts(self):
        """字符串数字正确转换为 int"""
        result = _peek_max_tokens({"max_tokens": "2048"})
        assert result == 2048

    def test_float_value_converts_to_int(self):
        """浮点数转 int"""
        result = _peek_max_tokens({"max_tokens": 512.0})
        assert result == 512


class TestMergeRuntimeParams:
    def test_no_params_returns_max_tokens_in_default_params(self):
        """无 llm_parameters 时返回含 max_tokens 的双层结构"""
        result = _merge_runtime_params(None, 256)
        assert result == {"default_parameters": {"max_tokens": 256}}

    def test_flat_params_gets_max_tokens(self):
        """平铺参数结构注入 max_tokens"""
        result = _merge_runtime_params({"temperature": 0.7}, 512)
        assert result["max_tokens"] == 512
        assert result["temperature"] == 0.7

    def test_nested_params_gets_max_tokens(self):
        """双层参数结构的 default_parameters 注入 max_tokens"""
        params = {"default_parameters": {"temperature": 0.5}}
        result = _merge_runtime_params(params, 1024)
        assert result["default_parameters"]["max_tokens"] == 1024

    def test_stream_key_removed_from_flat_params(self):
        """平铺结构中 stream 字段被过滤"""
        result = _merge_runtime_params({"stream": True, "temperature": 0.7}, 512)
        assert "stream" not in result

    def test_thinking_mode_adjusts_max_tokens(self):
        """enable_thinking 模式下 max_tokens 不小于 thinking_budget + 1024"""
        params = {
            "default_parameters": {"temperature": 0.7},
            "provider_extra": {"enable_thinking": True, "thinking_budget": 8192},
        }
        result = _merge_runtime_params(params, 100)
        assert result["default_parameters"]["max_tokens"] >= 8192 + 1024


class TestGenerateSummary:
    async def test_returns_none_for_empty_turns(self):
        """新增对话为空时不调用 LLM，直接返回 None"""
        llm_config = _make_llm_config()
        result = await generate_summary(
            llm_config=llm_config,
            llm_parameters={},
            summary=None,
            new_turns_text="",
            max_tokens=500,
        )
        assert result is None

    async def test_returns_none_when_max_tokens_zero(self):
        """max_tokens <= 0 时直接返回 None"""
        llm_config = _make_llm_config()
        result = await generate_summary(
            llm_config=llm_config,
            llm_parameters={},
            summary=None,
            new_turns_text="Q: 问题\nA: 答案",
            max_tokens=0,
        )
        assert result is None

    async def test_raises_when_max_tokens_exceeds_model_limit(self):
        """summary_max_tokens 超过模型上限时抛出 ValueError"""
        llm_config = _make_llm_config(max_output_tokens=100)
        with pytest.raises(ValueError, match="summary_max_tokens"):
            await generate_summary(
                llm_config=llm_config,
                llm_parameters={},
                summary=None,
                new_turns_text="Q: 问题\nA: 答案",
                max_tokens=200,
            )

    async def test_successful_summary_generation(self):
        """正常调用 LLM 返回摘要文本"""
        llm_config = _make_llm_config()
        mock_response = MagicMock()
        mock_response.content = "这是生成的摘要文本"

        mock_runnable = MagicMock()
        mock_runnable.ainvoke = AsyncMock(return_value=mock_response)

        with patch("rag_workbench.engine.llm.runnable.LLMRunnable", return_value=mock_runnable):
            import rag_workbench.engine.llm.runnable as _mod
            _mod.LLMRunnable = MagicMock(return_value=mock_runnable)

            result = await generate_summary(
                llm_config=llm_config,
                llm_parameters={"max_tokens": 500},
                summary="旧摘要",
                new_turns_text="Q: 新问题\nA: 新答案",
                max_tokens=500,
            )

        assert result == "这是生成的摘要文本"

    async def test_returns_none_when_llm_returns_empty_content(self):
        """LLM 返回空内容时返回 None"""
        llm_config = _make_llm_config()
        mock_response = MagicMock()
        mock_response.content = "   "

        mock_runnable = MagicMock()
        mock_runnable.ainvoke = AsyncMock(return_value=mock_response)

        import rag_workbench.engine.llm.runnable as _llm_mod
        _llm_mod.LLMRunnable = MagicMock(return_value=mock_runnable)

        result = await generate_summary(
            llm_config=llm_config,
            llm_parameters={},
            summary=None,
            new_turns_text="Q: 问题\nA: 答案",
            max_tokens=500,
        )

        assert result is None

    async def test_llm_exception_propagates(self):
        """LLM 调用抛出异常时向上传播"""
        llm_config = _make_llm_config()

        mock_runnable = MagicMock()
        mock_runnable.ainvoke = AsyncMock(side_effect=Exception("LLM error"))

        import rag_workbench.engine.llm.runnable as _llm_mod
        _llm_mod.LLMRunnable = MagicMock(return_value=mock_runnable)

        with pytest.raises(Exception, match="LLM error"):
            await generate_summary(
                llm_config=llm_config,
                llm_parameters={},
                summary=None,
                new_turns_text="Q: 问题\nA: 答案",
                max_tokens=500,
            )

    async def test_uses_custom_user_prompt_template(self):
        """提供自定义 user_prompt_template 时使用模板渲染"""
        llm_config = _make_llm_config()
        mock_response = MagicMock()
        mock_response.content = "自定义模板摘要"

        mock_runnable = MagicMock()
        mock_runnable.ainvoke = AsyncMock(return_value=mock_response)

        import rag_workbench.engine.llm.runnable as _llm_mod
        _llm_mod.LLMRunnable = MagicMock(return_value=mock_runnable)

        with patch(
            "rag_workbench.rag.services.memory.memory_summary_service.render_template",
            return_value="渲染后的提示词",
        ) as mock_render:
            result = await generate_summary(
                llm_config=llm_config,
                llm_parameters={},
                summary="旧摘要",
                new_turns_text="Q: 问题\nA: 答案",
                max_tokens=500,
                user_prompt_template="自定义模板 {dialog}",
            )

        mock_render.assert_called_once()
        assert result == "自定义模板摘要"

    async def test_llm_max_tokens_limits_summary_max_tokens(self):
        """llm_parameters 中 max_tokens 限制 summary_max_tokens"""
        llm_config = _make_llm_config()
        mock_response = MagicMock()
        mock_response.content = "摘要内容"

        mock_runnable = MagicMock()
        mock_runnable.ainvoke = AsyncMock(return_value=mock_response)

        import rag_workbench.engine.llm.runnable as _llm_mod
        _llm_mod.LLMRunnable = MagicMock(return_value=mock_runnable)

        result = await generate_summary(
            llm_config=llm_config,
            llm_parameters={"max_tokens": 200},
            summary=None,
            new_turns_text="Q: 问题\nA: 答案",
            max_tokens=500,
        )
        assert result == "摘要内容"

    async def test_uses_custom_system_prompt(self):
        """提供自定义 system_prompt 时使用自定义提示词"""
        llm_config = _make_llm_config()
        mock_response = MagicMock()
        mock_response.content = "自定义系统提示词摘要"

        mock_runnable = MagicMock()
        mock_runnable.ainvoke = AsyncMock(return_value=mock_response)

        import rag_workbench.engine.llm.runnable as _llm_mod
        _llm_mod.LLMRunnable = MagicMock(return_value=mock_runnable)

        result = await generate_summary(
            llm_config=llm_config,
            llm_parameters={},
            summary=None,
            new_turns_text="Q: 问题\nA: 答案",
            max_tokens=500,
            system_prompt="自定义系统提示词",
        )
        assert result == "自定义系统提示词摘要"


class TestPeekMaxTokensEdgeCases:
    def test_max_completion_tokens_key(self):
        """从 max_completion_tokens 键提取值"""
        result = _peek_max_tokens({"max_completion_tokens": 1024})
        assert result == 1024

    def test_nested_max_completion_tokens(self):
        """双层结构中从 max_completion_tokens 提取"""
        result = _peek_max_tokens({"default_parameters": {"max_completion_tokens": 2048}})
        assert result == 2048

    def test_invalid_string_returns_none(self):
        """无法转换的字符串返回 None"""
        result = _peek_max_tokens({"max_tokens": "not_a_number"})
        assert result is None


class TestMergeRuntimeParamsEdgeCases:
    def test_flat_thinking_mode_adjusts_max_tokens(self):
        """平铺结构中 enable_thinking 模式调整 max_tokens"""
        params = {"enable_thinking": True, "thinking_budget": 4096}
        result = _merge_runtime_params(params, 100)
        assert result.get("max_tokens", 0) >= 4096 + 1024

    def test_nested_with_provider_extra_preserved(self):
        """双层结构中 provider_extra 被保留"""
        params = {
            "default_parameters": {"temperature": 0.5},
            "provider_extra": {"some_key": "val"},
        }
        result = _merge_runtime_params(params, 256)
        assert result["provider_extra"]["some_key"] == "val"
