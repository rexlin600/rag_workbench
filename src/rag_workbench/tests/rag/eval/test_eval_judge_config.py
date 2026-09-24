from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from rag_workbench.rag.services.configuration.required_prompt_template_service import (
    PromptTemplateConfigurationError,
)
from rag_workbench.rag.services.eval.eval_run_service import (
    EvalJudgeNotConfiguredError,
    resolve_judge_config,
)
from rag_workbench.schemas.common.runtime_config import PromptTemplateRuntime


def _db_result(record):
    result = MagicMock()
    result.scalar_one_or_none.return_value = record
    return result


def _qa_config(fast_llm_config):
    config = MagicMock()
    config.fast_llm_config = fast_llm_config
    return config


def _llm_config(llm_id=16, is_enabled=True):
    llm = MagicMock()
    llm.id = llm_id
    llm.is_enabled = is_enabled
    llm.model_display_name = "Qwen3.8-Flash"
    llm.model_name = "qwen3.8-flash"
    return llm


def _prompt_template_runtime(template_id=71):
    return PromptTemplateRuntime(
        id=template_id,
        template_code="ragas_context_precision_v1",
        template_name="RAGAS上下文精确率评测",
        template_type=20,
        language=1,
        version="v1.0",
        system_prompt="系统裁判提示词",
        user_prompt_template="question: {{question}}\ncontext: {{context}}\nanswer: {{answer}}",
        variables={},
        example_input=None,
        example_output=None,
        description="test",
        is_enabled=True,
        deleted_flag=False,
    )


async def test_raises_when_no_active_config():
    session = MagicMock()
    session.execute = AsyncMock(return_value=_db_result(None))
    with pytest.raises(EvalJudgeNotConfiguredError, match="尚未配置评测 LLM"):
        await resolve_judge_config(session)


async def test_raises_when_eval_section_missing():
    session = MagicMock()
    session.execute = AsyncMock(return_value=_db_result(_qa_config({"intent": {}})))
    with pytest.raises(EvalJudgeNotConfiguredError, match="尚未配置评测 LLM"):
        await resolve_judge_config(session)


async def test_raises_when_eval_llm_id_empty():
    session = MagicMock()
    session.execute = AsyncMock(
        return_value=_db_result(_qa_config({"eval": {"llm_config_id": None}}))
    )
    with pytest.raises(EvalJudgeNotConfiguredError, match="尚未配置评测 LLM"):
        await resolve_judge_config(session)


async def test_raises_when_llm_deleted():
    session = MagicMock()
    session.execute = AsyncMock(
        side_effect=[
            _db_result(_qa_config({"eval": {"llm_config_id": 99, "prompt_template_id": 71}})),
            _db_result(None),
        ]
    )
    with pytest.raises(EvalJudgeNotConfiguredError, match="不存在或已删除"):
        await resolve_judge_config(session)


async def test_raises_when_llm_disabled():
    session = MagicMock()
    session.execute = AsyncMock(
        side_effect=[
            _db_result(_qa_config({"eval": {"llm_config_id": 16, "prompt_template_id": 71}})),
            _db_result(_llm_config(is_enabled=False)),
        ]
    )
    with pytest.raises(EvalJudgeNotConfiguredError, match="未启用"):
        await resolve_judge_config(session)


async def test_raises_when_eval_prompt_template_id_empty():
    session = MagicMock()
    session.execute = AsyncMock(
        side_effect=[
            _db_result(_qa_config({"eval": {"llm_config_id": 16, "prompt_template_id": None}})),
            _db_result(_llm_config(is_enabled=True)),
        ]
    )
    with pytest.raises(EvalJudgeNotConfiguredError, match="尚未配置评测提示词模板"):
        await resolve_judge_config(session)


async def test_raises_when_eval_prompt_template_fails_contract():
    session = MagicMock()
    session.execute = AsyncMock(
        side_effect=[
            _db_result(_qa_config({"eval": {"llm_config_id": 16, "prompt_template_id": 999}})),
            _db_result(_llm_config(is_enabled=True)),
        ]
    )
    with patch(
        "rag_workbench.rag.services.configuration.required_prompt_template_service.require_prompt_template",
        side_effect=PromptTemplateConfigurationError("模板不存在"),
    ):
        with pytest.raises(EvalJudgeNotConfiguredError, match="模板不存在"):
            await resolve_judge_config(session)


async def test_resolves_enabled_llm_with_params_and_prompt_snapshot():
    params = {"temperature": 0.1}
    session = MagicMock()
    session.execute = AsyncMock(
        side_effect=[
            _db_result(_qa_config({"eval": {"llm_config_id": 16, "llm_parameters": params, "prompt_template_id": 71}})),
            _db_result(_llm_config()),
        ]
    )
    with patch(
        "rag_workbench.rag.services.configuration.required_prompt_template_service.require_prompt_template",
        return_value=_prompt_template_runtime(71),
    ):
        llm_id, snapshot, prompt_template_id = await resolve_judge_config(session)
        assert llm_id == 16
        assert snapshot == {"temperature": 0.1}
        assert prompt_template_id == 71


async def test_two_level_params_shape_kept_as_is():
    """双层参数形状原样快照，归一化交给 ragas 适配层。"""
    params = {"default_parameters": {"temperature": 0.2}, "provider_extra": {"top_k": 5}}
    session = MagicMock()
    session.execute = AsyncMock(
        side_effect=[
            _db_result(_qa_config({"eval": {"llm_config_id": 15, "llm_parameters": params, "prompt_template_id": 71}})),
            _db_result(_llm_config(llm_id=15)),
        ]
    )
    with patch(
        "rag_workbench.rag.services.configuration.required_prompt_template_service.require_prompt_template",
        return_value=_prompt_template_runtime(71),
    ):
        llm_id, snapshot, prompt_template_id = await resolve_judge_config(session)
        assert llm_id == 15
        assert snapshot == params
        assert prompt_template_id == 71
