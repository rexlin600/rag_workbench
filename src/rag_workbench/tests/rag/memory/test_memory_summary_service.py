"""配置驱动的会话摘要生成测试。"""

from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from rag_workbench.rag.services.memory.memory_summary_service import (
    _merge_runtime_params,
    _peek_max_tokens,
    generate_summary,
)
from rag_workbench.schemas.common.runtime_config import (
    LLMRuntimeConfig,
    PromptTemplateRuntime,
)


def _llm(*, max_output_tokens=None) -> LLMRuntimeConfig:
    return LLMRuntimeConfig(
        id=1,
        provider="openai",
        model_name="test-model",
        model_display_name="test-model",
        base_url=None,
        api_key_env=None,
        max_input_tokens=8192,
        max_output_tokens=max_output_tokens,
        context_window=8192,
        supports_reasoning=False,
        supports_streaming=True,
        supports_vision=False,
        supports_function=False,
        default_parameters={},
        provider_extra={},
        extra_headers=None,
        is_enabled=True,
        deleted_flag=False,
    )


def _template() -> PromptTemplateRuntime:
    return PromptTemplateRuntime(
        id=5,
        template_code="summary",
        template_name="summary",
        template_type=5,
        language=1,
        version="1.0",
        system_prompt="summary contract",
        user_prompt_template="previous={{summary}}\nnew={{dialog}}",
        variables={},
        example_input=None,
        example_output=None,
        description=None,
        is_enabled=True,
        deleted_flag=False,
    )


class TestGenerateSummary:
    async def test_empty_turns_short_circuit(self):
        result = await generate_summary(_llm(), {}, None, "", 100, _template())
        assert result is None

    async def test_renders_managed_template_and_calls_llm(self):
        response = MagicMock(content="new summary")
        runnable = MagicMock()
        runnable.ainvoke = AsyncMock(return_value=response)
        with patch(
            "rag_workbench.engine.llm.runnable.LLMRunnable",
            return_value=runnable,
        ):
            result = await generate_summary(
                _llm(),
                {"temperature": 0},
                "old summary",
                "Q: new\nA: answer",
                200,
                _template(),
            )
        assert result == "new summary"
        messages = runnable.ainvoke.await_args.args[0]
        assert messages[0]["content"] == "summary contract"
        assert "old summary" in messages[-1]["content"]
        assert "Q: new" in messages[-1]["content"]

    async def test_output_limit_violation_fails_fast(self):
        with pytest.raises(ValueError, match="summary_max_tokens"):
            await generate_summary(
                _llm(max_output_tokens=100), {}, None, "dialog", 101, _template()
            )

    async def test_llm_error_propagates(self):
        runnable = MagicMock()
        runnable.ainvoke = AsyncMock(side_effect=RuntimeError("boom"))
        with patch(
            "rag_workbench.engine.llm.runnable.LLMRunnable",
            return_value=runnable,
        ):
            with pytest.raises(RuntimeError, match="boom"):
                await generate_summary(
                    _llm(), {}, None, "dialog", 100, _template()
                )


class TestRuntimeParams:
    def test_peek_nested_max_tokens(self):
        assert _peek_max_tokens({"default_parameters": {"max_tokens": "512"}}) == 512

    def test_merge_removes_stream_and_sets_limit(self):
        result = _merge_runtime_params({"stream": True, "temperature": 0}, 256)
        assert result == {"temperature": 0, "max_tokens": 256}

    def test_thinking_budget_is_respected(self):
        result = _merge_runtime_params(
            {
                "default_parameters": {},
                "provider_extra": {"enable_thinking": True, "thinking_budget": 1024},
            },
            100,
        )
        assert result["default_parameters"]["max_tokens"] == 2048
