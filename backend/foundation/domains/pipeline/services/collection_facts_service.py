"""物理 Collection 事实源（阶段 4：kb_collection_metadata 登记表退役）。

集合的存在性 / 维度以「向量库实查 + 知识域 manifest」为准：

- 集合归属 KB（激活索引修订 ``collection_manifest`` 按 name 匹配，且 KB 直配
  向量库实例与 provider/vector_db_name 一致）→ 维度取 manifest 条目、嵌入
  信息取 ``knowledge_base_configs`` 绑定（→ ai_embedding_configs）；
  hybrid/parent_child 能力位读 ``hybrid_enabled`` / ``parent_child_enabled``
  （hybrid 同时门控向量库实例原生能力，与 KBDirectRetrievalResolver 同口径）。
- 无 KB 归属（评测自建等）→ 存在性与维度经向量库实查（集合策略
  ``get_collection``）；hybrid 按向量库实例能力（hybrid_support=native）、
  parent_child=False；嵌入信息无事实源（调用方按需报缺）。
"""

from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass
from typing import Any

from sqlalchemy import and_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import Session

from foundation.domains.ai_config.api import build_vector_config
from foundation.domains.ai_config.models.embedding_config import EmbeddingConfig
from foundation.domains.ai_config.models.vector_database import VectorDatabase
from foundation.domains.pipeline.models.kb_config import KnowledgeBaseConfig
from foundation.domains.pipeline.models.kb_index import KnowledgeIndexRevision
from foundation.domains.pipeline.models.knowledge_base import KnowledgeBase
from foundation.engine.provider.vector.collection.factory import (
    CollectionStrategyFactory,
)
from foundation.utils.datahub.collection_metadata_util import (
    build_collection_metadata_payload,
)

logger = logging.getLogger(__name__)


@dataclass
class CollectionFacts:
    """物理 Collection 解析结果（登记表退役后的事实拼装）。"""

    provider: str
    vector_db_name: str
    collection_name: str
    exists: bool = False
    kb_id: int | None = None
    dimension: int | None = None
    # 建集合距离度量（manifest 条目）；检索请求按它下发，None=引擎默认
    metric: str | None = None
    embedding_provider: str | None = None
    embedding_model: str | None = None
    embedding_model_name: str | None = None
    enable_hybrid_search: bool = False
    enable_parent_child: bool = False


def _manifest_entry(manifest: Any, collection_name: str) -> dict[str, Any] | None:
    """manifest 中命中集合名的条目（优先 state=ready）。"""
    ready: dict[str, Any] | None = None
    fallback: dict[str, Any] | None = None
    for entry in manifest or []:
        if isinstance(entry, dict) and entry.get("name") == collection_name:
            if entry.get("state") == "ready":
                ready = ready or entry
            else:
                fallback = fallback or entry
    return ready or fallback


def _kb_facts_stmt(provider: str, vector_db_name: str):
    """KB 归属事实查询：激活修订 manifest + 直配 cfg + 向量库/嵌入绑定。"""
    return (
        select(
            KnowledgeBase.id.label("kb_id"),
            KnowledgeIndexRevision.collection_manifest.label("manifest"),
            KnowledgeBaseConfig.hybrid_enabled.label("hybrid_enabled"),
            KnowledgeBaseConfig.parent_child_enabled.label("parent_child_enabled"),
            VectorDatabase.hybrid_support.label("hybrid_support"),
            EmbeddingConfig.provider.label("embedding_provider"),
            EmbeddingConfig.model_name.label("embedding_model"),
            EmbeddingConfig.model_display_name.label("embedding_model_name"),
        )
        .join(
            KnowledgeIndexRevision,
            KnowledgeIndexRevision.id == KnowledgeBase.active_index_revision_id,
        )
        .join(
            KnowledgeBaseConfig,
            KnowledgeBaseConfig.knowledge_base_id == KnowledgeBase.id,
        )
        .join(
            VectorDatabase,
            VectorDatabase.id == KnowledgeBaseConfig.vector_database_id,
        )
        .join(
            EmbeddingConfig,
            EmbeddingConfig.id == KnowledgeBaseConfig.embedding_config_id,
            isouter=True,
        )
        .where(
            KnowledgeBase.deleted_flag.is_(False),
            VectorDatabase.provider == provider,
            VectorDatabase.vector_db_name == vector_db_name,
        )
        .order_by(KnowledgeBase.id)
    )


def _facts_from_kb_row(row: Any, provider: str, vector_db_name: str, name: str) -> CollectionFacts:
    entry = _manifest_entry(row.manifest, name)
    if entry is None:
        return CollectionFacts(
            provider=provider, vector_db_name=vector_db_name, collection_name=name
        )
    hybrid_native = (getattr(row, "hybrid_support", "none") or "none") == "native"
    return CollectionFacts(
        provider=provider,
        vector_db_name=vector_db_name,
        collection_name=name,
        exists=True,
        kb_id=int(row.kb_id),
        dimension=int(entry.get("dimension") or 0) or None,
        metric=entry.get("metric") or None,
        embedding_provider=getattr(row, "embedding_provider", None),
        embedding_model=getattr(row, "embedding_model", None),
        embedding_model_name=getattr(row, "embedding_model_name", None),
        enable_hybrid_search=bool(row.hybrid_enabled) and hybrid_native,
        enable_parent_child=bool(row.parent_child_enabled),
    )


def _vector_db_sync(db: Session, provider: str, vector_db_name: str) -> VectorDatabase | None:
    return (
        db.execute(
            select(VectorDatabase).where(
                and_(
                    VectorDatabase.provider == provider,
                    VectorDatabase.vector_db_name == vector_db_name,
                )
            )
        )
        .scalars()
        .first()
    )


def _instance_hybrid(vdb: VectorDatabase | None) -> bool:
    """无 KB 归属集合的 hybrid 能力位：向量库实例原生能力。"""
    return bool(vdb is not None and (vdb.hybrid_support or "none") == "native")


def resolve_ingest_hybrid_flag(
    db: Session, provider: str, vector_db_name: str, collection_name: str
) -> bool:
    """入库链（同步会话）的稀疏写入开关。

    KB 归属 → ``hybrid_enabled`` 门控实例原生能力；无归属 → 实例原生能力
    （策略插入侧按集合 schema 自守卫：无稀疏字段时不写稀疏列）。
    """
    for row in db.execute(_kb_facts_stmt(provider, vector_db_name)):
        if _manifest_entry(row.manifest, collection_name) is not None:
            hybrid_native = (getattr(row, "hybrid_support", "none") or "none") == "native"
            return bool(row.hybrid_enabled) and hybrid_native
    return _instance_hybrid(_vector_db_sync(db, provider, vector_db_name))


class CollectionFactsService:
    """异步事实源服务：集合能力位 / 归属 / 维度解析（QA 与集合视图消费）。"""

    def __init__(self, session: AsyncSession):
        self.session = session

    async def _kb_rows(self, provider: str, vector_db_name: str) -> list[Any]:
        return (await self.session.execute(_kb_facts_stmt(provider, vector_db_name))).all()

    async def _vector_db(self, provider: str, vector_db_name: str) -> VectorDatabase | None:
        return (
            (
                await self.session.execute(
                    select(VectorDatabase).where(
                        and_(
                            VectorDatabase.provider == provider,
                            VectorDatabase.vector_db_name == vector_db_name,
                        )
                    )
                )
            )
            .scalars()
            .first()
        )

    async def resolve(
        self, provider: str, vector_db_name: str, collection_name: str
    ) -> CollectionFacts:
        """单个集合事实解析（KB 归属优先；无归属时向量库实查存在性/维度）。"""
        facts_map = await self.resolve_many(provider, vector_db_name, [collection_name])
        return facts_map.get(
            collection_name,
            CollectionFacts(
                provider=provider, vector_db_name=vector_db_name, collection_name=collection_name
            ),
        )

    async def resolve_many(
        self,
        provider: str,
        vector_db_name: str,
        collection_names: list[str],
        *,
        live_check: bool = True,
    ) -> dict[str, CollectionFacts]:
        """批量解析。live_check=False 时跳过向量库实查（集合列表场景条目
        本身来自向量库，无需回查），未命中 KB 归属的集合仅补实例能力位。"""
        names = [name for name in collection_names if name]
        facts_map: dict[str, CollectionFacts] = {}
        vdb: VectorDatabase | None = None
        for row in await self._kb_rows(provider, vector_db_name):
            for name in names:
                if name in facts_map:
                    continue
                facts = _facts_from_kb_row(row, provider, vector_db_name, name)
                if facts.exists:
                    facts_map[name] = facts

        pending = [name for name in names if name not in facts_map]
        if not pending:
            return facts_map
        vdb = await self._vector_db(provider, vector_db_name)
        for name in pending:
            facts_map[name] = CollectionFacts(
                provider=provider,
                vector_db_name=vector_db_name,
                collection_name=name,
                enable_hybrid_search=_instance_hybrid(vdb),
                enable_parent_child=False,
            )

        if not live_check:
            return facts_map

        # 无 KB 归属：向量库实查存在性与维度（连不上按不存在处理并告警）
        strategy = None
        if vdb is not None and vdb.enable:
            try:
                strategy = CollectionStrategyFactory.get_strategy(
                    vdb.engine_type, build_vector_config(vdb)
                )
            except Exception as exc:  # noqa: BLE001 — 实查失败不阻断解析
                logger.warning(
                    "[集合事实] 获取向量库策略失败 provider=%s vdb=%s 错误=%s",
                    provider, vector_db_name, exc,
                )
        if strategy is None:
            return facts_map
        for name in pending:
            facts = facts_map[name]
            try:
                info = await asyncio.to_thread(strategy.get_collection, name)
            except Exception as exc:  # noqa: BLE001
                logger.warning(
                    "[集合事实] 向量库实查失败（按无归属不存在处理）collection=%s 错误=%s",
                    name, exc,
                )
                continue
            if info is not None:
                facts.exists = True
                facts.dimension = int(getattr(info, "dimension", 0) or 0) or None
        return facts_map

    async def is_parent_child_enabled(
        self, provider: str, vector_db_name: str, collection_name: str
    ) -> bool:
        """父子切块能力位（查询热路径：仅 KB 归属判定，不做向量库实查）。"""
        facts_map = await self.resolve_many(
            provider, vector_db_name, [collection_name], live_check=False
        )
        facts = facts_map.get(collection_name)
        return bool(facts is not None and facts.enable_parent_child)

    async def attach_embedding_usage(
        self, collections: list[Any], provider: str, vector_db_name: str
    ) -> None:
        """为集合详情/列表补嵌入模型使用信息（旧登记表 attach 的等价口径）。

        仅 KB 归属集合并已绑定嵌入配置时填充 ``embedding_models_used`` 与
        ``recommended_query_model``；其余集合保持策略层原样。
        """
        names = [getattr(item, "name", None) for item in collections]
        facts_map = await self.resolve_many(
            provider, vector_db_name, [n for n in names if n], live_check=False
        )
        for item in collections:
            facts = facts_map.get(getattr(item, "name", None))
            if facts is None or not facts.embedding_provider or not facts.embedding_model:
                continue
            payload = build_collection_metadata_payload(
                provider=facts.provider,
                vector_db_name=facts.vector_db_name,
                collection_name=facts.collection_name,
                embedding_provider=facts.embedding_provider,
                embedding_model=facts.embedding_model,
                embedding_model_name=facts.embedding_model_name,
                dimension=int(facts.dimension or 0),
                updated_at=None,
            )
            primary = payload["embedding_models"]["primary"]
            item.embedding_models_used = payload["embedding_models"]
            item.recommended_query_model = {
                **primary,
                "reason": "此 Collection 中的向量使用此模型生成",
            }
