"""
LLM配置 ORM 模型
对应数据库表: llm_config
"""

from datetime import datetime
from typing import Any, Dict, Optional

from sqlalchemy import Boolean, Integer, UniqueConstraint
from sqlalchemy import TIMESTAMP, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlmodel import Column, Field, SQLModel, Text


class LLMConfigBase(SQLModel):
    """LLM配置基础模型（用于 ORM 继承）"""

    # ── identity ────────────────────────────────────────────────────────────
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

    # ── connection ──────────────────────────────────────────────────────────
    base_url: Optional[str] = Field(
        default=None,
        max_length=512,
        description="API 基础地址 (OpenAI 兼容端点，如 https://dashscope.aliyuncs.com/compatible-mode/v1)",
    )
    api_key_env: Optional[str] = Field(
        default=None,
        max_length=64,
        description="API Key 环境变量名 (如 DEEPSEEK_API_KEY)",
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

    # ── capability ──────────────────────────────────────────────────────────
    supports_reasoning: bool = Field(default=False, description="是否支持思考过程 (reasoning_content)")
    supports_streaming: bool = Field(default=True, description="是否支持流式输出")
    supports_vision: bool = Field(default=False, description="是否支持视觉能力")
    supports_function: bool = Field(default=False, description="是否支持 Function Calling")
    context_window: Optional[int] = Field(default=None, description="上下文窗口大小 (对话总tokens)")
    max_input_tokens: Optional[int] = Field(default=None, description="最大输入 tokens 限制")
    max_output_tokens: Optional[int] = Field(default=None, description="最大输出 tokens 限制")

    # ── parameters ──────────────────────────────────────────────────────────
    default_parameters: Dict[str, Any] = Field(
        default_factory=dict,
        sa_column=Column(JSONB, nullable=False, server_default="{}"),
        description="OpenAI 标准参数 (temperature/top_p/max_tokens/seed/reasoning_effort 等)",
    )
    provider_extra: Dict[str, Any] = Field(
        default_factory=dict,
        sa_column=Column(JSONB, nullable=False, server_default="{}"),
        description="厂商私有 body 字段 (enable_thinking/thinking_budget/thinking dict 等) → 透传到 extra_body",
    )
    extra_headers: Optional[Dict[str, str]] = Field(
        default=None,
        sa_column=Column(JSONB, nullable=True),
        description="厂商私有 HTTP 请求头（兜底用，目前 5 家不需要）→ 透传到 default_headers",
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
        sa_column=Column(Boolean, nullable=False, default=False),
        description="删除标记: 0-未删除, 1-已删除",
    )

    __table_args__ = (
        UniqueConstraint("provider", "model_name", name="uk_provider_model"),
    )
