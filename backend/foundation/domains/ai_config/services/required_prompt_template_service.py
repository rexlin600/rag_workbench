"""Strict prompt-template loading and rendering for runtime LLM scenes."""

from __future__ import annotations

from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from foundation.domains.ai_config.models.prompt_template import PromptTemplate
from foundation.domains.ai_config.schemas.runtime_config import PromptTemplateRuntime
from foundation.utils.template_params import (
    TEMPLATE_TYPE_SPECS,
    extract_template_variables,
    render_template,
)


class PromptTemplateConfigurationError(ValueError):
    """Raised when an enabled scene has no valid managed template."""


class PromptTemplateRenderError(ValueError):
    """Raised when runtime values do not satisfy a template contract."""


def _runtime_snapshot(template: PromptTemplate) -> PromptTemplateRuntime:
    return PromptTemplateRuntime(
        id=template.id,
        template_code=template.template_code,
        template_name=template.template_name,
        template_type=template.template_type,
        language=template.language,
        version=template.version,
        system_prompt=template.system_prompt,
        user_prompt_template=template.user_prompt_template,
        variables=dict(template.variables or {}),
        example_input=template.example_input,
        example_output=template.example_output,
        description=template.description,
        is_enabled=template.is_enabled,
        deleted_flag=template.deleted_flag,
    )


def validate_prompt_template_contract(
    template: PromptTemplate | PromptTemplateRuntime,
    *,
    expected_type: int,
    scene_name: str,
) -> None:
    if template.template_type != expected_type:
        raise PromptTemplateConfigurationError(
            f"{scene_name}提示词模板类型错误：期望 {expected_type}，实际 {template.template_type}"
        )
    spec = TEMPLATE_TYPE_SPECS.get(expected_type)
    if spec is None:
        raise PromptTemplateConfigurationError(f"{scene_name}使用了未注册的模板类型 {expected_type}")
    system_variables = extract_template_variables(template.system_prompt or "")
    if system_variables:
        names = ", ".join(sorted(system_variables))
        raise PromptTemplateConfigurationError(
            f"{scene_name}系统提示词必须是静态文本，不能包含变量：{names}"
        )
    declared = extract_template_variables(template.user_prompt_template)
    required = set(spec.param_names())
    # 无状态化前的历史占位符（profile / long_term_memory）允许旧模板继续声明，渲染时固定为空
    unknown = declared - required - set(spec.legacy_names())
    missing = required - declared
    if missing:
        raise PromptTemplateConfigurationError(
            f"{scene_name}提示词模板缺少变量：{', '.join(sorted(missing))}"
        )
    if unknown:
        raise PromptTemplateConfigurationError(
            f"{scene_name}提示词模板包含未注册变量：{', '.join(sorted(unknown))}"
        )


async def require_prompt_template(
    session: AsyncSession,
    *,
    template_id: int | None,
    expected_type: int | None,
    scene_name: str,
) -> PromptTemplateRuntime:
    if template_id is None:
        raise PromptTemplateConfigurationError(f"{scene_name}必须配置提示词模板")
    stmt = select(PromptTemplate).where(
        PromptTemplate.id == template_id,
        PromptTemplate.is_enabled,
        PromptTemplate.deleted_flag.is_(False),
    )
    template = (await session.execute(stmt)).scalar_one_or_none()
    if template is None:
        raise PromptTemplateConfigurationError(
            f"{scene_name}提示词模板不存在、已禁用或已删除：{template_id}"
        )
    # expected_type 为空（自定义任务类型）时仅要求模板存在且启用，不强制类型匹配
    if expected_type is not None:
        validate_prompt_template_contract(
            template,
            expected_type=expected_type,
            scene_name=scene_name,
        )
    return _runtime_snapshot(template)


def render_required_template(
    template: PromptTemplateRuntime,
    **values: Any,
) -> str:
    spec = TEMPLATE_TYPE_SPECS.get(template.template_type)
    if spec is None:
        raise PromptTemplateRenderError(f"未注册的模板类型：{template.template_type}")
    required = set(spec.param_names())
    missing_values = required - set(values)
    if missing_values:
        raise PromptTemplateRenderError(
            f"模板 {template.id} 缺少渲染参数：{', '.join(sorted(missing_values))}"
        )
    declared = extract_template_variables(template.user_prompt_template)
    # 无状态化前的历史占位符（profile / long_term_memory）允许旧模板声明，渲染时固定为空
    unknown_template_variables = declared - required - set(spec.legacy_names())
    missing_template_variables = required - declared
    if missing_template_variables:
        raise PromptTemplateRenderError(
            f"模板 {template.id} 缺少变量：{', '.join(sorted(missing_template_variables))}"
        )
    if unknown_template_variables:
        raise PromptTemplateRenderError(
            f"模板 {template.id} 包含未注册变量：{', '.join(sorted(unknown_template_variables))}"
        )
    rendered = render_template(
        template.template_type,
        template.user_prompt_template,
        **{key: str(values[key]) for key in required},
    )
    return rendered
