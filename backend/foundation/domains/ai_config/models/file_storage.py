"""文件存储实例入库 ai_file_storages（数据与扩展 · 数据存储）。

管理文档与图片使用的存储实例：同一存储类型可注册多个实例
（如两个 MinIO 桶、本地盘 + 对象存储并存），运行时按实例 id 选择。
敏感连接参数（AccessKey/SecretKey/API Key）不落本表，统一经
``credential_id`` 托管到凭据库；非敏感连接参数（endpoint/bucket/根路径等）
存 ``connection_config``（明文，部署配置口径同 ai_vector_databases）。
"""

from datetime import datetime
from typing import Any

from sqlalchemy import TIMESTAMP, BigInteger, Boolean, Index, String, Text, func, text
from sqlmodel import JSON, Column, Field, SQLModel


class FileStorage(SQLModel, table=True):
    """文件/图片存储连接实例"""

    __tablename__ = "ai_file_storages"
    __table_args__ = (
        # 同一类型允许多个实例，实例名在类型内唯一（部分唯一索引；软删行不占坑）
        Index(
            "ux_ai_file_storages_type_name_active",
            "storage_type",
            "storage_name",
            unique=True,
            postgresql_where=text("deleted_flag = false"),
            sqlite_where=text("deleted_flag = false"),
        ),
    )

    id: int | None = Field(
        default=None, sa_column=Column(BigInteger, primary_key=True, autoincrement=True)
    )
    storage_type: str = Field(
        max_length=32,
        sa_column=Column(String(32), nullable=False, index=True),
        description="存储类型（local/minio/s3/oss/cos/kodo，见 file_storage_registry 目录）",
    )
    storage_name: str = Field(
        max_length=128, description="实例唯一名称（同类型内唯一，如 生产文档桶）"
    )
    display_name: str | None = Field(default=None, max_length=128, description="展示名")
    description: str | None = Field(
        default=None, sa_column=Column(Text), description="备注"
    )
    connection_config: dict[str, Any] = Field(
        default_factory=dict,
        sa_column=Column(JSON, nullable=False, server_default="{}"),
        description="非敏感连接参数（endpoint/bucket/root_path/region 等）",
    )
    credential_id: int | None = Field(
        default=None,
        index=True,
        description="绑定凭据 ID（ai_credentials.id；敏感参数托管凭据库，逻辑关联）",
    )
    is_builtin: bool = Field(
        default=False,
        sa_column=Column(Boolean, nullable=False, server_default="false", index=True),
        description="内置实例（本地磁盘默认实例，不可删除）",
    )
    enabled: bool = Field(
        default=True,
        sa_column=Column(Boolean, nullable=False, server_default="true", index=True),
        description="是否可用于新绑定与运行",
    )
    capabilities: dict[str, Any] = Field(
        default_factory=dict,
        sa_column=Column(JSON, nullable=False, server_default="{}"),
        description="能力声明（stream/presign/copy 等，由 StorageDriver 目录回填）",
    )
    config_revision: int = Field(
        default=1,
        sa_column=Column(BigInteger, nullable=False, server_default="1"),
        description="配置代次（每次修改递增；快照只读取，不回写）",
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
