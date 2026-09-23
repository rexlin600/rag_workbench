"""
流水线产物登记 ORM 模型
对应数据库表: public.studio_pipeline_artifacts

加载/切块/嵌入三个阶段的产物文件（JSONL）落在本机缓存目录，
本表登记每个产物文件的元数据与上下游关系，作为列表查询、
级联删除与去重的数据源（文件系统不再是元数据的唯一载体）。
"""

from datetime import datetime
from typing import Any, Dict, Optional

from sqlalchemy import (  # noqa: F401
    TIMESTAMP,
    BigInteger,
    Boolean,
    Float,
    Integer,
    String,
    UniqueConstraint,
    func,
)
from sqlmodel import JSON, Column, Field, SQLModel, Text


class PipelineArtifactBase(SQLModel):
    """流水线产物基础模型（用于 ORM 继承）"""

    stage: str = Field(max_length=16, description="产物阶段: load-加载 / chunk-切块 / embed-嵌入", index=True)
    artifact_id: str = Field(max_length=64, description="产物ID（产物文件 metadata 行的 id）；processing 占位行为 pending:{job_id}")
    doc_id: Optional[str] = Field(
        default=None, max_length=64, index=True,
        description="源文档ID（同一文档的加载/切块/嵌入产物共享）；processing 占位行为空",
    )
    doc_name: Optional[str] = Field(default=None, max_length=512, description="源文档名称")
    doc_category: Optional[str] = Field(default=None, max_length=64, description="源文档类型（扩展名）")
    doc_size: Optional[int] = Field(default=None, sa_column=Column(BigInteger), description="源文档大小（字节）")
    file_path: Optional[str] = Field(
        default=None, sa_column=Column(Text, nullable=True), description="产物文件绝对路径；processing 占位行为空"
    )
    file_size: Optional[int] = Field(
        default=None, sa_column=Column(BigInteger), description="产物文件大小（字节）"
    )
    item_count: int = Field(
        default=0, sa_column=Column(Integer, nullable=False, server_default="0"),
        description="产物条目数（文档数/切块数/嵌入数）"
    )
    stage_code: Optional[str] = Field(
        default=None, max_length=128,
        description="阶段标识：加载器代码 / 切块策略代码 / 嵌入提供商"
    )
    stage_name: Optional[str] = Field(
        default=None, max_length=256,
        description="阶段显示名称：加载器名 / 策略名 / 模型名"
    )
    stage_params: Optional[Dict[str, Any]] = Field(
        default=None, sa_column=Column(JSON),
        description="阶段参数快照（加载参数 / 切块参数 / 嵌入参数）"
    )
    duration_seconds: Optional[float] = Field(
        default=None, sa_column=Column(Float), description="该阶段耗时（秒）"
    )
    upstream_artifact_id: Optional[str] = Field(
        default=None, max_length=64,
        description="上游产物ID：切块→加载产物 / 嵌入→切块或加载产物；加载产物为空", index=True
    )
    metadata_json: Dict[str, Any] = Field(
        default_factory=dict,
        sa_column=Column(JSON, nullable=False),
        description="产物文件 metadata 行完整快照",
    )
    status: str = Field(
        default="completed",
        max_length=16,
        sa_column=Column(String(16), nullable=False, server_default="completed"),
        description="登记状态: processing-任务执行中 / completed-已完成 / failed-已失败",
    )
    job_id: Optional[str] = Field(
        default=None,
        max_length=36,
        description="关联的后台任务ID（studio_pipeline_jobs.id），占位行回填与失败更新的定位键",
    )
    error_message: Optional[str] = Field(
        default=None,
        sa_column=Column(Text, nullable=True),
        description="失败原因（status=failed 时）",
    )


class PipelineArtifact(PipelineArtifactBase, table=True):
    """流水线产物登记表模型（ORM 模型）"""

    __tablename__ = "studio_pipeline_artifacts"
    __table_args__ = (
        UniqueConstraint("artifact_id", name="uk_studio_pipeline_artifacts_artifact_id"),
        UniqueConstraint("file_path", name="uk_studio_pipeline_artifacts_file_path"),
    )

    id: Optional[int] = Field(
        default=None,
        sa_column=Column(
            # sqlite 测试库中 BigInteger 主键不自动递增，仅 INTEGER 主键支持
            BigInteger().with_variant(Integer, "sqlite"),
            primary_key=True,
            autoincrement=True,
        ),
        description="物理主键",
    )
    created_at: Optional[datetime] = Field(
        default=None,
        sa_column=Column(
            TIMESTAMP, server_default=func.current_timestamp(), nullable=False
        ),
        description="创建时间",
    )
    updated_at: Optional[datetime] = Field(
        default=None,
        sa_column=Column(
            TIMESTAMP,
            server_default=func.current_timestamp(),
            onupdate=func.current_timestamp(),
            nullable=False,
        ),
        description="更新时间",
    )
