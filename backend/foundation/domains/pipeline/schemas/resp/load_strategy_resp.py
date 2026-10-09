from datetime import datetime

from sqlmodel import Field

from foundation.domains.pipeline.schemas.dto.load_strategy_dto import DocumentLoaderBase


class DocumentLoaderRead(DocumentLoaderBase):
    """读取文档加载器的响应模型"""

    id: int = Field(description="物理主键")
    created_at: datetime = Field(description="创建时间")
    updated_at: datetime = Field(description="更新时间")
