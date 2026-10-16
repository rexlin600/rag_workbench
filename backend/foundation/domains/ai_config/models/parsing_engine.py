"""解析引擎实例入库 ai_parsing_engines（数据与扩展 · 扩展引擎）。

本地代码解析能力（engine loader 注册表，15 个 loader）作为内置引擎：
每个 loader 一行（engine_type=builtin，engine_name=loader_id），
``supported_formats`` 记录该解析方式支持的文档格式，实现
「区分文档格式 / 解析方式」的口径；可启停、不可删除。

外部解析引擎（MinerU、PaddleOCR-VL、OpenDataLoader、云厂商解析服务等）
按 ``engine_type`` 注册为远程实例：base_url 指向服务地址，
鉴权经 ``credential_id`` 托管凭据库，parameters 存非敏感调用参数。
"""

from datetime import datetime
from typing import Any

from sqlalchemy import TIMESTAMP, BigInteger, Boolean, Index, String, Text, func, text
from sqlmodel import JSON, Column, Field, SQLModel


class ParsingEngine(SQLModel, table=True):
    """文档解析引擎实例（内置 loader / 远程解析服务）"""

    __tablename__ = "ai_parsing_engines"
    __table_args__ = (
        # 同一引擎类型可注册多个实例（如两个 MinerU 部署），
        # 实例名在类型内唯一（部分唯一索引；软删行不占坑）
        Index(
            "ux_ai_parsing_engines_type_name_active",
            "engine_type",
            "engine_name",
            unique=True,
            postgresql_where=text("deleted_flag = false"),
            sqlite_where=text("deleted_flag = false"),
        ),
    )

    id: int | None = Field(
        default=None, sa_column=Column(BigInteger, primary_key=True, autoincrement=True)
    )
    engine_type: str = Field(
        max_length=32,
        sa_column=Column(String(32), nullable=False, index=True),
        description="引擎类型（builtin/mineru/paddleocr_vl/opendataloader/cloud_http）",
    )
    engine_name: str = Field(
        max_length=128, description="实例唯一名称（内置行 = loader_id，同类型内唯一）"
    )
    display_name: str | None = Field(default=None, max_length=128, description="展示名")
    description: str | None = Field(
        default=None, sa_column=Column(Text), description="备注"
    )
    base_url: str | None = Field(
        default=None,
        max_length=512,
        description="远程引擎服务地址（内置引擎为空）",
    )
    parameters: dict[str, Any] = Field(
        default_factory=dict,
        sa_column=Column(JSON, nullable=False, server_default="{}"),
        description="非敏感调用参数（超时/并发/模型名等）",
    )
    supported_formats: list[Any] = Field(
        default_factory=list,
        sa_column=Column(JSON, nullable=False, server_default="[]"),
        description="支持的文档格式/解析方式（[{extension|loader_id, name, extensions}]）",
    )
    credential_id: int | None = Field(
        default=None,
        index=True,
        description="绑定凭据 ID（ai_credentials.id；远程引擎鉴权托管凭据库）",
    )
    is_builtin: bool = Field(
        default=False,
        sa_column=Column(Boolean, nullable=False, server_default="false", index=True),
        description="内置引擎（本地代码 loader，不可删除）",
    )
    enabled: bool = Field(
        default=True,
        sa_column=Column(Boolean, nullable=False, server_default="true", index=True),
        description="是否可用于新绑定与解析任务",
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
