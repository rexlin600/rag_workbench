"""
Rerank 模型 ORM 模型
对应数据库表: platform.rerank_config
"""

from datetime import datetime
from typing import Any, Dict, Optional

from sqlalchemy import TIMESTAMP, BigInteger, Boolean, UniqueConstraint, func
from sqlmodel import JSON, Column, Field, SQLModel, Text


class RerankConfigBase(SQLModel):
    """Rerank 模型基础模型（用于 ORM 继承）"""

    provider: str = Field(max_length=64, description="供应商标识", index=True)
    provider_display_name: str = Field(max_length=128, description="供应商显示名称")
    model_name: str = Field(max_length=128, description="模型技术名称", index=True)
    model_display_name: str = Field(max_length=256, description="模型显示名称")
    description: Optional[str] = Field(default=None, sa_column=Column(Text), description="模型描述信息")
    is_local: bool = Field(default=False, description="是否本地模型: 0-云端, 1-本地")
    base_url: Optional[str] = Field(default=None, max_length=512, description="API地址")
    auth_type: str = Field(default="bearer", max_length=32, description="认证方式: bearer, api_key, none")
    parameters: Dict[str, Any] = Field(sa_column=Column(JSON), description="模型参数元数据")
    is_enabled: bool = Field(default=True, description="是否启用: 1-启用, 0-禁用")
    score_direction: str = Field(
        default="higher_better",
        max_length=20,
        description="分数方向: higher_better(越大越好)/lower_better(越小越好)",
    )
    score_min: Optional[float] = Field(default=0.0, description="分数最小值（用于标准化）")
    score_max: Optional[float] = Field(default=1.0, description="分数最大值（用于标准化）")


class RerankConfig(RerankConfigBase, table=True):
    """Rerank 模型表模型（ORM 模型）"""

    __tablename__ = "rerank_config"
    __table_args__ = (
        UniqueConstraint("provider", "model_name", name="uk_provider_model"),
        {"schema": "platform"},
    )

    id: Optional[int] = Field(
        default=None,
        sa_column=Column(BigInteger, primary_key=True, autoincrement=True),
        description="自增主键",
    )
    created_at: Optional[datetime] = Field(
        default=None,
        sa_column=Column(TIMESTAMP, server_default=func.current_timestamp(), nullable=False),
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
    deleted_flag: bool = Field(
        default=False,
        sa_column=Column(Boolean, nullable=False, default=False),
        description="删除标记: 0-未删除, 1-已删除",
    )
