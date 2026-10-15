from typing import Any

from sqlmodel import Field, SQLModel

from foundation.domains.ai_config.schemas.dto.vector_store_dto import VectorDatabaseBase


class VectorDatabaseCreate(VectorDatabaseBase):
    """创建向量数据库的请求模型"""

    credential_id: int | None = Field(
        default=None,
        description="绑定凭据 ID（ai_credentials.id；本地/免鉴权可空）",
    )


class VectorDatabaseUpdate(SQLModel):
    """更新向量数据库的请求模型"""

    provider: str | None = Field(default=None, max_length=64)
    provider_display_name: str | None = Field(default=None, max_length=128)
    vector_db_name: str | None = Field(default=None, max_length=50)
    vector_db_display_name: str | None = Field(default=None, max_length=100)
    description: str | None = None
    is_local: bool | None = None
    parameters: list[dict[str, Any]] | None = None
    enable: bool | None = None
    credential_id: int | None = Field(
        default=None,
        description="绑定凭据 ID（ai_credentials.id；None=保持/未绑定）",
    )
