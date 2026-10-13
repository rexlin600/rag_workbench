"""独立凭据表 cfg_credential（方案 B §2.5 M2d / G2）。

密钥列一律 AES-256-GCM 密文（见 foundation.infra.secrets），
接口仅返掩码，永不回显明文。适用范围：LLM/嵌入/重排 API Key、
向量库 Token、搜索 API Key。
"""

from datetime import datetime
from typing import Optional

from sqlalchemy import TIMESTAMP, BigInteger, Boolean, Index, Text, func
from sqlmodel import Column, Field, SQLModel


class CredentialBase(SQLModel):
    name: str = Field(max_length=200, description="展示名")
    provider: str = Field(max_length=64, description="厂商标识（openai/dashscope/zhipuai/…）", index=True)
    credential_type: str = Field(
        max_length=32,
        description="凭据类型: api_key | ak_sk",
    )
    api_key_cipher: Optional[str] = Field(
        default=None, sa_column=Column(Text), description="api_key 密文（AES-256-GCM）"
    )
    access_key_cipher: Optional[str] = Field(
        default=None, sa_column=Column(Text), description="AccessKey 密文（ak_sk 类型）"
    )
    secret_key_cipher: Optional[str] = Field(
        default=None, sa_column=Column(Text), description="SecretKey 密文（ak_sk 类型）"
    )
    status: str = Field(
        default="active",
        max_length=16,
        description="状态: active | archived（轮换后旧密钥归档）",
    )
    rotated_at: Optional[datetime] = Field(
        default=None, sa_column=Column(TIMESTAMP), description="最近轮换时间"
    )


class Credential(CredentialBase, table=True):
    """凭据表模型"""

    __tablename__ = "cfg_credential"
    __table_args__ = (Index("ix_cfg_credential_provider_type", "provider", "credential_type"),)

    id: Optional[int] = Field(
        default=None, sa_column=Column(BigInteger, primary_key=True, autoincrement=True)
    )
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
    deleted_flag: bool = Field(
        default=False, sa_column=Column(Boolean, nullable=False, default=False)
    )
