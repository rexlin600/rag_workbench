"""图存储连接入库 ai_graph_stores（M3：NEO4J_* 环境变量退役；资源绑定改造
后为"图存储连接实例"模型：name 与 engine_type 分离，运行时按 id 选择实例）。"""

from datetime import datetime
from typing import Any

from sqlalchemy import TIMESTAMP, BigInteger, Boolean, String, Text, func
from sqlmodel import JSON, Column, Field, SQLModel


class GraphStore(SQLModel, table=True):
    """图存储连接实例（密文列 AES-256-GCM）"""

    __tablename__ = "ai_graph_stores"

    id: int | None = Field(
        default=None, sa_column=Column(BigInteger, primary_key=True, autoincrement=True)
    )
    name: str = Field(
        max_length=128, description="连接实例唯一名称（如 生产 Neo4j 主集群）"
    )
    engine_type: str = Field(
        default="neo4j",
        sa_column=Column(
            String(32), nullable=False, server_default="neo4j", index=True
        ),
        description="引擎类型（首期 neo4j）",
    )
    connection_config: dict[str, Any] = Field(
        default_factory=dict,
        sa_column=Column(JSON, nullable=False, server_default="{}"),
        description="非敏感连接参数（URI、database 等）",
    )
    enabled: bool = Field(
        default=True,
        sa_column=Column(Boolean, nullable=False, server_default="true", index=True),
        description="是否允许新绑定与运行",
    )
    uri: str = Field(max_length=512, description="bolt://… 连接地址")
    user: str | None = Field(default=None, max_length=128, description="用户名")
    password_cipher: str | None = Field(
        default=None, sa_column=Column(Text), description="密码密文"
    )
    database: str | None = Field(default=None, max_length=128, description="数据库名")
    # 仅创建引导用途；不得作为运行时兜底（资源绑定改造约束）
    is_default: bool = Field(default=True, description="是否默认连接（仅引导）")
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
