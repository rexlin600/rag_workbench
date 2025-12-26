"""
文档加载器 Schema (DTO)
用于 API 请求和响应的数据模型
"""

from datetime import datetime
from typing import Optional, List, Dict, Any
from sqlmodel import SQLModel, Field


class DocumentLoaderBase(SQLModel):
    """文档加载器基础模型（用于创建和更新）"""

    loader_code: str = Field(
        max_length=100, description="业务主键", index=True, unique=True
    )
    display_name: str = Field(max_length=100, description="显示名称")
    description: Optional[str] = Field(default=None, max_length=255, description="描述")
    class_path: str = Field(max_length=255, description="加载器类的完整路径")
    is_enable: bool = Field(default=True, description="是否启用")
    support_file_type: Optional[List[str]] = Field(
        default=None,
        description="支持的文件类型扩展名列表（如 ['.txt', '.pdf']）",
    )
    parameters: Optional[List[Dict[str, Any]]] = Field(
        default=None,
        description="统一参数定义列表（包含 name, label, type, widget, default, options, children 等）",
    )
    supported_chunk_strategy: Optional[List[str]] = Field(
        default=None, description="支持的切块策略编码列表"
    )


class DocumentLoaderCreate(DocumentLoaderBase):
    """创建文档加载器的请求模型"""

    pass


class DocumentLoaderUpdate(SQLModel):
    """更新文档加载器的请求模型"""

    display_name: Optional[str] = Field(default=None, max_length=100)
    description: Optional[str] = Field(default=None, max_length=255)
    class_path: Optional[str] = Field(default=None, max_length=255)
    is_enable: Optional[bool] = None
    support_file_type: Optional[List[str]] = None
    parameters: Optional[List[Dict[str, Any]]] = None
    supported_chunk_strategy: Optional[List[str]] = None


class DocumentLoaderRead(DocumentLoaderBase):
    """读取文档加载器的响应模型"""

    id: int
    created_at: datetime
    updated_at: datetime

