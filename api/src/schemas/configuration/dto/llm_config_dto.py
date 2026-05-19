from typing import Any, Dict, List, Optional

from sqlmodel import Field, SQLModel


class LLMConfigBase(SQLModel):
    """LLM配置基础模型（用于创建和更新）"""

    provider: str = Field(max_length=64, description="供应商标识")
    provider_display_name: str = Field(max_length=128, description="供应商显示名称")
    model_name: str = Field(max_length=100, description="模型技术名称 (如 gpt-4, qwen-max)")
    model_display_name: str = Field(max_length=150, description="模型显示名称")
    model_type: str = Field(default="chat", max_length=32, description="模型类型: chat-对话, completion-补全, image-图像")
    description: Optional[str] = Field(default=None, description="模型描述信息")
    base_url: Optional[str] = Field(default=None, max_length=512, description="API 基础地址")
    api_version: Optional[str] = Field(default=None, max_length=64, description="API 版本")
    region: Optional[str] = Field(default=None, max_length=64, description="区域/机房")
    auth_type: str = Field(default="bearer", max_length=32, description="认证方式: bearer-Bearer Token, api_key-API Key, oauth-OAuth2")
    max_input_tokens: Optional[int] = Field(default=None, description="最大输入 tokens 限制")
    max_output_tokens: Optional[int] = Field(default=None, description="最大输出 tokens 限制")
    context_window: Optional[int] = Field(default=None, description="上下文窗口大小 (对话总tokens)")
    support_vision: bool = Field(default=False, description="是否支持视觉能力")
    support_function: bool = Field(default=False, description="是否支持Function Calling")
    support_stream: bool = Field(default=True, description="是否支持流式输出")
    parameters: List[Dict[str, Any]] = Field(default_factory=list, description="模型参数元数据 (temperature, top_p等)")
    is_enabled: bool = Field(default=True, description="模型是否启用")
