"""知识库资源路由解析服务（资源绑定改造 Phase 2 核心）。

给定 ``knowledge_base_id`` 唯一解析：
  加工/图谱运行时版本 → 角色资源（嵌入模型、向量存储实例、图存储实例…）
  → 主 Collection（含 vector_store_id）→ ResolvedKnowledgeBaseRuntime。

下游（文档加工 Worker、问答检索、评测、图链路）只消费解析结果快照，
不再读取环境变量或全局默认配置。
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from typing import Any

from sqlmodel import Session, select

from foundation.domains.ai_config.services.runtime_resolver import (
    GraphStoreRuntimeResolver,
    RuntimeProfileResolver,
    RuntimeResolutionError,
    VectorStoreRuntimeResolver,
)
from foundation.domains.pipeline.models.collection_metadata import CollectionMetadata
from foundation.domains.pipeline.models.knowledge_base import (
    KnowledgeBase,
    KnowledgeBaseCollection,
)



async def _exec_first(session: Any, stmt: Any):
    """兼容同步 Session（.exec）与 SQLAlchemy AsyncSession（await .execute）。"""
    if hasattr(session, "exec") and not session.__class__.__name__ == "AsyncSession":
        return session.exec(stmt).first()
    result = await session.execute(stmt)
    return result.scalars().first()


async def _exec_all(session: Any, stmt: Any):
    if hasattr(session, "exec") and not session.__class__.__name__ == "AsyncSession":
        return session.exec(stmt).all()
    result = await session.execute(stmt)
    return result.scalars().all()


class KnowledgeBaseResolutionError(RuntimeResolutionError):
    """知识库资源解析失败。"""


@dataclass
class ResolvedKnowledgeBaseRuntime:
    knowledge_base_id: int
    name: str
    status: str
    ingest_runtime_version_id: int | None
    graph_runtime_version_id: int | None
    graph_namespace: str | None
    runtime_fingerprint: str | None
    ingest_runtime: Any | None = None       # ResolvedRuntimeProfile（knowledge_ingest）
    graph_runtime: Any | None = None        # ResolvedRuntimeProfile（knowledge_graph）
    primary_collection: CollectionMetadata | None = None
    primary_vector_store_id: int | None = None
    auxiliary_collections: list[CollectionMetadata] = field(default_factory=list)
    settings: dict[str, Any] = field(default_factory=dict)

    # ---- 便捷访问：角色资源 ----
    def vector_store(self):
        if self.ingest_runtime is None:
            return None
        return self.ingest_runtime.resource("vector_store")

    def embedding(self):
        if self.ingest_runtime is None:
            return None
        return self.ingest_runtime.resource("embedding")

    def graph_store(self):
        if self.graph_runtime is None:
            return None
        return self.graph_runtime.resource("graph_store")

    def snapshot(self) -> dict[str, Any]:
        """执行快照：任务/会话/评测 Run 持久化此结构，执行器只消费快照。"""
        return {
            "knowledge_base_id": self.knowledge_base_id,
            "ingest_runtime_version_id": self.ingest_runtime_version_id,
            "graph_runtime_version_id": self.graph_runtime_version_id,
            "graph_namespace": self.graph_namespace,
            "runtime_fingerprint": self.runtime_fingerprint,
            "resources": {
                "vector_store_id": self.vector_store().id if self.vector_store() else None,
                "embedding_config_id": self.embedding().id if self.embedding() else None,
                "graph_store_id": self.graph_store().id if self.graph_store() else None,
            },
            "primary_collection": (
                {
                    "id": self.primary_collection.id,
                    "collection_name": self.primary_collection.collection_name,
                    "vector_db_name": self.primary_collection.vector_db_name,
                    "provider": self.primary_collection.provider,
                    "dimension": self.primary_collection.dimension,
                }
                if self.primary_collection
                else None
            ),
            "auxiliary_collection_ids": [c.id for c in self.auxiliary_collections],
            "settings": self.settings,
        }


def compute_runtime_fingerprint(
    embedding_config_id: int | None,
    embedding_model: str | None,
    dimension: int | None,
    distance_metric: str | None,
    vector_store_id: int | None,
    collection_schema_version: str | None,
    chunking_profile_version: str | None,
    hybrid: bool,
    parent_child: str | None,
) -> str:
    """兼容性指纹（方案 §4.2 字段集）；sha256 前 32 位十六进制。"""
    payload = json.dumps(
        {
            "embedding_config_id": embedding_config_id,
            "embedding_model_revision": embedding_model,
            "dimension": dimension,
            "distance_metric": distance_metric,
            "vector_store_id": vector_store_id,
            "collection_schema_version": collection_schema_version,
            "chunking_profile_version": chunking_profile_version,
            "hybrid_sparse": hybrid,
            "parent_child": parent_child,
        },
        sort_keys=True,
        ensure_ascii=False,
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:32]


class KnowledgeBaseRuntimeService:
    """知识库 → 运行时方案/资源/Collection 的唯一解析入口。"""

    def __init__(self, session: Session):
        self._session = session
        self._profile_resolver = RuntimeProfileResolver(session)

    async def get_kb(self, knowledge_base_id: int) -> KnowledgeBase:
        kb = await _exec_first(
            self._session,
            select(KnowledgeBase).where(
                KnowledgeBase.id == knowledge_base_id,
                KnowledgeBase.deleted_flag == False,  # noqa: E712
            ),
        )
        if kb is None:
            raise KnowledgeBaseResolutionError(f"知识库不存在: {knowledge_base_id}")
        return kb

    async def resolve(self, knowledge_base_id: int, *, require_ingest: bool = True) -> ResolvedKnowledgeBaseRuntime:
        kb = await self.get_kb(knowledge_base_id)
        resolved = ResolvedKnowledgeBaseRuntime(
            knowledge_base_id=kb.id,
            name=kb.name,
            status=kb.status,
            ingest_runtime_version_id=kb.ingest_runtime_version_id,
            graph_runtime_version_id=kb.graph_runtime_version_id,
            graph_namespace=kb.graph_namespace,
            runtime_fingerprint=kb.runtime_fingerprint,
            settings=dict(kb.settings or {}),
        )
        if kb.ingest_runtime_version_id:
            resolved.ingest_runtime = await self._profile_resolver.resolve(kb.ingest_runtime_version_id)
        elif require_ingest:
            raise KnowledgeBaseResolutionError(
                f"知识库 {knowledge_base_id}（{kb.name}）未绑定数据加工运行时，"
                "请先在运行时与资源页完成绑定或迁移"
            )
        if kb.graph_runtime_version_id:
            resolved.graph_runtime = await self._profile_resolver.resolve(kb.graph_runtime_version_id)
        (resolved.primary_collection, resolved.primary_vector_store_id, resolved.auxiliary_collections) = (
            await self._resolve_collections(kb)
        )
        # 一致性：主 Collection 必须位于加工运行时 vector_store 角色绑定的实例
        if resolved.primary_collection and resolved.ingest_runtime is not None:
            store = resolved.vector_store()
            if store is not None:
                col_store_id = resolved.primary_vector_store_id
                if col_store_id is not None and col_store_id != store.id:
                    raise KnowledgeBaseResolutionError(
                        f"知识库 {kb.id} 主 Collection 所在向量存储（#{col_store_id}）"
                        f"与加工运行时绑定的向量存储（#{store.id}）不一致"
                    )
        return resolved

    async def _resolve_collections(self, kb: KnowledgeBase):
        bindings = await _exec_all(
            self._session,
            select(KnowledgeBaseCollection).where(
                KnowledgeBaseCollection.knowledge_base_id == kb.id,
                KnowledgeBaseCollection.deleted_flag == False,  # noqa: E712
            ),
        )
        primary = next((b for b in bindings if b.is_primary and b.role == "primary"), None)
        auxiliary: list[CollectionMetadata] = []
        primary_meta = None
        primary_vector_store_id = None
        for binding in bindings:
            meta = await _exec_first(
                self._session,
                select(CollectionMetadata).where(
                    CollectionMetadata.id == binding.collection_metadata_id,
                    CollectionMetadata.deleted_flag == False,  # noqa: E712
                ),
            )
            if meta is None:
                continue
            if binding is primary:
                primary_meta = meta
                primary_vector_store_id = getattr(binding, "vector_store_id", None)
            else:
                auxiliary.append(meta)
        return primary_meta, primary_vector_store_id, auxiliary

    async def bind(
        self,
        knowledge_base_id: int,
        *,
        ingest_runtime_version_id: int | None = None,
        graph_runtime_version_id: int | None = None,
        graph_namespace: str | None = None,
        runtime_fingerprint: str | None = None,
    ) -> KnowledgeBase:
        """写入/替换运行时绑定（创建与迁移路径专用）。

        数据契约约束：已存在文档资产的知识库禁止直接改写加工运行时绑定
        （只能走运行时迁移流程，Phase 5+ 提供迁移任务后放开校验）。
        """
        kb = await self.get_kb(knowledge_base_id)
        if ingest_runtime_version_id is not None:
            profile = await self._profile_resolver.resolve(ingest_runtime_version_id)
            if profile.scope != "knowledge_ingest":
                raise KnowledgeBaseResolutionError(
                    f"加工运行时版本 {ingest_runtime_version_id} 的 scope 为 {profile.scope!r}，"
                    "应为 knowledge_ingest"
                )
            kb.ingest_runtime_version_id = ingest_runtime_version_id
        if graph_runtime_version_id is not None:
            profile = await self._profile_resolver.resolve(graph_runtime_version_id)
            if profile.scope != "knowledge_graph":
                raise KnowledgeBaseResolutionError(
                    f"图谱运行时版本 {graph_runtime_version_id} 的 scope 为 {profile.scope!r}，"
                    "应为 knowledge_graph"
                )
            kb.graph_runtime_version_id = graph_runtime_version_id
            if graph_namespace:
                kb.graph_namespace = graph_namespace
            elif not kb.graph_namespace:
                kb.graph_namespace = f"kb_{kb.id}_graph"
        if runtime_fingerprint is not None:
            kb.runtime_fingerprint = runtime_fingerprint
        self._session.add(kb)
        self._session.commit()
        self._session.refresh(kb)
        return kb

    # ---- 图链路快捷解析：graph_store_id + config（替代 'neo4j' 默认） ----
    async def resolve_graph_target(
        self, knowledge_base_id: int
    ) -> tuple[Any, dict[str, Any], str]:
        """返回 (图存储实例行, 策略 config, graph_namespace)。"""
        resolved = await self.resolve(knowledge_base_id, require_ingest=False)
        store = resolved.graph_store()
        if store is None:
            raise KnowledgeBaseResolutionError(
                f"知识库 {knowledge_base_id} 未绑定图谱运行时（graph_runtime_version_id 为空）"
            )
        namespace = resolved.graph_namespace or f"kb_{knowledge_base_id}_graph"
        return store, GraphStoreRuntimeResolver.build_config(store), namespace

    # ---- 向量链路快捷解析 ----
    async def resolve_vector_target(
        self, knowledge_base_id: int
    ) -> tuple[Any, dict[str, Any], CollectionMetadata]:
        """返回 (向量存储实例行, 策略 config, 主 Collection 元数据)。"""
        resolved = await self.resolve(knowledge_base_id)
        store = resolved.vector_store()
        if store is None:
            raise KnowledgeBaseResolutionError(
                f"知识库 {knowledge_base_id} 的加工运行时缺少 vector_store 角色绑定"
            )
        if resolved.primary_collection is None:
            raise KnowledgeBaseResolutionError(
                f"知识库 {knowledge_base_id} 尚无主 Collection"
            )
        return store, VectorStoreRuntimeResolver.build_config(store), resolved.primary_collection
