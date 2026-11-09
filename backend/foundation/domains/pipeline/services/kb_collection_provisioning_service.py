"""KB 物理 Collection 懒建与修订激活（Weknora 直配模式 · 方案 §6）。

- 物理 Collection 在首个可索引文档进入时懒创建：创建 KB 只建立逻辑
  KB 与完整配置，不提前占用向量库资源；
- 物理名/维度/度量/混合/父子全部取自索引修订快照（不可变合同）；
- 物理 Collection 事实落在修订 ``collection_manifest`` JSONB（原
  ``knowledge_base_collections`` 行表已退役）：role=primary 条目即主集合，
  整体赋新值保证变更可见性；
- manifest 仅作缓存，存在性以**向量库实查**为准（``get_collection``）：
  manifest 标记 ready 但向量库缺失（外部删库/建后崩溃未落 manifest）时
  原地重建；创建前实查对账，创建抛错后复查一次以容忍并发 already-exists
  ——保证「上传成功 ⇒ 物理 Collection 在向量库中一定存在」；
- 阶段 4 起 ``kb_collection_metadata`` 登记桥接移除：集合能力位/维度/
  嵌入事实源为 manifest + 向量库实查（collection_facts_service）。
"""

from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from foundation.domains.ai_config.models.vector_database import VectorDatabase
from foundation.domains.ai_config.services.vector_runtime import build_vector_config
from foundation.domains.pipeline.models.kb_config import KnowledgeBaseConfig
from foundation.domains.pipeline.models.kb_index import KnowledgeIndexRevision
from foundation.domains.pipeline.models.knowledge_base import KnowledgeBase
from foundation.domains.pipeline.schemas.req.collection_req import CollectionCreate
from foundation.domains.pipeline.schemas.resp.collection_resp import CollectionInfo
from foundation.engine.provider.vector.collection.factory import (
    CollectionStrategyFactory,
)

logger = logging.getLogger(__name__)

#: 物理命名模板（CollectionCreate 约束：3-32 字符、字母数字下划线连字符）
PHYSICAL_NAME_TEMPLATE = "kb_{kb_id}_r{revision}_primary"


def _utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


class KBProvisioningError(RuntimeError):
    """懒建/激活失败（资源缺失或向量库侧创建失败）。"""


def _primary_entry(manifest: list[Any] | None) -> dict[str, Any] | None:
    """manifest 中 role=primary 的条目（无则 None）。"""
    for entry in manifest or []:
        if isinstance(entry, dict) and entry.get("role") == "primary":
            return entry
    return None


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

    async def _live_collection(self, vector_db: VectorDatabase, name: str) -> CollectionInfo | None:
        """向量库实查集合（实查为事实源；不存在与连接异常均返回 None，
        由后续创建失败路径兜底报错，避免把「查不到」误报为「已就绪」）。"""
        strategy = CollectionStrategyFactory.get_strategy(
            vector_db.engine_type, build_vector_config(vector_db)
        )
        try:
            return await asyncio.to_thread(strategy.get_collection, name)
        except Exception:
            return None

    async def ensure_primary_collection(self, kb_id: int) -> dict[str, Any]:
        """确保目标修订的 primary 物理 Collection 存在（幂等 + 实查自愈；首个可索引文档触发）。

        manifest 仅作缓存：ready 条目也向向量库实查，缺失即按修订合同
        原地重建（维度/度量沿用 manifest 冻结值）；创建前实查对账，创建
        抛错后复查一次以容忍并发 already-exists。返回 manifest 条目
        ``{role, name, dimension, metric, state, schema_fingerprint}``
        （同时持久化在 revision.collection_manifest）。
        """
        kb = await self.session.get(KnowledgeBase, kb_id)
        if kb is None or kb.deleted_flag:
            raise KBProvisioningError(f"知识库不存在：{kb_id}")
        revision = await self.target_revision(kb)

        manifest = list(revision.collection_manifest or [])
        existing = _primary_entry(manifest)

        cfg = await KnowledgeBaseConfig.get_for_kb(self.session, kb_id)
        if cfg is None:
            raise KBProvisioningError(f"知识库 {kb_id} 缺少索引配置，无法懒建 Collection")

        vector_db = await self.session.get(VectorDatabase, cfg.vector_database_id)
        if vector_db is None or not vector_db.enabled:
            raise KBProvisioningError(
                f"向量数据库实例不可用：{cfg.vector_database_id}"
            )

        from foundation.domains.ai_config.models.embedding_config import EmbeddingConfig
        from foundation.domains.pipeline.services.kb_direct_config_service import (
            embedding_default_dimension,
            embedding_supported_dimensions,
        )

        embedding = await self.session.get(EmbeddingConfig, cfg.embedding_config_id)
        manifest_ready = existing is not None and existing.get("state") == "ready"
        if manifest_ready:
            # 修订合同冻结值优先；向量库仍在 → 健康路径直接返回，
            # 缺失（外部删库/建后崩溃）→ 按同一合同原地重建
            dimension = int(existing["dimension"])
            metric = str(existing.get("metric") or cfg.distance_metric)
            physical_name = str(existing["name"])
            if await self._live_collection(vector_db, physical_name) is not None:
                return existing
            logger.warning(
                "[直配] manifest 标记 ready 但向量库缺失，原地重建 kb=%s revision=r%s → %s",
                kb_id, revision.revision, physical_name,
            )
        else:
            supported = embedding_supported_dimensions(embedding)
            if embedding is None or not supported:
                raise KBProvisioningError("嵌入模型缺少正整数维度，无法懒建 Collection")
            # 维度取配置显式选择的档位（config 保存时已校验在模型支持列表内），
            # 未显式选择时回落模型默认维度（model_config_extra.dimensions 优先）
            extras = cfg.model_binding_extras or {}
            chosen = (extras.get("embedding") or {}).get("dimension")
            dimension = int(chosen) if chosen in supported else embedding_default_dimension(embedding)
            metric = cfg.distance_metric
            physical_name = PHYSICAL_NAME_TEMPLATE.format(kb_id=kb_id, revision=revision.revision)

        index_snapshot = revision.index_config_snapshot or {}

        # 创建前实查对账：向量库已存在（并发已建/半建状态回填）则跳过创建
        live = await self._live_collection(vector_db, physical_name)
        if live is not None:
            live_dimension = getattr(live, "dimension", None)
            if live_dimension is not None and int(live_dimension) != dimension:
                raise KBProvisioningError(
                    f"物理 Collection 维度不符：{physical_name} 向量库维度 "
                    f"{live_dimension} ≠ 修订预期 {dimension}（拒绝写入错误 schema）"
                )
        else:
            request = CollectionCreate(
                name=physical_name,
                description=f"知识库 {kb_id} 索引修订 r{revision.revision} 主 Collection（系统创建）",
                dimension=dimension,
                metric_type=metric,
                parameters=dict(index_snapshot.get("index_params") or {}),
                embedding_provider=getattr(embedding, "provider", None),
                embedding_model=getattr(embedding, "model_name", None),
                enable_hybrid_search=bool(cfg.hybrid_enabled),
                enable_parent_child=bool(cfg.parent_child_enabled),
            )
            # 向量库侧创建（策略内含凭据链解析）；失败后复查一次——命中即
            # 并发竞争另一方已建成，仍缺失才升级为错误，不留半建状态
            strategy = CollectionStrategyFactory.get_strategy(
                vector_db.engine_type, build_vector_config(vector_db)
            )
            try:
                await asyncio.to_thread(strategy.create_collection, request)
            except Exception as e:
                if await self._live_collection(vector_db, physical_name) is None:
                    raise KBProvisioningError(
                        f"向量库侧创建 Collection 失败（{vector_db.vector_db_name}/{physical_name}）：{e}"
                    ) from e

        # manifest 条目：append/翻新 role=primary（JSONB 整体赋新值）
        entry: dict[str, Any] = {
            "role": "primary",
            "name": physical_name,
            "dimension": dimension,
            "metric": metric,
            "state": "ready",
            "schema_fingerprint": revision.compatibility_fingerprint,
        }
        replaced = False
        for i, item in enumerate(manifest):
            if isinstance(item, dict) and item.get("role") == "primary":
                manifest[i] = entry
                replaced = True
                break
        if not replaced:
            manifest.append(entry)
        revision.collection_manifest = manifest

        await self.session.commit()
        logger.info(
            "[直配] 懒建 Collection kb=%s revision=r%s → %s（%s/%s）（dim=%s metric=%s）",
            kb_id, revision.revision, vector_db.engine_type,
            vector_db.vector_db_name, physical_name,
            dimension, metric,
        )
        return entry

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
