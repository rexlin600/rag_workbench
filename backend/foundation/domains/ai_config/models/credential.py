"""独立凭据表 ai_credentials（方案 B §2.5 M2d / G2；R3 显式绑定改造）。

密钥列一律 AES-256-GCM 密文（见 foundation.infra.secrets），
接口仅返掩码，永不回显明文。适用范围：LLM/嵌入/重排 API Key、
向量库 Token、搜索 API Key。

绑定口径（R3）：凭据与配置经 ``credential_id`` 显式绑定（N 配置 → 1 凭据），
兼容性由厂商注册表 ``sync_provider_profile.capabilities`` 决定；
同一厂商允许多条凭据（生产/测试等账号隔离），展示名全局唯一。
"""

from datetime import datetime

from sqlalchemy import (
    TIMESTAMP,
    BigInteger,
    Boolean,
    Index,
    String,
    Text,
    func,
    text,
)
from sqlmodel import Column, Field, SQLModel


class CredentialBase(SQLModel):
    name: str = Field(max_length=200, description="展示名（全局唯一）")
    provider: str = Field(
        max_length=64, description="厂商标识（openai/aliyun/dashvector/…）", index=True
    )
    credential_type: str = Field(
        max_length=32,
        description="凭据类型: api_key | ak_sk | basic（账号密码）",
    )
    endpoint: str | None = Field(
        default=None,
        max_length=512,
        description="服务接入点地址（明文；连接地址非密钥，中间件/本地服务常用）",
    )
    api_key_cipher: str | None = Field(
        default=None, sa_column=Column(Text), description="api_key 密文（AES-256-GCM）"
    )
    access_key_cipher: str | None = Field(
        default=None, sa_column=Column(Text), description="AccessKey 密文（ak_sk 类型）"
    )
    secret_key_cipher: str | None = Field(
        default=None, sa_column=Column(Text), description="SecretKey 密文（ak_sk 类型）"
    )
    username_cipher: str | None = Field(
        default=None, sa_column=Column(Text), description="用户名密文（basic 类型）"
    )
    password_cipher: str | None = Field(
        default=None, sa_column=Column(Text), description="密码密文（basic 类型）"
    )
    status: str = Field(
        default="active",
        max_length=16,
        description="状态: active | archived（轮换后旧密钥归档）",
    )
    rotated_at: datetime | None = Field(
        default=None, sa_column=Column(TIMESTAMP), description="最近轮换时间"
    )


class Credential(CredentialBase, table=True):
    """凭据表模型（业务口径：展示名唯一；同厂商允许多条凭据）"""

    __tablename__ = "ai_credentials"
    __table_args__ = (
        Index("ix_ai_credentials_provider_type", "provider", "credential_type"),
        # 未删除凭据按展示名唯一（部分唯一索引；软删行不占坑）。
        # R3 起同厂商允许多条凭据（账号/环境隔离），原 provider 唯一索引退役。
        Index(
            "ux_ai_credentials_name_active",
            "name",
            unique=True,
            postgresql_where=text("deleted_flag = false"),
            sqlite_where=text("deleted_flag = false"),
        ),
    )

    id: int | None = Field(
        default=None, sa_column=Column(BigInteger, primary_key=True, autoincrement=True)
    )
    created_at: datetime | None = Field(
        default=None,
        sa_column=Column(
            TIMESTAMP, server_default=func.current_timestamp(), nullable=False
        ),
    )
    updated_at: datetime | None = Field(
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

    created_by: str | None = Field(
        default=None, sa_column=Column(String(64), nullable=True)
    )

    updated_by: str | None = Field(
        default=None, sa_column=Column(String(64), nullable=True)
    )
