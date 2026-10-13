"""图存储连接入库 cfg_graph_store（M3：NEO4J_* 环境变量退役）。"""

from datetime import datetime

from sqlalchemy import TIMESTAMP, BigInteger, Boolean, Text, func
from sqlmodel import Column, Field, SQLModel


class GraphStore(SQLModel, table=True):
    """Neo4j 连接配置（密文列 AES-256-GCM）"""

    __tablename__ = "cfg_graph_store"

    id: int | None = Field(
        default=None, sa_column=Column(BigInteger, primary_key=True, autoincrement=True)
    )
    name: str = Field(max_length=128, description="连接名（默认 default）")
    uri: str = Field(max_length=512, description="bolt://… 连接地址")
    user: str | None = Field(default=None, max_length=128, description="用户名")
    password_cipher: str | None = Field(
        default=None, sa_column=Column(Text), description="密码密文"
    )
    database: str | None = Field(default=None, max_length=128, description="数据库名")
    is_default: bool = Field(default=True, description="是否默认连接")
    created_at: datetime | None = Field(
        default=None,
        sa_column=Column(TIMESTAMP, server_default=func.current_timestamp(), nullable=False),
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
