"""图谱抽取 LLM 响应缓存 ORM 模型（G1c）"""

from datetime import datetime
from typing import Any, Dict, List, Optional

from sqlalchemy import JSON, TIMESTAMP, BigInteger, Integer, String, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlmodel import Column, Field, SQLModel

_JSON = JSON().with_variant(JSONB(), "postgresql")


class RagLlmCache(SQLModel, table=True):
    __tablename__ = "rag_llm_cache"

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
    created_at: Optional[datetime] = Field(
        default=None,
        sa_column=Column(TIMESTAMP, server_default=func.current_timestamp(), nullable=False),
    )
