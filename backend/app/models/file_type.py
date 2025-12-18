"""
文件类型模型
对应数据库表: file_types
"""

from datetime import datetime
from typing import Optional, List
from sqlmodel import SQLModel, Field, Column, JSON
from sqlalchemy import BigInteger, TIMESTAMP, func


class FileTypeBase(SQLModel):
    """文件类型基础模型（用于创建和更新）"""

    type_code: str = Field(
        max_length=50, description="业务主键", index=True, unique=True
    )
    display_name: str = Field(max_length=100, description="显示名称")
    extensions: List[str] = Field(
        sa_column=Column(JSON), description="支持的文件扩展名列表"
    )
    sort_order: int = Field(default=0, description="排序顺序")


class FileType(FileTypeBase, table=True):
    """文件类型表模型"""

    __tablename__ = "file_types"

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


class FileTypeCreate(FileTypeBase):
    """创建文件类型的请求模型"""

    pass


class FileTypeUpdate(SQLModel):
    """更新文件类型的请求模型"""

    display_name: Optional[str] = Field(default=None, max_length=100)
    extensions: Optional[List[str]] = None
    sort_order: Optional[int] = None


class FileTypeRead(FileTypeBase):
    """读取文件类型的响应模型"""

    id: int
    created_at: datetime
    updated_at: datetime
