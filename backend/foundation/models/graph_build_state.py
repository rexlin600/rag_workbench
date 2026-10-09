"""图谱构建状态 ORM 模型（外置于图，原 :BuildState 图内节点已下线）。

对应数据库表: public.graph_build_state
作用域 = graph_id（知识库集合名），键 = (graph_id, doc_id)。
"""
from datetime import datetime
from typing import Optional

from sqlalchemy import BigInteger, TIMESTAMP, Integer, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy import JSON, Text
from sqlmodel import Column, Field, SQLModel

_JSON = JSON().with_variant(JSONB(), "postgresql")


class GraphBuildState(SQLModel, table=True):
    """文档级图谱构建状态（内容哈希/schema 版本/计数快照）。"""

    __tablename__ = "graph_build_state"
    __table_args__ = (
        UniqueConstraint("graph_id", "doc_id", name="uq_graph_build_state_gid_doc"),
    )

    id: Optional[int] = Field(
        default=None,
        sa_column=Column(
            BigInteger().with_variant(Integer, "sqlite"),
            primary_key=True,
            autoincrement=True,
        ),
        description="自增主键",
    )
    graph_id: str = Field(
        max_length=256,
        nullable=False,
        index=True,
        description="图谱作用域（知识库集合名）",
    )
    doc_id: str = Field(
        max_length=256,
        nullable=False,
        description="切块产物源文档 ID（状态键）",
    )
    doc_key: Optional[str] = Field(
        default=None, max_length=512, description="文档展示键（构建页用）"
    )
    artifact_id: Optional[str] = Field(
        default=None, max_length=64, description="切块产物登记 ID"
    )
    file_path: Optional[str] = Field(
        default=None, sa_column=Column(Text, nullable=True), description="切块产物文件路径"
    )
    content_hash: Optional[str] = Field(
        default=None,
        max_length=64,
        description="切块产物内容哈希（sha256 前 32 位），变更检测依据",
    )
    schema_version: Optional[str] = Field(
        default=None, max_length=128, description="抽取 schema 版本（词表+模板指纹）"
    )
    windows_total: int = Field(default=0, description="抽取窗口总数")
    entity_count: int = Field(default=0, description="入图实体数快照")
    relation_count: int = Field(default=0, description="入图关系数快照")
    prompt_template_id: int = Field(default=0, description="抽取提示词模板 ID")
    built_at: Optional[str] = Field(
        default=None, max_length=64, description="构建完成时间（ISO 字符串）"
    )
    extra: Optional[dict] = Field(
        default=None,
        sa_column=Column(_JSON, nullable=True),
        description="扩展字段（兼容旧节点属性的兜底容器）",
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
