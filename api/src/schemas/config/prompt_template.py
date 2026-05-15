"""
提示词模板 Schema 定义
用于 API 请求和响应的数据验证
"""

from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field, ConfigDict
from datetime import datetime


# ==================== 常量定义 ====================
TEMPLATE_TYPE_CHOICES = {
    1: "RAG查询",
    2: "查询重写",
    3: "HyDE",
    4: "重排序",
    5: "内容摘要",
    6: "查询扩展",
    7: "查询分解",
    8: "编程问答",
    9: "文本翻译",
    10: "答案精炼",
    11: "格式转换"
}

LANGUAGE_CHOICES = {
    1: "中文",
    2: "英文",
    3: "多语言"
}


# ==================== 基础模型 ====================
class PromptTemplateBase(BaseModel):
    """提示词模板基础模型"""
    template_code: str = Field(
        ...,
        min_length=1,
        max_length=64,
        description="模板标识码 (如 rag_default, hyde_v1)"
    )
    template_name: str = Field(
        ...,
        min_length=1,
        max_length=100,
        description="模板名称"
    )
    template_type: int = Field(
        ...,
        ge=1,
        le=11,
        description="模板类型: 1-rag查询 2-查询重写 3-hyde 4-重排序 5-摘要 6-查询扩展 7-查询分解 8-问答 9-翻译 10-答案精炼 11-格式转换"
    )
    language: int = Field(
        default=1,
        ge=1,
        le=3,
        description="语言: 1-中文 2-英文 3-多语言"
    )
    version: str = Field(
        default="v1.0",
        max_length=32,
        description="模板版本号"
    )
    system_prompt: Optional[str] = Field(
        None,
        description="系统提示词 (System Prompt)"
    )
    user_prompt_template: str = Field(
        ...,
        min_length=1,
        description="用户提示词模板，支持占位符如 {context}, {query}"
    )
    variables: Dict[str, Any] = Field(
        default_factory=dict,
        description="模板变量定义，包含变量名、类型、默认值、描述等"
    )
    example_input: Optional[Dict[str, Any]] = Field(
        None,
        description="示例输入数据，用于预览效果"
    )
    example_output: Optional[str] = Field(
        None,
        description="示例输出结果"
    )
    is_default: bool = Field(
        default=False,
        description="是否为默认模板"
    )
    description: Optional[str] = Field(
        None,
        description="模板描述说明"
    )


# ==================== 请求模型 ====================
class PromptTemplateCreate(PromptTemplateBase):
    """创建提示词模板请求模型"""
    pass


class PromptTemplateUpdate(BaseModel):
    """更新提示词模板请求模型"""
    template_name: Optional[str] = Field(None, min_length=1, max_length=100, description="模板名称")
    template_type: Optional[int] = Field(None, ge=1, le=11, description="模板类型")
    language: Optional[int] = Field(None, ge=1, le=3, description="语言")
    version: Optional[str] = Field(None, max_length=32, description="模板版本号")
    system_prompt: Optional[str] = Field(None, description="系统提示词")
    user_prompt_template: Optional[str] = Field(None, min_length=1, description="用户提示词模板")
    variables: Optional[Dict[str, Any]] = Field(None, description="模板变量定义")
    example_input: Optional[Dict[str, Any]] = Field(None, description="示例输入数据")
    example_output: Optional[str] = Field(None, description="示例输出结果")
    is_default: Optional[bool] = Field(None, description="是否为默认模板")
    description: Optional[str] = Field(None, description="模板描述说明")


class PromptTemplateQuery(BaseModel):
    """提示词模板查询参数模型"""
    template_code: Optional[str] = Field(None, description="模板标识码（模糊查询）")
    template_name: Optional[str] = Field(None, description="模板名称（模糊查询）")
    template_type: Optional[int] = Field(None, ge=1, le=11, description="模板类型")
    language: Optional[int] = Field(None, ge=1, le=3, description="语言")
    is_enabled: Optional[bool] = Field(None, description="是否启用")
    is_system: Optional[bool] = Field(None, description="是否为系统模板")
    sort_by: Optional[str] = Field(None, description="排序字段（如 template_type）")
    sort_order: Optional[str] = Field("asc", pattern="^(asc|desc)$", description="排序方向")


# ==================== 响应模型 ====================
class PromptTemplateInfo(PromptTemplateBase):
    """提示词模板信息响应模型"""
    id: int = Field(..., description="模板ID")
    is_system: bool = Field(..., description="是否为系统模板")
    is_enabled: bool = Field(..., description="是否启用")
    created_at: datetime = Field(..., description="创建时间")
    updated_at: datetime = Field(..., description="更新时间")

    # 扩展字段
    template_type_name: Optional[str] = Field(None, description="模板类型名称")
    language_name: Optional[str] = Field(None, description="语言名称")

    model_config = ConfigDict(from_attributes=True)


class PromptTemplatePagination(BaseModel):
    """提示词模板分页信息"""
    page: int = Field(..., description="当前页码")
    page_size: int = Field(..., description="每页数量")
    total: int = Field(..., description="总记录数")
    total_pages: int = Field(..., description="总页数")


class PromptTemplateListResponse(BaseModel):
    """提示词模板列表响应模型"""
    items: List[PromptTemplateInfo] = Field(..., description="模板列表")
    pagination: PromptTemplatePagination = Field(..., description="分页信息")


# ==================== 启用/禁用请求模型 ====================
class PromptTemplateToggleRequest(BaseModel):
    """模板启用/禁用请求模型"""
    is_enabled: bool = Field(..., description="是否启用")


# ==================== 批量操作请求模型 ====================
class PromptTemplateBatchDeleteRequest(BaseModel):
    """批量删除模板请求模型"""
    ids: List[int] = Field(..., min_length=1, description="模板ID列表")


class PromptTemplateBatchToggleRequest(BaseModel):
    """批量启用/禁用模板请求模型"""
    ids: List[int] = Field(..., min_length=1, description="模板ID列表")
    is_enabled: bool = Field(..., description="是否启用")
