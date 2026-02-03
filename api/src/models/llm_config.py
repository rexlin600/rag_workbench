"""
LLM配置 ORM 模型
对应数据库表: llm_config
"""

from datetime import datetime
from typing import Any, Dict, List, Optional

from sqlalchemy import Integer, UniqueConstraint
from sqlalchemy import TIMESTAMP, func
from sqlalchemy.dialects.mysql import TINYINT
from sqlmodel import JSON, Column, Field, SQLModel, Text


class LLMConfigBase(SQLModel):
    """LLM配置基础模型（用于 ORM 继承）"""

    provider: str = Field(max_length=64, description="供应商标识", index=True)
    provider_display_name: str = Field(max_length=128, description="供应商显示名称")
    model_name: str = Field(
        max_length=100, description="模型技术名称 (如 gpt-4, qwen-max)", index=True
    )
    model_display_name: str = Field(max_length=150, description="模型显示名称")
    model_type: str = Field(
        default="chat",
        max_length=32,
        description="模型类型: chat-对话, completion-补全, image-图像",
    )
    description: Optional[str] = Field(
        default=None, sa_column=Column(Text), description="模型描述信息"
    )
    base_url: Optional[str] = Field(
        default=None, max_length=512, description="API 基础地址 (如 https://dashscope.aliyuncs.com/compatible-mode/v1)"
    )
    api_version: Optional[str] = Field(
        default=None, max_length=64, description="API 版本 (部分厂商需要)"
    )
    region: Optional[str] = Field(
        default=None, max_length=64, description="区域/机房 (如 cn-beijing, 部分云厂商需要)"
    )
    auth_type: str = Field(
        default="bearer",
        max_length=32,
        description="认证方式: bearer-Bearer Token, api_key-API Key, oauth-OAuth2",
    )
    max_input_tokens: Optional[int] = Field(default=None, description="最大输入 tokens 限制")
    max_output_tokens: Optional[int] = Field(default=None, description="最大输出 tokens 限制")
    context_window: Optional[int] = Field(default=None, description="上下文窗口大小 (对话总tokens)")
    support_vision: bool = Field(default=False, description="是否支持视觉能力")
    support_function: bool = Field(default=False, description="是否支持Function Calling")
    support_stream: bool = Field(default=True, description="是否支持流式输出")
    parameters: List[Dict[str, Any]] = Field(
        default_factory=list,
        sa_column=Column(JSON, nullable=False),
        description="模型参数元数据 (temperature, top_p等)",
    )
    is_enabled: bool = Field(default=True, description="模型是否启用")


class LLMConfig(LLMConfigBase, table=True):
    """LLM配置表模型（ORM 模型）"""

    __tablename__ = "llm_config"

    id: Optional[int] = Field(
        default=None,
        sa_column=Column(Integer, primary_key=True, autoincrement=True),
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
        sa_column=Column(TINYINT(1), nullable=False, default=0),
        description="删除标记: 0-未删除, 1-已删除",
    )

    __table_args__ = (
        UniqueConstraint("provider", "model_name", name="uk_provider_model"),
    )
