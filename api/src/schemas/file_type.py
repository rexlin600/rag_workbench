"""
文件类型 Schema (DTO)
用于 API 请求和响应的数据模型
"""

from datetime import datetime
from typing import Optional, List
from sqlmodel import SQLModel, Field


class FileTypeBase(SQLModel):
    """文件类型基础模型（用于创建和更新）"""

    type_code: str = Field(
        max_length=50, description="业务主键", index=True, unique=True
    )
    display_name: str = Field(max_length=100, description="显示名称")
    extensions: List[str] = Field(description="支持的文件扩展名列表")
    sort_order: int = Field(default=0, description="排序顺序")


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

