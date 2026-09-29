"""图谱抽取 LLM 响应缓存 ORM 模型（G1c）"""

from datetime import datetime
from typing import Any, Dict, List, Optional

from sqlalchemy import JSON, TIMESTAMP, BigInteger, Index, Integer, String, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlmodel import Column, Field, SQLModel

_JSON = JSON().with_variant(JSONB(), "postgresql")


class RagLlmCache(SQLModel, table=True):
    __tablename__ = "rag_llm_cache"
    __table_args__ = (
        Index("ix_rag_llm_cache_scene_doc", "scene", "doc_id"),
    )

    id: Optional[int] = Field(
        default=None,
        sa_column=Column(
            BigInteger().with_variant(Integer, "sqlite"),
            primary_key=True,
            autoincrement=True,
        ),
    )
    cache_key: str = Field(
        max_length=64,
        sa_column=Column(String(64), nullable=False, unique=True, index=True),
        description="sha256(scene + model_identity + prompt)",
    )
    scene: str = Field(
        max_length=32,
        sa_column=Column(String(32), nullable=False, index=True),
        description="调用场景：graph_extract / graph_summary 等",
    )
    model_identity: str = Field(
        max_length=128,
        sa_column=Column(String(128), nullable=False),
        description="provider/model_name，参与缓存键隔离",
    )
    response: Dict[str, Any] = Field(
        default_factory=dict,
        sa_column=Column(_JSON, nullable=False),
        description="LLM 原始 JSON 响应",
    )
    source_refs: List[Dict[str, Any]] = Field(
        default_factory=list,
        sa_column=Column(_JSON, nullable=False),
        description="来源引用（doc_id/chunk_id 列表），文档删除时联动失效",
    )
    doc_id: Optional[str] = Field(
        default=None, max_length=64,
        description="来源文档 id（单块一窗时=该块所属文档）；按文档精确失效走本列索引",
    )
    chunk_id: Optional[str] = Field(
        default=None, max_length=128,
        description="来源切块 id（单块一窗）；供变更定位与预估",
    )
    content_hash: Optional[str] = Field(
        default=None, max_length=64,
        description="切块内容哈希（不含 prompt），供变更预估/报表（G1b P0-7）",
    )
    created_at: Optional[datetime] = Field(
        default=None,
        sa_column=Column(TIMESTAMP, server_default=func.current_timestamp(), nullable=False),
    )
