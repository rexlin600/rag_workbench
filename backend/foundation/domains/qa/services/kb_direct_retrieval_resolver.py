"""知识库直配检索解析（Weknora 直配模式 · QA 主链）。

按 active Index Revision 解析检索单元：物理 Collection 定位（修订
``collection_manifest`` 的 role=primary 条目）、向量库/嵌入/图谱绑定
（单表 ``knowledge_base_configs``）——不读 RuntimeProfile、不做环境变量
fallback。

``RetrievalUnit`` 字段与旧解析器（KnowledgeBaseRuntimeService）对齐，
QA/图谱链路无感切换；旧链路仅作无 active 修订存量库的过渡兜底
（回填迁移完成后随 studio_*/runtime_profile 一并删除）。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from foundation.domains.ai_config.models.embedding_config import EmbeddingConfig
from foundation.domains.ai_config.models.graph_store import GraphStore
from foundation.domains.ai_config.models.vector_database import VectorDatabase
from foundation.domains.pipeline.models.kb_config import KnowledgeBaseConfig
from foundation.domains.pipeline.models.kb_index import KnowledgeIndexRevision
from foundation.domains.pipeline.models.knowledge_base import KnowledgeBase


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
    # 建集合时的距离度量（active 修订 manifest primary 条目）；检索请求必须
    # 与之一致——Milvus 按 metric 严格校验，误传 COSINE 会在 IP 集合上硬失败
    metric: str | None = None


def _ready_primary(manifest: list[Any] | None) -> dict[str, Any] | None:
    """manifest 中就绪的 primary 条目（role=primary 且 state=ready）。"""
    for entry in manifest or []:
        if (
            isinstance(entry, dict)
            and entry.get("role") == "primary"
            and entry.get("state") == "ready"
            and entry.get("name")
        ):
            return entry
    return None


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

        revision = await self.session.get(
            KnowledgeIndexRevision, kb.active_index_revision_id
        )
        if revision is None or revision.deleted_flag:
            raise KBDirectResolutionError(
                f"知识库 {kb_id}（{kb.name}）的激活索引修订不存在"
            )
        primary = _ready_primary(revision.collection_manifest)
        if primary is None:
            raise KBDirectResolutionError(f"知识库 {kb_id}（{kb.name}）尚无就绪的主 Collection")

        cfg = await KnowledgeBaseConfig.get_for_kb(self.session, kb_id)
        if cfg is None:
            raise KBDirectResolutionError(
                f"知识库 {kb_id}（{kb.name}）缺少直配配置（knowledge_base_configs）"
            )
        vector_db = await self.session.get(VectorDatabase, cfg.vector_database_id)
        if vector_db is None or not vector_db.enabled:
            raise KBDirectResolutionError(
                f"知识库 {kb_id} 的向量数据库实例不可用（#{cfg.vector_database_id}）"
            )

        embedding_provider = ""
        embedding_model = ""
        embed = await self.session.get(EmbeddingConfig, cfg.embedding_config_id)
        if embed is not None:
            embedding_provider = embed.provider or ""
            embedding_model = embed.model_name or ""

        graph_store_id: int | None = None
        graph_namespace = ""
        if cfg.graph_enabled and cfg.graph_store_id:
            store = await self.session.get(GraphStore, cfg.graph_store_id)
            if store is not None and getattr(store, "enabled", True):
                graph_store_id = store.id
                graph_namespace = cfg.graph_namespace or ""

        # 辅助集合：active 修订 manifest 中就绪的非 primary 条目
        secondary = [
            entry["name"]
            for entry in (revision.collection_manifest or [])
            if isinstance(entry, dict)
            and entry.get("role") != "primary"
            and entry.get("state") == "ready"
            and entry.get("name")
        ]

        # 混合检索能力位：配置开关（hybrid_enabled）门控向量库原生能力
        db_hybrid = getattr(vector_db, "hybrid_support", "none") or "none"
        hybrid_support = db_hybrid if cfg.hybrid_enabled else "none"

        return DirectRetrievalUnit(
            knowledge_base_id=kb_id,
            knowledge_base_name=kb.name,
            vector_store_id=vector_db.id,
            provider=vector_db.provider or "",
            vector_db_name=vector_db.vector_db_name or "",
            collection_name=primary["name"],
            collection_names=secondary,
            embedding_provider=embedding_provider,
            embedding_model=embedding_model,
            dimension=int(primary.get("dimension") or 0),
            graph_store_id=graph_store_id,
            graph_namespace=graph_namespace,
            hybrid_support=hybrid_support,
            metric=primary.get("metric") or None,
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
