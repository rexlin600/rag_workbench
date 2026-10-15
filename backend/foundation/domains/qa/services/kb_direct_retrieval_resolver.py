"""知识库直配检索解析（Weknora 直配模式 · QA 主链）。

按 active Index Revision 解析检索单元：物理 Collection 定位、向量库实例、
嵌入绑定与图谱绑定——不读 RuntimeProfile、不做环境变量 fallback。

``RetrievalUnit`` 字段与旧解析器（KnowledgeBaseRuntimeService）对齐，
QA/图谱链路无感切换；旧链路仅作无 active 修订存量库的过渡兜底
（回填迁移完成后随 studio_*/runtime_profile 一并删除）。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from foundation.domains.ai_config.models.embedding_config import EmbeddingConfig
from foundation.domains.ai_config.models.graph_store import GraphStore
from foundation.domains.ai_config.models.vector_database import VectorDatabase
from foundation.domains.pipeline.models.kb_config import (
    KnowledgeBaseGraphConfig,
    KnowledgeBaseModelBinding,
)
from foundation.domains.pipeline.models.knowledge_base import (
    KnowledgeBase,
    KnowledgeBaseCollection,
)


class KBDirectResolutionError(ValueError):
    """知识库在直配口径下不可解析（无激活修订/无主 Collection/资源禁用）。"""


@dataclass
class DirectRetrievalUnit:
    knowledge_base_id: int
    knowledge_base_name: str
    vector_store_id: int
    provider: str
    vector_db_name: str
    collection_name: str
    collection_names: list[str] = field(default_factory=list)
    embedding_provider: str = ""
    embedding_model: str = ""
    dimension: int = 0
    graph_store_id: int | None = None
    graph_namespace: str = ""
    hybrid_support: str = "none"


class KBDirectRetrievalResolver:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def resolve(self, kb_id: int) -> DirectRetrievalUnit:
        kb = await self.session.get(KnowledgeBase, kb_id)
        if kb is None or kb.deleted_flag:
            raise KBDirectResolutionError(f"知识库不存在：{kb_id}")
        if kb.status == "archived":
            raise KBDirectResolutionError(f"知识库 {kb_id}（{kb.name}）已归档")
        if not kb.active_index_revision_id:
            raise KBDirectResolutionError(
                f"知识库 {kb_id}（{kb.name}）尚无激活的索引修订"
            )

        primary = (
            await self.session.execute(
                select(KnowledgeBaseCollection).where(
                    KnowledgeBaseCollection.knowledge_base_id == kb_id,
                    KnowledgeBaseCollection.index_revision_id == kb.active_index_revision_id,
                    KnowledgeBaseCollection.role == "primary",
                    KnowledgeBaseCollection.state == "ready",
                    KnowledgeBaseCollection.deleted_flag.is_(False),
                )
            )
        ).scalar_one_or_none()
        if primary is None:
            raise KBDirectResolutionError(f"知识库 {kb_id}（{kb.name}）尚无就绪的主 Collection")

        vector_db = await self.session.get(VectorDatabase, primary.vector_store_id)
        if vector_db is None or not vector_db.enabled:
            raise KBDirectResolutionError(
                f"知识库 {kb_id} 的向量数据库实例不可用（#{primary.vector_store_id}）"
            )

        embedding_provider = ""
        embedding_model = ""
        binding = (
            await self.session.execute(
                select(KnowledgeBaseModelBinding).where(
                    KnowledgeBaseModelBinding.knowledge_base_id == kb_id,
                    KnowledgeBaseModelBinding.role == "embedding",
                    KnowledgeBaseModelBinding.enabled.is_(True),
                )
            )
        ).scalar_one_or_none()
        if binding is not None:
            embed = await self.session.get(EmbeddingConfig, binding.embedding_config_id)
            if embed is not None:
                embedding_provider = embed.provider or ""
                embedding_model = embed.model_name or ""

        graph_store_id: int | None = None
        graph_namespace = ""
        graph_cfg = (
            await self.session.execute(
                select(KnowledgeBaseGraphConfig).where(
                    KnowledgeBaseGraphConfig.knowledge_base_id == kb_id
                )
            )
        ).scalar_one_or_none()
        if graph_cfg is not None and graph_cfg.enabled and graph_cfg.graph_store_id:
            store = await self.session.get(GraphStore, graph_cfg.graph_store_id)
            if store is not None and getattr(store, "enabled", True):
                graph_store_id = store.id
                graph_namespace = graph_cfg.namespace or ""

        secondary = [
            c.physical_collection_name
            for c in (
                await self.session.execute(
                    select(KnowledgeBaseCollection).where(
                        KnowledgeBaseCollection.knowledge_base_id == kb_id,
                        KnowledgeBaseCollection.role != "primary",
                        KnowledgeBaseCollection.state == "ready",
                        KnowledgeBaseCollection.deleted_flag.is_(False),
                    )
                )
            ).scalars()
            if c.physical_collection_name
        ]

        return DirectRetrievalUnit(
            knowledge_base_id=kb_id,
            knowledge_base_name=kb.name,
            vector_store_id=vector_db.id,
            provider=vector_db.provider or "",
            vector_db_name=vector_db.vector_db_name or "",
            collection_name=primary.physical_collection_name or "",
            collection_names=secondary,
            embedding_provider=embedding_provider,
            embedding_model=embedding_model,
            dimension=primary.dimension or 0,
            graph_store_id=graph_store_id,
            graph_namespace=graph_namespace,
            hybrid_support=getattr(vector_db, "hybrid_support", "none") or "none",
        )

    def snapshot(self, unit: DirectRetrievalUnit) -> dict[str, Any]:
        """兼容旧链路的资源快照结构（图谱路由等消费方）。"""
        return {
            "resources": {
                "vector_store_id": unit.vector_store_id,
                "graph_store_id": unit.graph_store_id,
            },
            "graph_namespace": unit.graph_namespace,
            "provider": unit.provider,
            "vector_db_name": unit.vector_db_name,
            "collection_name": unit.collection_name,
        }
