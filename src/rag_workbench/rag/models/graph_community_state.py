"""社区构建状态 ORM 模型（G3，对应表 public.graph_community_state）。

作用域 = graph_id（知识库集合名），一图一行。与 graph_build_state 的
文档级键不同：社区构建的输入是整库图谱，状态粒度为图级。

设计口径：状态行只存**事实快照**（上游图谱指纹 / 参数指纹 / 计数 / 时间），
fresh / stale 等标准状态是运行时对比合成的派生值，不落库（落库会腐化）。
"""
from datetime import datetime
from typing import Any, Dict, Optional

from sqlalchemy import BigInteger, TIMESTAMP, Integer, Text, UniqueConstraint, func
from sqlalchemy import JSON
from sqlalchemy.dialects.postgresql import JSONB
from sqlmodel import Column, Field, SQLModel

_JSON = JSON().with_variant(JSONB(), "postgresql")


class GraphCommunityState(SQLModel, table=True):
    """图级社区构建状态（上游图谱指纹 + 参数指纹 + 产物计数快照）。"""

    __tablename__ = "graph_community_state"
    __table_args__ = (
        UniqueConstraint("graph_id", name="uq_graph_community_state_gid"),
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
        max_length=256, nullable=False, index=True, description="图谱作用域（知识库集合名）"
    )
    artifact_id: Optional[str] = Field(
        default=None, max_length=64, description="社区构建产物登记 ID"
    )
    file_path: Optional[str] = Field(default=None, sa_type=Text(), description="产物 JSONL 路径")
    # 上游图谱内容指纹：构建时对全库实体/关系 ID 排序聚合哈希（30k+ 量级秒级可算）；
    # 图谱任何重建/增量都会改变 ID 集 → 社区过期判定的事实依据
    content_hash: Optional[str] = Field(
        default=None, max_length=64, description="构建时的上游图谱内容指纹"
    )
    # 参数指纹：细分阈值/摘要门槛/层级/模板/模型 —— 参数变化不算上游过期（属重算口径）
    schema_version: Optional[str] = Field(
        default=None, max_length=128, description="社区构建参数指纹"
    )
    entity_count: int = Field(default=0, nullable=False, description="构建时图谱实体数")
    relation_count: int = Field(default=0, nullable=False, description="构建时图谱关系数")
    communities: int = Field(default=0, nullable=False, description="社区总数")
    summarized: int = Field(default=0, nullable=False, description="生成摘要的社区数")
    merged_descriptions: int = Field(
        default=0, nullable=False, description="P3.5 合并回写的实体描述数"
    )
    levels: Optional[Dict[str, Any]] = Field(
        default=None, sa_column=Column(_JSON), description="各层级社区数 {level: count}"
    )
    vector_collection: Optional[str] = Field(
        default=None, max_length=64, description="摘要向量集合名"
    )
    vector_rows: int = Field(default=0, nullable=False, description="摘要向量行数")
    prompt_template_id: int = Field(default=0, nullable=False, description="摘要模板 ID")
    built_at: Optional[str] = Field(
        default=None, max_length=64, description="构建完成时间（ISO 字符串）"
    )
    duration_seconds: float = Field(default=0.0, nullable=False, description="构建耗时（秒）")
    extra: Optional[Dict[str, Any]] = Field(
        default=None, sa_column=Column(_JSON), description="扩展信息（LLM 用量/并发等）"
    )
    updated_at: Optional[datetime] = Field(
        default=None,
        sa_column=Column(TIMESTAMP(), server_default=func.now(), nullable=False),
        description="更新时间",
    )
