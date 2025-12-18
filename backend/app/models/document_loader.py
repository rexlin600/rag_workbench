"""
文档加载器模型
对应数据库表: document_loaders
"""

from datetime import datetime
from typing import Optional, List, Dict, Any
from sqlmodel import SQLModel, Field, Column, JSON
from sqlalchemy import BigInteger, TIMESTAMP, func


class DocumentLoaderBase(SQLModel):
    """文档加载器基础模型（用于创建和更新）"""

    loader_code: str = Field(
        max_length=100, description="业务主键", index=True, unique=True
    )
    file_type_code: str = Field(
        max_length=50, description="关联的文件类型代码", index=True
    )
    display_name: str = Field(max_length=100, description="显示名称")
    description: Optional[str] = Field(default=None, max_length=255, description="描述")
    class_path: str = Field(max_length=255, description="加载器类的完整路径")
    is_enable: bool = Field(default=True, description="是否启用")
    parameters: Optional[List[Dict[str, Any]]] = Field(
        default=None,
        sa_column=Column(JSON),
        description="统一参数定义列表（包含 name, label, type, widget, default, options, children 等）",
    )
    supported_chunk_strategy: Optional[List[str]] = Field(
        default=None, sa_column=Column(JSON), description="支持的切块策略编码列表"
    )


class DocumentLoader(DocumentLoaderBase, table=True):
    """文档加载器表模型"""

    __tablename__ = "document_loaders"

    id: Optional[int] = Field(
        default=None,
        sa_column=Column(BigInteger, primary_key=True, autoincrement=True),
        description="物理主键",
    )
    created_at: Optional[datetime] = Field(
        default=None,
        sa_column=Column(
            TIMESTAMP, server_default=func.current_timestamp(), nullable=False
        ),
        description="创建时间",
    )
    updated_at: Optional[datetime] = Field(
        default=None,
        sa_column=Column(
            TIMESTAMP,
            server_default=func.current_timestamp(),
            onupdate=func.current_timestamp(),
            nullable=False,
        ),
        description="更新时间",
    )


class DocumentLoaderCreate(DocumentLoaderBase):
    """创建文档加载器的请求模型"""

    pass


class DocumentLoaderUpdate(SQLModel):
    """更新文档加载器的请求模型"""

    file_type_code: Optional[str] = Field(default=None, max_length=50)
    display_name: Optional[str] = Field(default=None, max_length=100)
    description: Optional[str] = Field(default=None, max_length=255)
    class_path: Optional[str] = Field(default=None, max_length=255)
    is_enable: Optional[bool] = None
    parameters: Optional[List[Dict[str, Any]]] = None
    supported_chunk_strategy: Optional[List[str]] = None


class DocumentLoaderRead(DocumentLoaderBase):
    """读取文档加载器的响应模型"""

    id: int
    created_at: datetime
    updated_at: datetime
