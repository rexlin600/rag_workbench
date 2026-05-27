"""用户模型 — platform schema 只读镜像"""

from datetime import datetime
from typing import Optional

from sqlalchemy import BigInteger, Boolean, Column, TIMESTAMP, func
from sqlmodel import Field, SQLModel, Text


class User(SQLModel, table=True):
    __tablename__ = "users"
    __table_args__ = {"schema": "platform"}

    id: Optional[int] = Field(
        default=None,
        sa_column=Column(BigInteger, primary_key=True, autoincrement=True),
    )
    account: str = Field(max_length=50, index=True)
    password_hash: str = Field(sa_column=Column(Text, nullable=False))
    role: str = Field(default="user", max_length=20)
    nickname: Optional[str] = Field(default=None, max_length=100)
    avatar_url: Optional[str] = Field(default=None, sa_column=Column(Text))
    email: Optional[str] = Field(default=None, max_length=255)
    deleted_flag: bool = Field(default=False, sa_column=Column(Boolean, nullable=False, default=False))
    created_at: Optional[datetime] = Field(
        default=None,
        sa_column=Column(TIMESTAMP, server_default=func.current_timestamp(), nullable=False),
    )
    updated_at: Optional[datetime] = Field(
        default=None,
        sa_column=Column(
            TIMESTAMP,
            server_default=func.current_timestamp(),
            onupdate=func.current_timestamp(),
            nullable=False,
        ),
    )
