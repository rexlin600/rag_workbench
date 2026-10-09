from typing import Any, Optional

from sqlmodel import Field, SQLModel

from foundation.domains.ai_config.schemas.dto.rerank_config_dto import RerankConfigBase


class RerankConfigCreate(RerankConfigBase):
    """创建 Rerank 模型的请求模型"""

    pass


class RerankConfigUpdate(SQLModel):
    """更新 Rerank 模型的请求模型"""

    provider_display_name: Optional[str] = Field(default=None, max_length=128)
    model_display_name: Optional[str] = Field(default=None, max_length=256)
    description: Optional[str] = None
    is_local: Optional[bool] = None
    base_url: Optional[str] = Field(default=None, max_length=512)
    auth_type: Optional[str] = Field(default=None, max_length=32)
    parameters: Optional[Any] = None
    is_enabled: Optional[bool] = None
