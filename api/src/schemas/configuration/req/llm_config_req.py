from typing import Any, Dict, List, Optional

from sqlmodel import Field, SQLModel

from src.schemas.configuration.dto.llm_config_dto import LLMConfigBase


class LLMConfigCreate(LLMConfigBase):
    """创建LLM配置的请求模型"""

    pass


class LLMConfigUpdate(SQLModel):
    """更新LLM配置的请求模型"""

    provider: Optional[str] = Field(default=None, max_length=64, description="供应商标识")
    provider_display_name: Optional[str] = Field(default=None, max_length=128, description="供应商显示名称")
    model_name: Optional[str] = Field(default=None, max_length=100, description="模型技术名称")
    model_display_name: Optional[str] = Field(default=None, max_length=150, description="模型显示名称")
    model_type: Optional[str] = Field(default=None, max_length=32, description="模型类型")
    description: Optional[str] = Field(default=None, description="模型描述信息")
    base_url: Optional[str] = Field(default=None, max_length=512, description="API 基础地址")
    api_version: Optional[str] = Field(default=None, max_length=64, description="API 版本")
    region: Optional[str] = Field(default=None, max_length=64, description="区域/机房")
    auth_type: Optional[str] = Field(default=None, max_length=32, description="认证方式")
    max_input_tokens: Optional[int] = Field(default=None, description="最大输入 tokens 限制")
    max_output_tokens: Optional[int] = Field(default=None, description="最大输出 tokens 限制")
    context_window: Optional[int] = Field(default=None, description="上下文窗口大小")
    support_vision: Optional[bool] = Field(default=None, description="是否支持视觉能力")
    support_function: Optional[bool] = Field(default=None, description="是否支持Function Calling")
    support_stream: Optional[bool] = Field(default=None, description="是否支持流式输出")
    parameters: Optional[List[Dict[str, Any]]] = Field(default=None, description="模型参数元数据")
    is_enabled: Optional[bool] = Field(default=None, description="模型是否启用")
