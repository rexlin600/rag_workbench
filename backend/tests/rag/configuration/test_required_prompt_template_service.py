from unittest.mock import AsyncMock, MagicMock

import pytest

from foundation.domains.ai_config.models.prompt_template import PromptTemplate
from foundation.domains.ai_config.services.required_prompt_template_service import (
    PromptTemplateConfigurationError,
    PromptTemplateRenderError,
    render_required_template,
    require_prompt_template,
)


def _template(*, template_type=2, user_template="{{history}}\n{{question}}"):
    template = MagicMock(spec=PromptTemplate)
    template.id = 7
    template.template_code = "scene"
    template.template_name = "Scene"
    template.template_type = template_type
    template.language = 1
    template.version = "v1.0"
    template.system_prompt = "Static system content"
    template.user_prompt_template = user_template
    template.variables = {}
    template.example_input = None
    template.example_output = None
    template.description = None
    template.is_enabled = True
    template.deleted_flag = False
    return template


def _session_with(template):
    result = MagicMock()
    result.scalar_one_or_none.return_value = template
    session = AsyncMock()
    session.execute = AsyncMock(return_value=result)
    return session


async def test_requires_template_id():
    with pytest.raises(PromptTemplateConfigurationError, match="必须配置"):
        await require_prompt_template(
            AsyncMock(),
            template_id=None,
            expected_type=2,
            scene_name="规划检索",
        )


async def test_rejects_missing_disabled_or_deleted_template():
    with pytest.raises(PromptTemplateConfigurationError, match="不存在、已禁用或已删除"):
        await require_prompt_template(
            _session_with(None),
            template_id=7,
            expected_type=2,
            scene_name="规划检索",
        )


async def test_rejects_template_type_mismatch():
    with pytest.raises(PromptTemplateConfigurationError, match="类型错误"):
        await require_prompt_template(
            _session_with(_template(template_type=1)),
            template_id=7,
            expected_type=2,
            scene_name="规划检索",
        )


async def test_rejects_missing_contract_variable():
    with pytest.raises(PromptTemplateConfigurationError, match="history"):
        await require_prompt_template(
            _session_with(_template(user_template="{{question}}")),
            template_id=7,
            expected_type=2,
            scene_name="规划检索",
        )


async def test_rejects_unregistered_variable():
    with pytest.raises(PromptTemplateConfigurationError, match="extra"):
        await require_prompt_template(
            _session_with(_template(user_template="{{history}}\n{{question}}\n{{extra}}")),
            template_id=7,
            expected_type=2,
            scene_name="规划检索",
        )


async def test_loads_valid_runtime_snapshot():
    loaded = await require_prompt_template(
        _session_with(_template()),
        template_id=7,
        expected_type=2,
        scene_name="规划检索",
    )
    assert loaded.id == 7
    assert loaded.template_type == 2


async def test_strict_render_requires_all_values():
    loaded = await require_prompt_template(
        _session_with(_template()),
        template_id=7,
        expected_type=2,
        scene_name="规划检索",
    )
    with pytest.raises(PromptTemplateRenderError, match="history"):
        render_required_template(loaded, question="current")


async def test_strict_render_replaces_registered_values():
    loaded = await require_prompt_template(
        _session_with(_template()),
        template_id=7,
        expected_type=2,
        scene_name="规划检索",
    )
    rendered = render_required_template(
        loaded,
        history="previous",
        question="current",
    )
    assert rendered == "previous\ncurrent"


async def test_strict_render_does_not_parse_placeholders_from_runtime_values():
    loaded = await require_prompt_template(
        _session_with(_template()),
        template_id=7,
        expected_type=2,
        scene_name="规划检索",
    )
    rendered = render_required_template(
        loaded,
        history="literal {{external_value}}",
        question="current",
    )
    assert rendered == "literal {{external_value}}\ncurrent"


async def test_memory_scene_type_is_no_longer_registered():
    """无状态边界：mem0 场景模板类型（18 长期记忆抽取）已从注册表移除。"""
    with pytest.raises(PromptTemplateConfigurationError, match="未注册的模板类型"):
        await require_prompt_template(
            _session_with(_template(template_type=18, user_template="Static instruction")),
            template_id=7,
            expected_type=18,
            scene_name="长期记忆抽取",
        )


async def test_legacy_memory_placeholders_render_empty():
    """旧应答模板仍声明 profile / long_term_memory 时不报错，渲染为空串。"""
    loaded = await require_prompt_template(
        _session_with(
            _template(
                template_type=1,
                user_template="Q={{question}} C={{context}} H={{history}} P={{profile}} L={{long_term_memory}}",
            )
        ),
        template_id=7,
        expected_type=1,
        scene_name="应答 LLM",
    )
    rendered = render_required_template(loaded, context="C", question="Q", history="H")
    assert rendered == "Q=Q C=C H=H P= L="
