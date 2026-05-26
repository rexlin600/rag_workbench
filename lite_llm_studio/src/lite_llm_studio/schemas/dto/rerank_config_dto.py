from typing import Any, Optional

from sqlmodel import Field, SQLModel


class RerankConfigBase(SQLModel):
    """Rerank 模型基础模型"""

    provider: str = Field(max_length=64, description="供应商标识")
    provider_display_name: str = Field(max_length=128, description="供应商显示名称")
    model_name: str = Field(max_length=128, description="模型技术名称")
    model_display_name: str = Field(max_length=256, description="模型显示名称")
    description: Optional[str] = Field(default=None, description="模型描述信息")
    is_local: bool = Field(default=False, description="是否本地模型")
    base_url: Optional[str] = Field(default=None, max_length=512, description="API地址")
    auth_type: str = Field(default="bearer", max_length=32, description="认证方式")
    parameters: Any = Field(default={}, description="模型参数元数据")
    is_enabled: bool = Field(default=True, description="是否启用")
