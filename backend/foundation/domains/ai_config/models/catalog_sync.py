"""模型目录三表之二：cfg_model_catalog_sync_log（同步台账）+ cfg_catalog_alerts（预警）。"""

from datetime import datetime
from typing import Any, Optional

from sqlalchemy import TIMESTAMP, BigInteger, Boolean, Index, Text, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlmodel import Column, Field, SQLModel


class ModelCatalogSyncLog(SQLModel, table=True):
    """目录同步台账：渠道 / 时间 / 增改统计 / 错误"""

    __tablename__ = "cfg_model_catalog_sync_log"

    id: Optional[int] = Field(
        default=None, sa_column=Column(BigInteger, primary_key=True, autoincrement=True)
    )
    source: str = Field(max_length=64, description="同步渠道（litellm_json / import_file / manual）")
    started_at: Optional[datetime] = Field(default=None, sa_column=Column(TIMESTAMP))
    finished_at: Optional[datetime] = Field(default=None, sa_column=Column(TIMESTAMP))
    status: str = Field(
        default="running", max_length=32, description="running | success | failed"
    )
    created_count: int = Field(default=0, description="新增条目数")
    updated_count: int = Field(default=0, description="更新条目数")
    deprecated_count: int = Field(default=0, description="标记弃用条目数")
    total_count: int = Field(default=0, description="渠道条目总数")
    error: Optional[str] = Field(default=None, sa_column=Column(Text), description="失败原因")
    detail: Optional[dict[str, Any]] = Field(
        default=None, sa_column=Column(JSONB), description="扩展信息"
    )


class CatalogAlert(SQLModel, table=True):
    """目录预警：协议能力缺口 / source 不可达 / 字段脏数据"""

    __tablename__ = "cfg_catalog_alerts"
    __table_args__ = (Index("ix_cfg_catalog_alerts_resolved", "resolved"),)

    id: Optional[int] = Field(
        default=None, sa_column=Column(BigInteger, primary_key=True, autoincrement=True)
    )
    kind: str = Field(
        max_length=64,
        description="预警类型: protocol_gap | source_down | dirty_field",
    )
    model_key: Optional[str] = Field(default=None, max_length=256, description="关联模型键")
    severity: str = Field(
        default="warning", max_length=16, description="级别: info | warning | error"
    )
    message: str = Field(sa_column=Column(Text), description="预警内容")
    detail: Optional[dict[str, Any]] = Field(
        default=None, sa_column=Column(JSONB), description="扩展信息"
    )
    resolved: bool = Field(default=False, description="是否已处置")
    resolved_at: Optional[datetime] = Field(default=None, sa_column=Column(TIMESTAMP))
    created_at: Optional[datetime] = Field(
        default=None,
        sa_column=Column(TIMESTAMP, server_default=func.current_timestamp(), nullable=False),
    )
