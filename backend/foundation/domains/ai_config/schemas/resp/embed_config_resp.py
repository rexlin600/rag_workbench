from datetime import datetime

from sqlmodel import Field

from foundation.domains.ai_config.schemas.dto.embed_config_dto import EmbeddingModelBase


class EmbeddingModelRead(EmbeddingModelBase):
    """读取嵌入模型的响应模型"""

    id: int = Field(description="物理主键")
    created_at: datetime = Field(description="创建时间")
    updated_at: datetime = Field(description="更新时间")
