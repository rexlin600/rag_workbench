from typing import List, Optional

from sqlmodel import Field, SQLModel

from foundation.domains.ai_config.schemas.dto.embed_config_dto import EmbeddingModelBase


class EmbeddingModelCreate(EmbeddingModelBase):
    """创建嵌入模型的请求模型"""

    pass


class EmbeddingModelUpdate(SQLModel):
    """更新嵌入模型的请求模型"""

    provider: Optional[str] = Field(default=None, max_length=64)
    provider_display_name: Optional[str] = Field(default=None, max_length=128)
    model_name: Optional[str] = Field(default=None, max_length=128)
    model_display_name: Optional[str] = Field(default=None, max_length=256)
    is_local: Optional[bool] = None
    description: Optional[str] = None
    dimensions: Optional[List[int]] = None
    max_input_length: Optional[int] = None
    tokenizer_path: Optional[str] = Field(default=None, max_length=512)
    is_enabled: Optional[bool] = None
