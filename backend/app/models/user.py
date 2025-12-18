"""
用户模型
使用 SQLModel 定义，既是数据库表结构也是 Pydantic Schema
"""

from datetime import datetime
from typing import Optional
from sqlmodel import SQLModel, Field, Column, DateTime
from sqlalchemy import func


class UserBase(SQLModel):
    """用户基础模型（用于创建和更新）"""

    username: str = Field(index=True, unique=True, max_length=50)
    email: str = Field(index=True, unique=True, max_length=100)
    full_name: Optional[str] = Field(default=None, max_length=100)
    is_active: bool = Field(default=True)
    is_superuser: bool = Field(default=False)


class User(UserBase, table=True):
    """用户数据库模型"""

    __tablename__ = "users"

    id: Optional[int] = Field(default=None, primary_key=True)
    hashed_password: str = Field(max_length=255)
    created_at: Optional[datetime] = Field(
        default_factory=datetime.utcnow,
        sa_column=Column(DateTime(timezone=False), server_default=func.now()),
    )
    updated_at: Optional[datetime] = Field(
        default_factory=datetime.utcnow,
        sa_column=Column(DateTime(timezone=False), onupdate=func.now()),
    )


class UserCreate(UserBase):
    """创建用户的请求模型"""

    password: str = Field(min_length=6, max_length=100)


class UserUpdate(SQLModel):
    """更新用户的请求模型"""

    email: Optional[str] = Field(default=None, max_length=100)
    full_name: Optional[str] = Field(default=None, max_length=100)
    is_active: Optional[bool] = None
    password: Optional[str] = Field(default=None, min_length=6, max_length=100)


class UserRead(UserBase):
    """读取用户的响应模型"""

    id: int
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None
