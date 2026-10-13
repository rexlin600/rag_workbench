from typing import Any

from pydantic import BaseModel, Field

from foundation.domains.ai_config.schemas.dto.prompt_template_dto import (
    PromptTemplateBase,
)


class PromptTemplateCreate(PromptTemplateBase):
    """创建提示词模板请求模型"""



class PromptTemplateUpdate(BaseModel):
    """更新提示词模板请求模型"""

    template_name: str | None = Field(None, min_length=1, max_length=100)
    template_type: int | None = Field(None, ge=1, le=30)
    language: int | None = Field(None, ge=1, le=3)
    version: str | None = Field(None, max_length=32)
    system_prompt: str | None = None
    user_prompt_template: str | None = Field(None, min_length=1)
    variables: dict[str, Any] | None = None
    example_input: dict[str, Any] | None = None
    example_output: str | None = None
    description: str | None = None


class PromptTemplateQuery(BaseModel):
    """提示词模板查询参数模型"""

    template_code: str | None = Field(None, description="模板标识码（模糊查询）")
    template_name: str | None = Field(None, description="模板名称（模糊查询）")
    template_type: int | None = Field(None, ge=1, le=30)
    language: int | None = Field(None, ge=1, le=3)
    is_enabled: bool | None = None
    sort_by: str | None = None
    sort_order: str | None = Field("asc", pattern="^(asc|desc)$")


class PromptTemplateToggleRequest(BaseModel):
    """模板启用/禁用请求模型"""

    is_enabled: bool = Field(..., description="是否启用")


class PromptTemplateBatchDeleteRequest(BaseModel):
    """批量删除模板请求模型"""

    ids: list[int] = Field(..., min_length=1)


class PromptTemplateBatchToggleRequest(BaseModel):
    """批量启用/禁用模板请求模型"""

    ids: list[int] = Field(..., min_length=1)
    is_enabled: bool = Field(..., description="是否启用")
