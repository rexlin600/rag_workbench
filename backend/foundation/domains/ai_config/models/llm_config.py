"""
LLM配置 ORM 模型
对应数据库表: llm_config
"""

from datetime import datetime
from typing import Any, Dict, Optional

from sqlalchemy import TIMESTAMP, Boolean, Integer, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlmodel import Column, Field, SQLModel, Text


class LLMConfigBase(SQLModel):
    """LLM配置基础模型"""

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
        default=None,
        max_length=512,
        description="API 基础地址 (留空=目录 endpoint 默认，填值=覆盖)",
    )
    api_key_env: Optional[str] = Field(
        default=None,
        max_length=64,
        description="API Key 环境变量名 (如 DEEPSEEK_API_KEY)；M2 迁移后由 api_key_cipher 替代",
    )
    api_key_cipher: Optional[str] = Field(
        default=None,
        sa_column=Column(Text),
        description="API Key 密文（AES-256-GCM；M2b 由环境变量回填）",
    )
    model_key: Optional[str] = Field(
        default=None,
        max_length=256,
        index=True,
        description="目录引用键 provider/model（可空=自定义端点）",
    )
    protocol: Optional[str] = Field(
        default=None,
        max_length=32,
        description="接入协议（可空=由目录推导）",
    )
    credential_id: Optional[int] = Field(
        default=None,
        index=True,
        description="绑定凭据 ID（cfg_credential.id；可空）",
    )
    api_version: Optional[str] = Field(
        default=None, max_length=64, description="API 版本 (部分厂商需要)"
    )
    region: Optional[str] = Field(
        default=None, max_length=64, description="区域/机房"
    )
    auth_type: str = Field(
        default="bearer",
        max_length=32,
        description="认证方式: bearer-Bearer Token, api_key-API Key, oauth-OAuth2",
    )

    supports_reasoning: bool = Field(default=False, description="是否支持思考过程")
    supports_streaming: bool = Field(default=True, description="是否支持流式输出")
    supports_vision: bool = Field(default=False, description="是否支持视觉能力")
    supports_function: bool = Field(default=False, description="是否支持 Function Calling")
    context_window: Optional[int] = Field(default=None, description="上下文窗口大小")
    max_input_tokens: Optional[int] = Field(default=None, description="最大输入 tokens 限制")
    max_output_tokens: Optional[int] = Field(default=None, description="最大输出 tokens 限制")
    tokenizer_path: Optional[str] = Field(
        default=None,
        max_length=256,
        description="Token 计数所用 tokenizer：tiktoken 编码名（如 cl100k_base）"
                    "或 HuggingFace 模型路径；为空时退化为 cl100k_base",
    )

    default_parameters: Dict[str, Any] = Field(
        default_factory=dict,
        sa_column=Column(JSONB, nullable=False, server_default="{}"),
        description="OpenAI 标准参数",
    )
    provider_extra: Dict[str, Any] = Field(
        default_factory=dict,
        sa_column=Column(JSONB, nullable=False, server_default="{}"),
        description="厂商私有 body 字段 -> 透传到 extra_body",
    )
    extra_headers: Optional[Dict[str, str]] = Field(
        default=None,
        sa_column=Column(JSONB, nullable=True),
        description="厂商私有 HTTP 请求头 -> 透传到 default_headers",
    )

    is_enabled: bool = Field(default=True, description="模型是否启用")
    sort_order: int = Field(default=0, sa_column=Column(Integer, nullable=False, server_default="0"), description="排列顺序（越小越靠前）")


class LLMConfig(LLMConfigBase, table=True):
    """LLM配置表模型"""

    __tablename__ = "cfg_llm_config"
    __table_args__ = (
        UniqueConstraint("provider", "model_name", name="uk_cfg_llm_config_provider_model"),
    )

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
        description="删除标记",
    )
