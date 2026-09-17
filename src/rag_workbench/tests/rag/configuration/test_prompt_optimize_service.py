"""配置驱动的提示词优化服务测试。"""

from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from rag_workbench.rag.services.configuration.prompt_optimize_service import (
    PromptOptimizeService,
    _count_placeholders,
    _extract_placeholders,
)
from rag_workbench.schemas.common.runtime_config import PromptTemplateRuntime


def _active_config(*, llm_config_id=1, template_id=14):
    return {
        "fast_llm_config": {
            "prompt_optimize": {
                "llm_config_id": llm_config_id,
                "prompt_template_id": template_id,
                "llm_parameters": {"temperature": 0},
            }
        }
    }


def _template() -> PromptTemplateRuntime:
    return PromptTemplateRuntime(
        id=14,
        template_code="optimizer",
        template_name="optimizer",
        template_type=14,
        language=1,
        version="1.0",
        system_prompt="optimizer contract",
        user_prompt_template=(
            "{{content}}|{{scope}}|{{counterpart}}|{{template_type}}|"
            "{{template_variables}}|{{language}}|{{description}}"
        ),
        variables={},
        example_input=None,
        example_output=None,
        description=None,
        is_enabled=True,
        deleted_flag=False,
    )


def _llm_runtime():
    runtime = MagicMock()
    runtime.provider = "openai"
    runtime.model_name = "test-model"
    return runtime


@pytest.fixture
def service():
    return PromptOptimizeService(AsyncMock())


async def _run(service, *, optimized, scope="user", content="{{question}}"):
    response = MagicMock(content=optimized, input_tokens=7, output_tokens=9)
    runnable = MagicMock()
    runnable.ainvoke = AsyncMock(return_value=response)
    defaults = MagicMock()
    defaults.get_active_config = AsyncMock(return_value=_active_config())
    llm_service = MagicMock()
    llm_service.get_by_id = AsyncMock(return_value=_llm_runtime())

    with patch(
        "rag_workbench.rag.services.configuration.prompt_optimize_service.QAConfigDefaultsService",
        return_value=defaults,
    ), patch(
        "rag_workbench.rag.services.configuration.prompt_optimize_service.LLMConfigService",
        return_value=llm_service,
    ), patch(
        "rag_workbench.rag.services.configuration.prompt_optimize_service.require_prompt_template",
        AsyncMock(return_value=_template()),
    ) as require_template, patch(
        "rag_workbench.rag.services.configuration.prompt_optimize_service.LLMRunnable",
        return_value=runnable,
    ):
        result = await service.optimize(
            scope=scope,
            content=content,
            template_type=1,
            language=1,
            description="answer template",
            counterpart="static counterpart",
        )
    return result, require_template, runnable


class TestPromptOptimizeService:
    async def test_uses_adjacent_managed_template(self, service):
        result, require_template, runnable = await _run(
            service,
            optimized="optimized {{question}}",
        )
        assert result["optimized"] == "optimized {{question}}"
        require_template.assert_awaited_once_with(
            service.session,
            template_id=14,
            expected_type=14,
            scene_name="提示词优化",
        )
        messages = runnable.ainvoke.await_args.args[0]
        assert "answer template" in messages[-1]["content"]

    async def test_rejects_placeholder_loss(self, service):
        with pytest.raises(ValueError, match="变量占位符与原内容不一致"):
            await _run(service, optimized="optimized", content="{{question}}")

    async def test_rejects_duplicate_placeholder(self, service):
        with pytest.raises(ValueError, match="重复变量占位符"):
            await _run(
                service,
                optimized="{{question}} {{question}}",
                content="{{question}}",
            )

    async def test_system_scope_rejects_placeholder(self, service):
        with pytest.raises(ValueError, match="系统提示词不允许包含变量占位符"):
            await _run(
                service,
                optimized="{{question}}",
                scope="system",
                content="static",
            )

    async def test_missing_adjacent_llm_fails_fast(self, service):
        defaults = MagicMock()
        defaults.get_active_config = AsyncMock(
            return_value=_active_config(llm_config_id=None)
        )
        with patch(
            "rag_workbench.rag.services.configuration.prompt_optimize_service.QAConfigDefaultsService",
            return_value=defaults,
        ):
            with pytest.raises(ValueError, match="提示词优化模型未配置"):
                await service.optimize(scope="system", content="static")


def test_extract_placeholders():
    assert _extract_placeholders("{{question}} {{context}} {{question}}") == {
        "question",
        "context",
    }


def test_count_placeholders():
    assert _count_placeholders("{{question}} {{question}}") == {"question": 2}
