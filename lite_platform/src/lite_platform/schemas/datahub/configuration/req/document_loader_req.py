from typing import Any, Dict, List, Optional

from sqlmodel import Field, SQLModel

from lite_platform.schemas.datahub.configuration.dto.document_loader_dto import DocumentLoaderBase


class DocumentLoaderCreate(DocumentLoaderBase):
    """创建文档加载器的请求模型"""

    pass


class DocumentLoaderUpdate(SQLModel):
    """更新文档加载器的请求模型"""

    display_name: Optional[str] = Field(default=None, max_length=100)
    description: Optional[str] = Field(default=None, max_length=255)
    class_path: Optional[str] = Field(default=None, max_length=255)
    is_enable: Optional[bool] = None
    parameters: Optional[List[Dict[str, Any]]] = None
