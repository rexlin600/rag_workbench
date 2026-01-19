"""
Rerank 模型 Schema (DTO)
用于 API 请求和响应的数据模型
"""

from datetime import datetime
from typing import Any, Dict, Optional

from sqlmodel import Field, SQLModel


class RerankConfigBase(SQLModel):
    """Rerank 模型基础模型（用于创建和更新）"""

    provider: str = Field(max_length=64, description="供应商标识")
    provider_display_name: str = Field(max_length=128, description="供应商显示名称")
    model_name: str = Field(max_length=128, description="模型技术名称")
    model_display_name: str = Field(max_length=256, description="模型显示名称")
    description: Optional[str] = Field(default=None, description="模型描述信息")
    is_local: bool = Field(default=False, description="是否本地模型: 0-云端, 1-本地")
    base_url: Optional[str] = Field(default=None, max_length=512, description="API地址 (云端为厂商地址，本地为服务地址)")
    auth_type: str = Field(default="bearer", max_length=32, description="认证方式: bearer, api_key, none")
    max_query_length: Optional[int] = Field(default=None, description="最大查询长度 (Tokens)")
    max_doc_length: Optional[int] = Field(default=None, description="单文档最大长度 (Tokens)")
    batch_size: Optional[int] = Field(default=10, description="默认批处理大小")
    default_top_n: Optional[int] = Field(default=10, description="默认返回 Top-N 结果数")
    score_range: Optional[Dict[str, float]] = Field(default=None, description='分数范围 {"min": 0.0, "max": 1.0}')
    parameters: Any = Field(default={}, description="模型参数元数据")
    is_enabled: bool = Field(default=True, description="是否启用: 1-启用, 0-禁用")


class RerankConfigCreate(RerankConfigBase):
    """创建 Rerank 模型的请求模型"""

    pass


class RerankConfigUpdate(SQLModel):
    """更新 Rerank 模型的请求模型"""

    provider_display_name: Optional[str] = Field(default=None, max_length=128, description="供应商显示名称")
    model_display_name: Optional[str] = Field(default=None, max_length=256, description="模型显示名称")
    description: Optional[str] = Field(default=None, description="模型描述信息")
    is_local: Optional[bool] = Field(default=None, description="是否本地模型: 0-云端, 1-本地")
    base_url: Optional[str] = Field(default=None, max_length=512, description="API地址 (云端为厂商地址，本地为服务地址)")
    auth_type: Optional[str] = Field(default=None, max_length=32, description="认证方式: bearer, api_key, none")
    max_query_length: Optional[int] = Field(default=None, description="最大查询长度 (Tokens)")
    max_doc_length: Optional[int] = Field(default=None, description="单文档最大长度 (Tokens)")
    batch_size: Optional[int] = Field(default=None, description="默认批处理大小")
    default_top_n: Optional[int] = Field(default=None, description="默认返回 Top-N 结果数")
    score_range: Optional[Dict[str, float]] = Field(default=None, description='分数范围 {"min": 0.0, "max": 1.0}')
    parameters: Optional[Any] = Field(default=None, description="模型参数元数据")
    is_enabled: Optional[bool] = Field(default=None, description="是否启用: 1-启用, 0-禁用")


class RerankConfigRead(RerankConfigBase):
    """读取 Rerank 模型的响应模型"""

    id: int = Field(description="物理主键")
    created_at: datetime = Field(description="创建时间")
    updated_at: datetime = Field(description="更新时间")
