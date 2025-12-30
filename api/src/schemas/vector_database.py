"""
向量数据库 Schema (DTO)
用于 API 请求和响应的数据模型
"""

from datetime import datetime
from typing import Any, Dict, List, Optional

from sqlmodel import Field, SQLModel


class VectorDatabaseBase(SQLModel):
    """向量数据库基础模型（用于创建和更新）"""

    provider: str = Field(max_length=64, description="供应商标识")
    provider_display_name: str = Field(max_length=128, description="供应商显示名称")
    vector_db_name: str = Field(
        max_length=50, description="数据库标识名 (如 Chroma, Milvus)"
    )
    vector_db_display_name: str = Field(max_length=100, description="展示名称")
    description: Optional[str] = Field(default=None, description="数据库描述信息")
    is_local: bool = Field(
        default=True, description="是否为本地数据库: 0-否, 1-是"
    )
    parameters: List[Dict[str, Any]] = Field(
        default_factory=list,
        description="配置参数元数据，包含widget, type, options等，用于动态渲染UI",
    )
    enable: bool = Field(
        default=True, description="数据库是否启用: 0-禁用, 1-启用"
    )


class VectorDatabaseCreate(VectorDatabaseBase):
    """创建向量数据库的请求模型"""

    pass


class VectorDatabaseUpdate(SQLModel):
    """更新向量数据库的请求模型"""

    provider: Optional[str] = Field(default=None, max_length=64, description="供应商标识")
    provider_display_name: Optional[str] = Field(default=None, max_length=128, description="供应商显示名称")
    vector_db_name: Optional[str] = Field(default=None, max_length=50, description="数据库标识名 (如 Chroma, Milvus)")
    vector_db_display_name: Optional[str] = Field(default=None, max_length=100, description="展示名称")
    description: Optional[str] = Field(default=None, description="数据库描述信息")
    is_local: Optional[bool] = Field(default=None, description="是否为本地数据库: 0-否, 1-是")
    parameters: Optional[List[Dict[str, Any]]] = Field(default=None, description="配置参数元数据，包含widget, type, options等，用于动态渲染UI")
    enable: Optional[bool] = Field(default=None, description="数据库是否启用: 0-禁用, 1-启用")


class VectorDatabaseRead(VectorDatabaseBase):
    """读取向量数据库的响应模型"""

    id: int = Field(description="物理主键")
    created_at: datetime = Field(description="创建时间")
    updated_at: datetime = Field(description="更新时间")
