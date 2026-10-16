"""
流水线产物登记 ORM 模型
对应数据库表: public.kb_pipeline_artifacts

加载/切块/嵌入三个阶段的产物文件（JSONL）落在本机缓存目录，
本表登记每个产物文件的元数据与上下游关系，作为列表查询、
级联删除与去重的数据源（文件系统不再是元数据的唯一载体）。
"""

from datetime import datetime
from typing import Any

from sqlalchemy import (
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

    stage: str = Field(
        max_length=16,
        description="产物阶段: load-加载 / chunk-切块 / embed-嵌入",
        index=True,
    )
    artifact_id: str = Field(
        max_length=64,
        description="产物ID（产物文件 metadata 行的 id）；processing 占位行为 pending:{job_id}",
    )
    doc_id: str | None = Field(
        default=None,
        max_length=64,
        index=True,
        description="源文档ID（同一文档的加载/切块/嵌入产物共享）；processing 占位行为空",
    )
    doc_name: str | None = Field(default=None, max_length=512, description="源文档名称")
    doc_category: str | None = Field(
        default=None, max_length=64, description="源文档类型（扩展名）"
    )
    doc_size: int | None = Field(
        default=None, sa_column=Column(BigInteger), description="源文档大小（字节）"
    )
    file_path: str | None = Field(
        default=None,
        sa_column=Column(Text, nullable=True),
        description="产物文件绝对路径；processing 占位行为空",
    )
    file_size: int | None = Field(
        default=None, sa_column=Column(BigInteger), description="产物文件大小（字节）"
    )
    item_count: int = Field(
        default=0,
        sa_column=Column(Integer, nullable=False, server_default="0"),
        description="产物条目数（文档数/切块数/嵌入数）",
    )
    stage_code: str | None = Field(
        default=None,
        max_length=128,
        description="阶段标识：加载器代码 / 切块策略代码 / 嵌入提供商",
    )
    stage_name: str | None = Field(
        default=None,
        max_length=256,
        description="阶段显示名称：加载器名 / 策略名 / 模型名",
    )
    stage_params: dict[str, Any] | None = Field(
        default=None,
        sa_column=Column(JSON),
        description="阶段参数快照（加载参数 / 切块参数 / 嵌入参数）",
    )
    duration_seconds: float | None = Field(
        default=None, sa_column=Column(Float), description="该阶段耗时（秒）"
    )
    upstream_artifact_id: str | None = Field(
        default=None,
        max_length=64,
        description="上游产物ID：切块→加载产物 / 嵌入→切块或加载产物；加载产物为空",
        index=True,
    )
    metadata_json: dict[str, Any] = Field(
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
    job_id: str | None = Field(
        default=None,
        max_length=36,
        description="关联的后台任务ID（kb_job_queue.id），占位行回填与失败更新的定位键",
    )
    error_message: str | None = Field(
        default=None,
        sa_column=Column(Text, nullable=True),
        description="失败原因（status=failed 时）",
    )
    kb_id: int | None = Field(
        default=None,
        sa_column=Column(BigInteger, nullable=True, index=True),
        description="归属知识库 ID（knowledge_bases.id）：任务携带 KB 上下文时登记写入，"
        "store 入库成功后按 doc 系谱回填；历史无归属产物为空",
    )


class PipelineArtifact(PipelineArtifactBase, table=True):
    """流水线产物登记表模型（ORM 模型）"""

    __tablename__ = "kb_pipeline_artifacts"
    __table_args__ = (
        UniqueConstraint("artifact_id", name="uk_kb_pipeline_artifacts_artifact_id"),
        UniqueConstraint("file_path", name="uk_kb_pipeline_artifacts_file_path"),
    )

    id: int | None = Field(
        default=None,
        sa_column=Column(
            # sqlite 测试库中 BigInteger 主键不自动递增，仅 INTEGER 主键支持
            BigInteger().with_variant(Integer, "sqlite"),
            primary_key=True,
            autoincrement=True,
        ),
        description="物理主键",
    )
    created_at: datetime | None = Field(
        default=None,
        sa_column=Column(
            TIMESTAMP, server_default=func.current_timestamp(), nullable=False
        ),
        description="创建时间",
    )
    updated_at: datetime | None = Field(
        default=None,
        sa_column=Column(
            TIMESTAMP,
            server_default=func.current_timestamp(),
            onupdate=func.current_timestamp(),
            nullable=False,
        ),
        description="更新时间",
    )

    created_by: str | None = Field(
        default=None, sa_column=Column(String(64), nullable=True)
    )

    updated_by: str | None = Field(
        default=None, sa_column=Column(String(64), nullable=True)
    )

    deleted_flag: bool = Field(
        default=False, sa_column=Column(Boolean, nullable=False, server_default="false")
    )
