"""
Rerank 配置 ORM 模型
对应数据库表: rerank_config
"""

from datetime import datetime
from typing import Any, Dict, Optional

from sqlalchemy import TIMESTAMP, BigInteger, Boolean, UniqueConstraint, func
from sqlmodel import JSON, Column, Field, SQLModel, Text


class RerankConfigBase(SQLModel):
    """Rerank 配置基础模型"""

    provider: str = Field(max_length=64, description="供应商标识", index=True)
    provider_display_name: str = Field(max_length=128, description="供应商显示名称")
    model_name: str = Field(max_length=128, description="模型技术名称", index=True)
    model_display_name: str = Field(max_length=256, description="模型显示名称")
    description: Optional[str] = Field(default=None, sa_column=Column(Text), description="模型描述信息")
    is_local: bool = Field(default=False, description="是否本地模型")
    base_url: Optional[str] = Field(default=None, max_length=512, description="API地址")
    api_key_env: Optional[str] = Field(default=None, max_length=64, description="API Key 环境变量名；M2 迁移后由 api_key_cipher 替代")
    api_key_cipher: Optional[str] = Field(
        default=None, sa_column=Column(Text), description="API Key 密文（AES-256-GCM）"
    )
    model_key: Optional[str] = Field(
        default=None, max_length=256, index=True, description="目录引用键 provider/model（可空）"
    )
    credential_id: Optional[int] = Field(
        default=None, index=True, description="绑定凭据 ID（cfg_credential.id；可空）"
    )
    auth_type: str = Field(default="bearer", max_length=32, description="认证方式")
    parameters: Dict[str, Any] = Field(sa_column=Column(JSON), description="模型参数元数据")
    is_enabled: bool = Field(default=True, description="是否启用")
    score_direction: str = Field(
        default="higher_better",
        max_length=20,
        description="分数方向: higher_better/lower_better",
    )
    score_min: Optional[float] = Field(default=0.0, description="分数最小值")
    score_max: Optional[float] = Field(default=1.0, description="分数最大值")
    tokenizer_path: Optional[str] = Field(
        default=None,
        max_length=256,
        description="Token 计数所用 tokenizer：tiktoken 编码名（如 cl100k_base）"
                    "或 HuggingFace 模型路径；为空时退化为 cl100k_base",
    )


class RerankConfig(RerankConfigBase, table=True):
    """Rerank 配置表模型"""

    __tablename__ = "cfg_rerank_config"
    __table_args__ = (
        UniqueConstraint("provider", "model_name", name="uk_cfg_rerank_config_provider_model"),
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
        description="删除标记",
    )
