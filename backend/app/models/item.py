"""
业务数据模型示例
使用 SQLModel 定义，既是数据库表结构也是 Pydantic Schema
"""

from datetime import datetime
from typing import Optional
from sqlmodel import SQLModel, Field, Column, DateTime, Relationship, ForeignKey
from sqlalchemy import func


class ItemBase(SQLModel):
    """业务数据基础模型（用于创建和更新）"""

    title: str = Field(max_length=200, index=True)
    description: Optional[str] = Field(default=None, max_length=1000)
    is_active: bool = Field(default=True)


class Item(ItemBase, table=True):
    """业务数据数据库模型"""

    __tablename__ = "items"

    id: Optional[int] = Field(default=None, primary_key=True)
    owner_id: Optional[int] = Field(default=None, foreign_key="users.id")
    created_at: Optional[datetime] = Field(
        default_factory=datetime.utcnow,
        sa_column=Column(DateTime(timezone=False), server_default=func.now()),
    )
    updated_at: Optional[datetime] = Field(
        default_factory=datetime.utcnow,
        sa_column=Column(DateTime(timezone=False), onupdate=func.now()),
    )

    # 关系（可选，如果需要关联查询）
    # owner: Optional["User"] = Relationship(back_populates="items")


class ItemCreate(ItemBase):
    """创建业务数据的请求模型"""

    owner_id: Optional[int] = None


class ItemUpdate(SQLModel):
    """更新业务数据的请求模型"""

    title: Optional[str] = Field(default=None, max_length=200)
    description: Optional[str] = Field(default=None, max_length=1000)
    is_active: Optional[bool] = None


class ItemRead(ItemBase):
    """读取业务数据的响应模型"""

    id: int
    owner_id: Optional[int] = None
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None
