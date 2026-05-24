from typing import Any, Dict, Optional

from sqlmodel import Field, SQLModel


class LLMConfigBase(SQLModel):
    """LLM配置基础模型（用于创建和更新）"""

    # ── identity ────────────────────────────────────────────────────────────
    provider: str = Field(max_length=64, description="供应商标识")
    provider_display_name: str = Field(max_length=128, description="供应商显示名称")
    model_name: str = Field(max_length=100, description="模型技术名称 (如 gpt-4, qwen-max)")
    model_display_name: str = Field(max_length=150, description="模型显示名称")
    model_type: str = Field(default="chat", max_length=32, description="模型类型: chat/completion/image")
    description: Optional[str] = Field(default=None, description="模型描述信息")

    # ── connection ──────────────────────────────────────────────────────────
    base_url: Optional[str] = Field(default=None, max_length=512, description="OpenAI 兼容 API 基础地址")
    api_key_env: Optional[str] = Field(
        default=None, max_length=64, description="API Key 环境变量名 (如 DEEPSEEK_API_KEY)"
    )
    api_version: Optional[str] = Field(default=None, max_length=64, description="API 版本")
    region: Optional[str] = Field(default=None, max_length=64, description="区域/机房")
    auth_type: str = Field(
        default="bearer",
        max_length=32,
        description="认证方式: bearer/api_key/oauth",
    )

    # ── capability ──────────────────────────────────────────────────────────
    supports_reasoning: bool = Field(default=False, description="是否支持思考过程")
    supports_streaming: bool = Field(default=True, description="是否支持流式输出")
    supports_vision: bool = Field(default=False, description="是否支持视觉能力")
    supports_function: bool = Field(default=False, description="是否支持 Function Calling")
    context_window: Optional[int] = Field(default=None, description="上下文窗口大小")
    max_input_tokens: Optional[int] = Field(default=None, description="最大输入 tokens")
    max_output_tokens: Optional[int] = Field(default=None, description="最大输出 tokens")

    # ── parameters ──────────────────────────────────────────────────────────
    default_parameters: Dict[str, Any] = Field(
        default_factory=dict,
        description="OpenAI 标准参数 (temperature/top_p/max_tokens/seed/reasoning_effort 等)",
    )
    provider_extra: Dict[str, Any] = Field(
        default_factory=dict,
        description="厂商私有 body 字段 (透传到 extra_body)",
    )
    extra_headers: Optional[Dict[str, str]] = Field(
        default=None,
        description="厂商私有 HTTP 请求头（兜底）",
    )

    is_enabled: bool = Field(default=True, description="模型是否启用")
