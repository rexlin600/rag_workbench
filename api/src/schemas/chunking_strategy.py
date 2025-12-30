"""
分块策略 Schema (DTO)
用于 API 请求和响应的数据模型
"""

from datetime import datetime
from typing import Any, Dict, List, Optional

from sqlmodel import Field, SQLModel


class ChunkingStrategyBase(SQLModel):
    """分块策略基础模型（用于创建和更新）"""

    strategy_code: str = Field(
        max_length=50, description="业务主键", index=True, unique=True
    )
    category: Optional[str] = Field(default=None, max_length=50, description="策略分类")
    display_name: str = Field(max_length=100, description="显示名称")
    icon: Optional[str] = Field(default=None, max_length=10, description="图标")
    description: Optional[str] = Field(default=None, description="描述")
    use_cases: Optional[List[str]] = Field(default=None, description="使用场景列表")
    class_path: Optional[str] = Field(
        default=None, max_length=255, description="类路径（底层实现类）"
    )
    parameters: Optional[List[Dict[str, Any]]] = Field(
        default=None,
        description="统一参数定义列表（包含 name, label, type, widget, default, options, children 等）",
    )
    is_enable: bool = Field(default=True, description="是否启用")


class ChunkingStrategyCreate(ChunkingStrategyBase):
    """创建分块策略的请求模型"""

    pass


class ChunkingStrategyUpdate(SQLModel):
    """更新分块策略的请求模型"""

    category: Optional[str] = Field(default=None, max_length=50, description="策略分类")
    display_name: Optional[str] = Field(default=None, max_length=100, description="显示名称")
    icon: Optional[str] = Field(default=None, max_length=10, description="图标")
    description: Optional[str] = Field(default=None, description="描述")
    use_cases: Optional[List[str]] = Field(default=None, description="使用场景列表")
    class_path: Optional[str] = Field(default=None, max_length=255, description="类路径（底层实现类）")
    parameters: Optional[List[Dict[str, Any]]] = Field(default=None, description="统一参数定义列表（包含 name, label, type, widget, default, options, children 等）")
    is_enable: Optional[bool] = Field(default=None, description="是否启用")


class ChunkingStrategyRead(ChunkingStrategyBase):
    """读取分块策略的响应模型"""

    id: int = Field(description="物理主键")
    created_at: datetime = Field(description="创建时间")
    updated_at: datetime = Field(description="更新时间")

