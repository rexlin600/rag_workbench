from typing import Any

from sqlmodel import Field, SQLModel

from foundation.domains.ai_config.schemas.dto.llm_config_dto import LLMConfigBase


class LLMConfigCreate(LLMConfigBase):
    """创建LLM配置的请求模型"""

    credential_id: int | None = Field(
        default=None,
        description="绑定凭据 ID（ai_credentials.id；需鉴权厂商必选，本地/免鉴权可空）",
    )


class LLMConfigUpdate(SQLModel):
    """更新LLM配置的请求模型"""

    provider: str | None = Field(default=None, max_length=64, description="供应商标识")
    provider_display_name: str | None = Field(default=None, max_length=128, description="供应商显示名称")
    model_name: str | None = Field(default=None, max_length=100, description="模型技术名称")
    model_display_name: str | None = Field(default=None, max_length=150, description="模型显示名称")
    model_type: str | None = Field(default=None, max_length=32, description="模型类型")
    description: str | None = Field(default=None, description="模型描述信息")
    base_url: str | None = Field(default=None, max_length=512, description="API 基础地址")
    api_version: str | None = Field(default=None, max_length=64, description="API 版本")
    region: str | None = Field(default=None, max_length=64, description="区域/机房")
    auth_type: str | None = Field(default=None, max_length=32, description="认证方式")
    supports_reasoning: bool | None = Field(default=None, description="是否支持思考过程")
    supports_streaming: bool | None = Field(default=None, description="是否支持流式输出")
    supports_vision: bool | None = Field(default=None, description="是否支持视觉能力")
    supports_function: bool | None = Field(default=None, description="是否支持 Function Calling")
    context_window: int | None = Field(default=None, description="上下文窗口大小")
    max_input_tokens: int | None = Field(default=None, description="最大输入 tokens")
    max_output_tokens: int | None = Field(default=None, description="最大输出 tokens")
    default_parameters: dict[str, Any] | None = Field(default=None, description="OpenAI 标准参数")
    provider_extra: dict[str, Any] | None = Field(default=None, description="厂商私有 body 字段")
    extra_headers: dict[str, str] | None = Field(default=None, description="厂商私有 HTTP 请求头")
    is_enabled: bool | None = Field(default=None, description="模型是否启用")
    credential_id: int | None = Field(
        default=None,
        description="绑定凭据 ID（ai_credentials.id；None=保持/未绑定）",
    )


class LLMConfigTestRequest(SQLModel):
    """测试 LLM 配置连通性的请求模型"""

    prompt: str | None = Field(default=None, description="自定义测试 prompt，默认 'Hello, please reply OK'")
    timeout: int | None = Field(default=10, description="超时秒数，默认 10s")


class LLMConfigTestResponse(SQLModel):
    """测试 LLM 配置连通性的响应模型"""

    ok: bool = Field(description="是否成功连接")
    latency_ms: int | None = Field(default=None, description="LLM 响应耗时（毫秒）")
    sample_response: str | None = Field(default=None, description="LLM 返回的样本回答（截断 200 字）")
    error: str | None = Field(default=None, description="错误信息（已脱敏 API Key / Bearer Token）")
