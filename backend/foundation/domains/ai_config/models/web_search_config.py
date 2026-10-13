"""
WebSearch 配置 ORM 模型
对应数据库表: cfg_web_search_config
"""
from datetime import datetime
from typing import Any, Dict, Optional

from sqlalchemy import TIMESTAMP, BigInteger, Boolean, UniqueConstraint, func
from sqlmodel import JSON, Column, Field, SQLModel, Text


class WebSearchConfigBase(SQLModel):
    """WebSearch 配置基础模型"""

    provider: str = Field(max_length=64, description="供应商标识 (Tavily/SerpAPI/Bing)", index=True)
    provider_display_name: str = Field(max_length=128, description="供应商显示名称")
    config_name: str = Field(max_length=256, description="用户自定义配置名称")
    api_key_env: str = Field(max_length=128, description="API Key 环境变量名（不存密钥本身）；M2 迁移后由凭据绑定替代")
    credential_id: Optional[int] = Field(
        default=None, index=True, description="绑定凭据 ID（cfg_credential.id；可空）"
    )
    api_key_cipher: Optional[str] = Field(
        default=None, sa_column=Column(Text), description="API Key 密文（AES-256-GCM，回退用）"
    )
    base_url: Optional[str] = Field(default=None, max_length=512, description="自定义端点")
    parameters: Dict[str, Any] = Field(default_factory=dict, sa_column=Column(JSON), description="供应商专属参数")
    is_enabled: bool = Field(default=True, description="是否启用")
    description: Optional[str] = Field(default=None, sa_column=Column(Text), description="备注")


class WebSearchConfig(WebSearchConfigBase, table=True):
    """WebSearch 配置表模型"""

    __tablename__ = "cfg_web_search_config"
    __table_args__ = (
        UniqueConstraint("provider", "config_name", name="uk_cfg_web_search_config_provider_name"),
    )

    id: Optional[int] = Field(
        default=None,
        sa_column=Column(BigInteger, primary_key=True, autoincrement=True),
        description="自增主键",
    )
    created_at: Optional[datetime] = Field(
        default=None,
        sa_column=Column(TIMESTAMP, server_default=func.current_timestamp(), nullable=False),
    )
    updated_at: Optional[datetime] = Field(
        default=None,
        sa_column=Column(
            TIMESTAMP,
            server_default=func.current_timestamp(),
            onupdate=func.current_timestamp(),
            nullable=False,
        ),
    )
    deleted_flag: bool = Field(
        default=False,
        sa_column=Column(Boolean, nullable=False, default=False),
    )
