from typing import Any

from sqlmodel import Field, SQLModel

from foundation.domains.pipeline.schemas.dto.load_strategy_dto import DocumentLoaderBase


class DocumentLoaderCreate(DocumentLoaderBase):
    """创建文档加载器的请求模型"""



class DocumentLoaderUpdate(SQLModel):
    """更新文档加载器的请求模型"""

    display_name: str | None = Field(default=None, max_length=100)
    description: str | None = Field(default=None, max_length=255)
    class_path: str | None = Field(default=None, max_length=255)
    is_enable: bool | None = None
    parameters: list[dict[str, Any]] | None = None
