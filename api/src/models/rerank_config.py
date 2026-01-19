"""
Rerank 模型 ORM 模型
对应数据库表: rerank_config
"""

from datetime import datetime
from typing import Any, Dict, Optional

from sqlalchemy import TIMESTAMP, BigInteger, Integer, UniqueConstraint, func
from sqlmodel import JSON, Column, Field, SQLModel, Text


class RerankConfigBase(SQLModel):
    """Rerank 模型基础模型（用于 ORM 继承）"""

    provider: str = Field(max_length=64, description="供应商标识", index=True)
    provider_display_name: str = Field(max_length=128, description="供应商显示名称")
    model_name: str = Field(max_length=128, description="模型技术名称", index=True)
    model_display_name: str = Field(max_length=256, description="模型显示名称")
    description: Optional[str] = Field(default=None, sa_column=Column(Text), description="模型描述信息")
    is_local: bool = Field(default=False, description="是否本地模型: 0-云端, 1-本地")
    base_url: Optional[str] = Field(default=None, max_length=512, description="API地址 (云端为厂商地址，本地为服务地址)")
    auth_type: str = Field(default="bearer", max_length=32, description="认证方式: bearer, api_key, none")
    max_query_length: Optional[int] = Field(default=None, sa_column=Column(Integer), description="最大查询长度 (Tokens)")
    max_doc_length: Optional[int] = Field(default=None, sa_column=Column(Integer), description="单文档最大长度 (Tokens)")
    batch_size: Optional[int] = Field(default=10, sa_column=Column(Integer), description="默认批处理大小")
    default_top_n: Optional[int] = Field(default=10, sa_column=Column(Integer), description="默认返回 Top-N 结果数")
    score_range: Optional[Dict[str, Any]] = Field(
        sa_column=Column(JSON), description='分数范围 {"min": 0.0, "max": 1.0}'
    )
    parameters: Dict[str, Any] = Field(sa_column=Column(JSON), description="模型参数元数据")
    is_enabled: bool = Field(default=True, description="是否启用: 1-启用, 0-禁用")


class RerankConfig(RerankConfigBase, table=True):
    """Rerank 模型表模型（ORM 模型）"""

    __tablename__ = "rerank_config"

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

    __table_args__ = (UniqueConstraint("provider", "model_name", name="uk_provider_model"),)
