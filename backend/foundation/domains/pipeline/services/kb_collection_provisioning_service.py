"""KB 物理 Collection 懒建与修订激活（Weknora 直配模式 · 方案 §6）。

- 物理 Collection 在首个可索引文档进入时懒创建：创建 KB 只建立逻辑
  KB 与完整配置，不提前占用向量库资源；
- 物理名/维度/度量/混合/父子全部取自索引修订快照（不可变合同）；
- 过渡桥接：同一 ``knowledge_base_collections`` 行同时携带
  ``collection_metadata_id``（旧 QA 读路径）与 ``index_revision_id``
  （新链路），Wave D 删除旧列后仅剩新口径。
"""

from __future__ import annotations

import logging
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from foundation.domains.ai_config.models.vector_database import VectorDatabase
from foundation.domains.ai_config.services.vector_runtime import build_vector_config
from foundation.domains.pipeline.models.kb_config import (
    KnowledgeBaseIndexConfig,
    KnowledgeBaseModelBinding,
)
from foundation.domains.pipeline.models.kb_index import KnowledgeIndexRevision
from foundation.domains.pipeline.models.knowledge_base import (
    KnowledgeBase,
    KnowledgeBaseCollection,
)
from foundation.domains.pipeline.schemas.req.collection_req import CollectionCreate
from foundation.domains.pipeline.services.collection_resource_service import (
    CollectionMetadataService,
)
from foundation.engine.provider.vector.collection.factory import CollectionStrategyFactory

logger = logging.getLogger(__name__)

#: 物理命名模板（CollectionCreate 约束：3-32 字符、字母数字下划线连字符）
PHYSICAL_NAME_TEMPLATE = "kb_{kb_id}_r{revision}_primary"


def _utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


class KBProvisioningError(RuntimeError):
    """懒建/激活失败（资源缺失或向量库侧创建失败）。"""


class KBCollectionProvisioningService:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def target_revision(self, kb: KnowledgeBase) -> KnowledgeIndexRevision:
        """文档应写入的修订：active 优先，否则最新修订（首个修订构建期）。"""
        if kb.active_index_revision_id:
            rev = await self.session.get(KnowledgeIndexRevision, kb.active_index_revision_id)
            if rev is not None:
                return rev
        rows = (
            await self.session.execute(
                select(KnowledgeIndexRevision)
                .where(KnowledgeIndexRevision.knowledge_base_id == kb.id)
                .order_by(KnowledgeIndexRevision.revision.desc())
                .limit(1)
            )
        ).scalars().all()
        if not rows:
            raise KBProvisioningError(f"知识库 {kb.id} 没有可用的索引修订")
        return rows[0]

    async def ensure_primary_collection(self, kb_id: int) -> KnowledgeBaseCollection:
        """确保目标修订的 primary 物理 Collection 存在（幂等；首个可索引文档触发）。"""
        kb = await self.session.get(KnowledgeBase, kb_id)
        if kb is None or kb.deleted_flag:
            raise KBProvisioningError(f"知识库不存在：{kb_id}")
        revision = await self.target_revision(kb)

        existing = (
            await self.session.execute(
                select(KnowledgeBaseCollection).where(
                    KnowledgeBaseCollection.index_revision_id == revision.id,
                    KnowledgeBaseCollection.role == "primary",
                    KnowledgeBaseCollection.deleted_flag.is_(False),
                )
            )
        ).scalar_one_or_none()
        if existing is not None and existing.state == "ready":
            return existing

        index_cfg = (
            await self.session.execute(
                select(KnowledgeBaseIndexConfig).where(
                    KnowledgeBaseIndexConfig.knowledge_base_id == kb_id
                )
            )
        ).scalar_one_or_none()
        if index_cfg is None:
            raise KBProvisioningError(f"知识库 {kb_id} 缺少索引配置，无法懒建 Collection")

        embedding_binding = (
            await self.session.execute(
                select(KnowledgeBaseModelBinding).where(
                    KnowledgeBaseModelBinding.knowledge_base_id == kb_id,
                    KnowledgeBaseModelBinding.role == "embedding",
                )
            )
        ).scalar_one_or_none()
        if embedding_binding is None:
            raise KBProvisioningError(f"知识库 {kb_id} 缺少嵌入绑定，无法懒建 Collection")

        vector_db = await self.session.get(VectorDatabase, index_cfg.vector_database_id)
        if vector_db is None or not vector_db.enabled:
            raise KBProvisioningError(
                f"向量数据库实例不可用：{index_cfg.vector_database_id}"
            )

        from foundation.domains.ai_config.models.embedding_config import EmbeddingConfig

        embedding = await self.session.get(EmbeddingConfig, embedding_binding.embedding_config_id)
        dims = getattr(embedding, "dimensions", None) or []
        dimension = max(dims) if isinstance(dims, list) and dims else None
        if not dimension:
            raise KBProvisioningError("嵌入模型缺少正整数维度，无法懒建 Collection")

        physical_name = PHYSICAL_NAME_TEMPLATE.format(kb_id=kb_id, revision=revision.revision)
        index_snapshot = revision.index_config_snapshot or {}

        request = CollectionCreate(
            name=physical_name,
            description=f"知识库 {kb_id} 索引修订 r{revision.revision} 主 Collection（系统创建）",
            dimension=dimension,
            metric_type=index_cfg.distance_metric,
            parameters=dict(index_snapshot.get("index_params") or {}),
            embedding_provider=getattr(embedding, "provider", None),
            embedding_model=getattr(embedding, "model_name", None),
            enable_hybrid_search=bool(index_cfg.hybrid_enabled),
            enable_parent_child=bool(index_cfg.parent_child_enabled),
        )

        # 向量库侧创建（策略内含凭据链解析；失败即抛错，不留半建状态）
        strategy = CollectionStrategyFactory.get_strategy(
            vector_db.vector_db_name, build_vector_config(vector_db)
        )
        try:
            strategy.create_collection(request)
        except Exception as e:  # noqa: BLE001 - 向量库侧错误统一转领域错误
            raise KBProvisioningError(
                f"向量库侧创建 Collection 失败（{vector_db.vector_db_name}/{physical_name}）：{e}"
            ) from e

        # 桥接：登记 studio_collection_metadata（旧 QA 读路径，Wave D 移除）
        metadata_service = CollectionMetadataService(self.session)
        metadata = await metadata_service.upsert_collection_metadata(
            provider=vector_db.provider,
            vector_db_name=vector_db.vector_db_name,
            collection_name=physical_name,
            embedding_provider=request.embedding_provider or "",
            embedding_model=request.embedding_model or "",
            embedding_model_name=request.embedding_model,
            dimension=dimension,
            enable_hybrid_search=request.enable_hybrid_search,
            enable_parent_child=request.enable_parent_child,
        )

        if existing is not None:
            # 之前失败的行：复用并翻新
            existing.collection_metadata_id = metadata.id
            existing.vector_store_id = vector_db.id
            existing.physical_collection_name = physical_name
            existing.dimension = dimension
            existing.distance_metric = index_cfg.distance_metric
            existing.schema_snapshot = dict(index_snapshot.get("collection_schema") or {})
            existing.state = "ready"
            row = existing
        else:
            # 过渡桥接：metadata upsert 会按旧口径自动建 KB 绑定行（按 collection_metadata_id
            # 唯一）。若已存在则翻新该行补直配列，避免撞 uk_knowledge_base_collections_collection。
            bridge = (
                await self.session.execute(
                    select(KnowledgeBaseCollection).where(
                        KnowledgeBaseCollection.collection_metadata_id == metadata.id,
                        KnowledgeBaseCollection.deleted_flag.is_(False),
                    )
                )
            ).scalar_one_or_none()
            if bridge is not None:
                bridge.knowledge_base_id = kb_id
                bridge.role = "primary"
                bridge.is_primary = True
                bridge.vector_store_id = vector_db.id
                bridge.index_revision_id = revision.id
                bridge.physical_collection_name = physical_name
                bridge.dimension = dimension
                bridge.distance_metric = index_cfg.distance_metric
                bridge.schema_snapshot = dict(index_snapshot.get("collection_schema") or {})
                bridge.schema_fingerprint = revision.compatibility_fingerprint
                bridge.state = "ready"
                row = bridge
            else:
                row = KnowledgeBaseCollection(
                    knowledge_base_id=kb_id,
                    collection_metadata_id=metadata.id,
                    role="primary",
                    is_primary=True,
                    vector_store_id=vector_db.id,
                    index_revision_id=revision.id,
                    physical_collection_name=physical_name,
                    dimension=dimension,
                    distance_metric=index_cfg.distance_metric,
                    schema_snapshot=dict(index_snapshot.get("collection_schema") or {}),
                    schema_fingerprint=revision.compatibility_fingerprint,
                    state="ready",
                )
                self.session.add(row)
        await self.session.commit()
        await self.session.refresh(row)
        logger.info(
            "[直配] 懒建 Collection kb=%s revision=r%s → %s/%s（dim=%s metric=%s）",
            kb_id, revision.revision, vector_db.vector_db_name, physical_name,
            dimension, index_cfg.distance_metric,
        )
        return row

    async def activate_revision(self, kb_id: int, revision_id: int) -> KnowledgeIndexRevision:
        """激活修订：唯一 active（部分唯一索引兜底）+ 回填 kb.active_index_revision_id。"""
        kb = await self.session.get(KnowledgeBase, kb_id)
        revision = await self.session.get(KnowledgeIndexRevision, revision_id)
        if kb is None or revision is None or revision.knowledge_base_id != kb_id:
            raise KBProvisioningError(f"修订不属于知识库：kb={kb_id} revision={revision_id}")
        if revision.state in ("active",):
            return revision
        if revision.state not in ("validating", "provisioning", "building"):
            raise KBProvisioningError(f"修订状态 {revision.state} 不可激活")

        # 旧 active → retiring → retired
        if kb.active_index_revision_id:
            old = await self.session.get(KnowledgeIndexRevision, kb.active_index_revision_id)
            if old is not None and old.id != revision_id:
                old.state = "retired"
                old.retired_at = _utcnow()
        revision.state = "active"
        revision.activated_at = _utcnow()
        kb.active_index_revision_id = revision.id
        await self.session.commit()
        return revision
