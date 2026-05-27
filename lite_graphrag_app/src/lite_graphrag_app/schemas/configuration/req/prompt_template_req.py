from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field

from lite_graph_rag_app.schemas.configuration.dto.prompt_template_dto import PromptTemplateBase


class PromptTemplateCreate(PromptTemplateBase):
    """创建提示词模板请求模型"""

    pass


class PromptTemplateUpdate(BaseModel):
    """更新提示词模板请求模型"""

    template_name: Optional[str] = Field(None, min_length=1, max_length=100)
    template_type: Optional[int] = Field(None, ge=1, le=11)
    language: Optional[int] = Field(None, ge=1, le=3)
    version: Optional[str] = Field(None, max_length=32)
    system_prompt: Optional[str] = None
    user_prompt_template: Optional[str] = Field(None, min_length=1)
    variables: Optional[Dict[str, Any]] = None
    example_input: Optional[Dict[str, Any]] = None
    example_output: Optional[str] = None
    is_default: Optional[bool] = None
    description: Optional[str] = None


class PromptTemplateQuery(BaseModel):
    """提示词模板查询参数模型"""

    template_code: Optional[str] = Field(None, description="模板标识码（模糊查询）")
    template_name: Optional[str] = Field(None, description="模板名称（模糊查询）")
    template_type: Optional[int] = Field(None, ge=1, le=11)
    language: Optional[int] = Field(None, ge=1, le=3)
    is_enabled: Optional[bool] = None
    is_system: Optional[bool] = None
    sort_by: Optional[str] = None
    sort_order: Optional[str] = Field("asc", pattern="^(asc|desc)$")


class PromptTemplateToggleRequest(BaseModel):
    """模板启用/禁用请求模型"""

    is_enabled: bool = Field(..., description="是否启用")


class PromptTemplateBatchDeleteRequest(BaseModel):
    """批量删除模板请求模型"""

    ids: List[int] = Field(..., min_length=1)


class PromptTemplateBatchToggleRequest(BaseModel):
    """批量启用/禁用模板请求模型"""

    ids: List[int] = Field(..., min_length=1)
    is_enabled: bool = Field(..., description="是否启用")
