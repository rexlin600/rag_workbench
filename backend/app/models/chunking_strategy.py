"""
分块策略模型
对应数据库表: chunking_strategies
"""

from datetime import datetime
from typing import Optional, List, Dict, Any
from sqlmodel import SQLModel, Field, Column, JSON, Text
from sqlalchemy import BigInteger, TIMESTAMP, func


class ChunkingStrategyBase(SQLModel):
    """分块策略基础模型（用于创建和更新）"""

    strategy_code: str = Field(
        max_length=50, description="业务主键", index=True, unique=True
    )
    category: Optional[str] = Field(default=None, max_length=50, description="策略分类")
    display_name: str = Field(max_length=100, description="显示名称")
    icon: Optional[str] = Field(default=None, max_length=10, description="图标")
    description: Optional[str] = Field(
        default=None, sa_column=Column(Text), description="描述"
    )
    use_cases: Optional[List[str]] = Field(
        default=None, sa_column=Column(JSON), description="使用场景列表"
    )
    class_path: Optional[str] = Field(
        default=None, max_length=255, description="类路径（底层实现类）"
    )
    parameters: Optional[List[Dict[str, Any]]] = Field(
        default=None,
        sa_column=Column(JSON),
        description="统一参数定义列表（包含 name, label, type, widget, default, options, children 等）",
    )
    is_enable: bool = Field(default=True, description="是否启用")


class ChunkingStrategy(ChunkingStrategyBase, table=True):
    """分块策略表模型"""

    __tablename__ = "chunking_strategies"

    id: Optional[int] = Field(
        default=None,
        sa_column=Column(BigInteger, primary_key=True, autoincrement=True),
        description="物理主键",
    )
    created_at: Optional[datetime] = Field(
        default=None,
        sa_column=Column(
            TIMESTAMP, server_default=func.current_timestamp(), nullable=False
        ),
        description="创建时间",
    )
    updated_at: Optional[datetime] = Field(
        default=None,
        sa_column=Column(
            TIMESTAMP,
            server_default=func.current_timestamp(),
            onupdate=func.current_timestamp(),
            nullable=False,
        ),
        description="更新时间",
    )


class ChunkingStrategyCreate(ChunkingStrategyBase):
    """创建分块策略的请求模型"""

    pass


class ChunkingStrategyUpdate(SQLModel):
    """更新分块策略的请求模型"""

    category: Optional[str] = Field(default=None, max_length=50)
    display_name: Optional[str] = Field(default=None, max_length=100)
    icon: Optional[str] = Field(default=None, max_length=10)
    description: Optional[str] = None
    use_cases: Optional[List[str]] = None
    class_path: Optional[str] = Field(default=None, max_length=255)
    parameters: Optional[List[Dict[str, Any]]] = None
    is_enable: Optional[bool] = None


class ChunkingStrategyRead(ChunkingStrategyBase):
    """读取分块策略的响应模型"""

    id: int
    created_at: datetime
    updated_at: datetime
