from typing import Any

from sqlmodel import Field, SQLModel

from foundation.domains.ai_config.schemas.dto.rerank_config_dto import RerankConfigBase


class RerankConfigCreate(RerankConfigBase):
    """创建 Rerank 模型的请求模型"""

    credential_id: int | None = Field(
        default=None,
        description="绑定凭据 ID（ai_credentials.id；需鉴权厂商必选，本地/免鉴权可空）",
    )


class RerankConfigUpdate(SQLModel):
    """更新 Rerank 模型的请求模型"""

    provider_display_name: str | None = Field(default=None, max_length=128)
    model_display_name: str | None = Field(default=None, max_length=256)
    description: str | None = None
    is_local: bool | None = None
    base_url: str | None = Field(default=None, max_length=512)
    auth_type: str | None = Field(default=None, max_length=32)
    parameters: Any | None = None
    is_enabled: bool | None = None
    credential_id: int | None = Field(
        default=None,
        description="绑定凭据 ID（ai_credentials.id；None=保持/未绑定）",
    )
