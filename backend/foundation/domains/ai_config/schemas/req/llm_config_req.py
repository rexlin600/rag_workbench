from typing import Any, Dict, Optional

from pydantic import field_validator, model_validator
from sqlmodel import Field, SQLModel
from typing_extensions import Self

from foundation.domains.ai_config.schemas.dto.llm_config_dto import LLMConfigBase


class LLMConfigCreate(LLMConfigBase):
    """创建LLM配置的请求模型"""

    @model_validator(mode="after")
    def api_key_env_required(self) -> Self:
        """field_validator 在字段缺失（请求体未包含该 key）时不触发；
        model_validator(after) 在完整模型组装后运行，能捕获 None 默认值。"""
        v = self.api_key_env
        if not v or not v.strip():
            raise ValueError(
                "api_key_env 不能为空：运行时通过该环境变量名解析 API 凭证，缺失将导致所有调用失败"
            )
        self.api_key_env = v.strip()
        return self


class LLMConfigUpdate(SQLModel):
    """更新LLM配置的请求模型"""

    @field_validator("api_key_env")
    @classmethod
    def api_key_env_not_blank(cls, v: Optional[str]) -> Optional[str]:
        """PATCH 语义下 None 表示不修改该字段；若显式传入则不允许为空字符串。"""
        if v is not None and not v.strip():
            raise ValueError(
                "api_key_env 不能为空字符串：若不需要更新该字段请省略，若指定则必须为有效的环境变量名"
            )
        return v.strip() if v is not None else None

    provider: Optional[str] = Field(default=None, max_length=64, description="供应商标识")
    provider_display_name: Optional[str] = Field(default=None, max_length=128, description="供应商显示名称")
    model_name: Optional[str] = Field(default=None, max_length=100, description="模型技术名称")
    model_display_name: Optional[str] = Field(default=None, max_length=150, description="模型显示名称")
    model_type: Optional[str] = Field(default=None, max_length=32, description="模型类型")
    description: Optional[str] = Field(default=None, description="模型描述信息")
    base_url: Optional[str] = Field(default=None, max_length=512, description="API 基础地址")
    api_key_env: Optional[str] = Field(default=None, max_length=64, description="API Key 环境变量名")
    api_version: Optional[str] = Field(default=None, max_length=64, description="API 版本")
    region: Optional[str] = Field(default=None, max_length=64, description="区域/机房")
    auth_type: Optional[str] = Field(default=None, max_length=32, description="认证方式")
    supports_reasoning: Optional[bool] = Field(default=None, description="是否支持思考过程")
    supports_streaming: Optional[bool] = Field(default=None, description="是否支持流式输出")
    supports_vision: Optional[bool] = Field(default=None, description="是否支持视觉能力")
    supports_function: Optional[bool] = Field(default=None, description="是否支持 Function Calling")
    context_window: Optional[int] = Field(default=None, description="上下文窗口大小")
    max_input_tokens: Optional[int] = Field(default=None, description="最大输入 tokens")
    max_output_tokens: Optional[int] = Field(default=None, description="最大输出 tokens")
    default_parameters: Optional[Dict[str, Any]] = Field(default=None, description="OpenAI 标准参数")
    provider_extra: Optional[Dict[str, Any]] = Field(default=None, description="厂商私有 body 字段")
    extra_headers: Optional[Dict[str, str]] = Field(default=None, description="厂商私有 HTTP 请求头")
    is_enabled: Optional[bool] = Field(default=None, description="模型是否启用")


class LLMConfigTestRequest(SQLModel):
    """测试 LLM 配置连通性的请求模型"""

    prompt: Optional[str] = Field(default=None, description="自定义测试 prompt，默认 'Hello, please reply OK'")
    timeout: Optional[int] = Field(default=10, description="超时秒数，默认 10s")


class LLMConfigTestResponse(SQLModel):
    """测试 LLM 配置连通性的响应模型"""

    ok: bool = Field(description="是否成功连接")
    latency_ms: Optional[int] = Field(default=None, description="LLM 响应耗时（毫秒）")
    sample_response: Optional[str] = Field(default=None, description="LLM 返回的样本回答（截断 200 字）")
    error: Optional[str] = Field(default=None, description="错误信息（已脱敏 API Key / Bearer Token）")
