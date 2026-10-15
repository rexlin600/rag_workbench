
from sqlmodel import Field, SQLModel

from foundation.domains.ai_config.schemas.dto.embed_config_dto import EmbeddingModelBase


class EmbeddingModelCreate(EmbeddingModelBase):
    """创建嵌入模型的请求模型"""

    credential_id: int | None = Field(
        default=None,
        description="绑定凭据 ID（ai_credentials.id；需鉴权厂商必选，本地/免鉴权可空）",
    )


class EmbeddingModelUpdate(SQLModel):
    """更新嵌入模型的请求模型"""

    provider: str | None = Field(default=None, max_length=64)
    provider_display_name: str | None = Field(default=None, max_length=128)
    model_name: str | None = Field(default=None, max_length=128)
    model_display_name: str | None = Field(default=None, max_length=256)
    is_local: bool | None = None
    description: str | None = None
    dimensions: list[int] | None = None
    max_input_length: int | None = None
    tokenizer_path: str | None = Field(default=None, max_length=512)
    is_enabled: bool | None = None
    credential_id: int | None = Field(
        default=None,
        description="绑定凭据 ID（ai_credentials.id；None=保持/未绑定）",
    )
