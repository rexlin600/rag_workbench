from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel, ConfigDict, Field

from lite_graph_rag_app.schemas.configuration.dto.prompt_template_dto import PromptTemplateBase


class PromptTemplateInfo(PromptTemplateBase):
    """提示词模板信息响应模型"""

    id: int = Field(..., description="模板ID")
    is_system: bool = Field(..., description="是否为系统模板")
    is_enabled: bool = Field(..., description="是否启用")
    created_at: datetime = Field(..., description="创建时间")
    updated_at: datetime = Field(..., description="更新时间")
    template_type_name: Optional[str] = Field(None, description="模板类型名称")
    language_name: Optional[str] = Field(None, description="语言名称")

    model_config = ConfigDict(from_attributes=True)


class PromptTemplatePagination(BaseModel):
    """提示词模板分页信息"""

    page: int
    page_size: int
    total: int
    total_pages: int


class PromptTemplateListResponse(BaseModel):
    """提示词模板列表响应模型"""

    items: List[PromptTemplateInfo]
    pagination: PromptTemplatePagination
