"""知识库物理删除服务（DELETE /knowledge-bases/{kb_id} 的执行体）。

与"软删过滤 deleted_flag"的旧语义彻底区分：本服务执行**硬删除**，一次性
清掉知识库在 DB 与外部系统中的全部数据——向量 Collection、图谱数据、
源文件存储、文档/版本/Attempt/索引修订/直配配置/任务队列/图谱缓存。

两阶段、可安全重试：

1. 外部清理（先于任何 DB 删除；任一失败即整体中止，数据原样保留可重试）：
   - 向量集合：全部修订 manifest 条目名 + 规范名兜底
     ``kb_{kb_id}_r{rev}_primary``；待清实例 = 当前绑定实例 ∪ 历史 Attempt
     快照中出现过的实例（覆盖换过向量库的 KB）；
   - 图谱数据：按 KB 绑定图存储实例解析运行时配置（不沿用 cleanup.py 的
     硬编码空配置 neo4j），按集合名与 graph_namespace 清作用域；
   - 存储文件：``document_versions.storage_locations`` 枚举，驱动幂等删除
     （驱动 delete 语义：不存在不报错）。
2. DB 硬删（单事务，显式按依赖序、不依赖 DB 级联——sqlite 测试库默认
   不执行外键）：attempts → operations → versions → documents →
   revisions → configs → kb 行 → 任务队列行 → 图谱抽取缓存 → 图谱
   schema 词条。

留白（无 FK、按值引用，属用户级配置，不随 KB 删除）：
``qa_configs.knowledge_base``、``eval_runs.collection_config``。
"""

from __future__ import annotations

import asyncio
import logging
from typing import Any

from sqlalchemy import delete as sa_delete
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

logger = logging.getLogger(__name__)

_PHYSICAL_NAME_TEMPLATE = "kb_{kb_id}_r{revision}_primary"


class KBNotFoundError(RuntimeError):
    """知识库不存在或已删除（→ 404）。"""


class KBDeleteError(RuntimeError):
    """删除前置校验失败或外部清理失败（→ 409，消息可直接给用户）。"""


class KBDeleteService:
    def __init__(self, session: AsyncSession):
        self.session = session

    # ===================== 入口 =====================

    async def delete_kb(self, kb_id: int) -> dict[str, Any]:
        from foundation.domains.pipeline.models.knowledge_base import KnowledgeBase

        kb = await self.session.get(KnowledgeBase, kb_id)
        if kb is None or kb.deleted_flag:
            raise KBNotFoundError(f"知识库不存在: {kb_id}")

        await self._guard_no_active_jobs(kb_id)

        # ── 资产盘点（DB 只读，供外部清理与后续硬删共用）──────────────
        revisions = (
            await self.session.execute(
                select(_revision_model()).where(
                    _revision_model().knowledge_base_id == kb_id
                )
            )
        ).scalars().all()
        collection_names = self._collection_names(kb_id, revisions)

        documents = (
            await self.session.execute(
                select(_document_model()).where(
                    _document_model().knowledge_base_id == kb_id
                )
            )
        ).scalars().all()
        doc_ids = [d.id for d in documents]

        versions: list[Any] = []
        if doc_ids:
            versions = (
                await self.session.execute(
                    select(_version_model()).where(
                        _version_model().document_id.in_(doc_ids)
                    )
                )
            ).scalars().all()

        cfg = (
            await self.session.execute(
                select(_kb_config_model()).where(
                    _kb_config_model().knowledge_base_id == kb_id
                )
            )
        ).scalar_one_or_none()

        vector_db_rows = await self._resolve_vector_dbs(cfg, versions)
        graph_target = await self._resolve_graph_target(cfg)
        file_groups = self._group_file_locations(versions)

        # ── 阶段 1：外部清理（任一失败即中止，DB 未动）────────────────
        failures: list[str] = []
        failures += await self._purge_vector_collections(vector_db_rows, collection_names)
        failures += await self._purge_graph(graph_target, collection_names, cfg)
        failures += await self._purge_files(file_groups)
        if failures:
            raise KBDeleteError(
                "外部数据清理失败，已中止删除（可修复后重试）：\n- " + "\n- ".join(failures[:10])
            )

        # ── 阶段 2：DB 硬删（单事务）────────────────────────────────
        summary = await self._hard_delete_rows(
            kb_id, doc_ids=doc_ids, version_ids=[v.id for v in versions],
            collection_names=collection_names,
        )
        logger.warning(
            "[KB删除] 知识库 %s（%s）已物理删除：%s",
            kb_id, kb.name, summary,
        )
        return summary

    # ===================== 前置守卫 =====================

    async def _guard_no_active_jobs(self, kb_id: int) -> None:
        """存在排队/在跑任务时拒绝删除（避免与 worker 并发写同一 KB）。"""
        job_ids = await self._kb_job_ids(kb_id, statuses=("queued", "running"))
        if job_ids:
            raise KBDeleteError(
                "知识库存在排队中/执行中的加工任务，请先取消任务后再删除"
            )

    async def _kb_job_ids(
        self, kb_id: int, statuses: tuple[str, ...] | None = None
    ) -> list[str]:
        """params.knowledge_base_id 命中该 KB 的任务 id（取回后过滤，跨方言稳）。"""
        from foundation.domains.pipeline.models.pipeline_job import PipelineJob

        stmt = select(PipelineJob).where(PipelineJob.params.is_not(None))
        if statuses:
            stmt = stmt.where(PipelineJob.status.in_(statuses))
        rows = (await self.session.execute(stmt)).scalars().all()
        return [
            row.id
            for row in rows
            if (row.params or {}).get("knowledge_base_id") in (kb_id, str(kb_id))
        ]

    # ===================== 资产盘点 =====================

    @staticmethod
    def _collection_names(kb_id: int, revisions: list[Any]) -> list[str]:
        """全部物理集合名：manifest 条目 + 规范名兜底（manifest 缺_entries 时）。"""
        names: list[str] = []
        for rev in revisions:
            for entry in rev.collection_manifest or []:
                if isinstance(entry, dict) and entry.get("name"):
                    names.append(str(entry["name"]))
            names.append(
                _PHYSICAL_NAME_TEMPLATE.format(kb_id=kb_id, revision=rev.revision)
            )
        return list(dict.fromkeys(names))

    async def _resolve_vector_dbs(
        self, cfg: Any, versions: list[Any]
    ) -> list[Any]:
        """当前绑定实例 ∪ 历史 Attempt 快照中出现过的实例（换过库的 KB）。"""
        from foundation.domains.ai_config.models.vector_database import VectorDatabase

        rows: dict[int, Any] = {}
        if cfg is not None and cfg.vector_database_id:
            row = await self.session.get(VectorDatabase, cfg.vector_database_id)
            if row is not None:
                rows[row.id] = row

        version_ids = [v.id for v in versions]
        if version_ids:
            snaps = (
                await self.session.execute(
                    select(_attempt_model().resource_snapshot).where(
                        _attempt_model().document_version_id.in_(version_ids)
                    )
                )
            ).scalars().all()
            historic_names = {
                str(((snap or {}).get("collection") or {}).get("vector_db_name"))
                for snap in snaps
                if ((snap or {}).get("collection") or {}).get("vector_db_name")
            }
            for name in historic_names:
                matches = (
                    await self.session.execute(
                        select(VectorDatabase).where(VectorDatabase.vector_db_name == name)
                    )
                ).scalars().all()
                for row in matches:
                    rows.setdefault(row.id, row)
        return list(rows.values())

    async def _resolve_graph_target(self, cfg: Any) -> tuple[str, dict[str, Any]] | None:
        """KB 绑定图存储的运行时 (engine_type, config)；未启用/实例缺失返回 None。"""
        if cfg is None or not cfg.graph_enabled or not cfg.graph_store_id:
            return None
        from foundation.domains.ai_config.models.graph_store import GraphStore
        from foundation.domains.ai_config.services.runtime_resolver import (
            GraphStoreRuntimeResolver,
        )

        store = await self.session.get(GraphStore, cfg.graph_store_id)
        if store is None:
            logger.warning("[KB删除] 绑定图存储实例 %s 已不存在，跳过图谱清理", cfg.graph_store_id)
            return None
        config = GraphStoreRuntimeResolver.build_config(store)
        return GraphStoreRuntimeResolver.engine_type(store), config

    @staticmethod
    def _group_file_locations(versions: list[Any]) -> dict[int, list[str]]:
        """storage_locations → {storage_instance_id: [object_key, ...]}（去重保序）。"""
        groups: dict[int, list[str]] = {}
        for version in versions:
            for loc in version.storage_locations or []:
                key = loc.get("object_key")
                if not key:
                    continue
                instance_id = int(loc.get("storage_instance_id") or 0)
                keys = groups.setdefault(instance_id, [])
                if key not in keys:
                    keys.append(key)
        return groups

    # ===================== 阶段 1：外部清理 =====================

    async def _purge_vector_collections(
        self, vector_db_rows: list[Any], collection_names: list[str]
    ) -> list[str]:
        if not vector_db_rows or not collection_names:
            return []
        from foundation.domains.ai_config.services.vector_runtime import build_vector_config
        from foundation.engine.provider.vector.collection.factory import (
            CollectionStrategyFactory,
        )

        failures: list[str] = []
        for row in vector_db_rows:
            try:
                strategy = CollectionStrategyFactory.get_strategy(
                    row.engine_type, build_vector_config(row)
                )
            except Exception as exc:
                failures.append(f"向量库 {row.vector_db_name} 适配器不可用：{exc}")
                continue
            for name in collection_names:
                try:
                    await asyncio.to_thread(strategy.delete_collection, name)
                except Exception as exc:
                    failures.append(f"向量集合 {row.vector_db_name}/{name} 删除失败：{exc}")
        return failures

    async def _purge_graph(
        self, graph_target: tuple[str, dict[str, Any]] | None,
        collection_names: list[str], cfg: Any,
    ) -> list[str]:
        if graph_target is None:
            return []
        from foundation.engine.provider.graph.factory import GraphStorageFactory

        engine_type, config = graph_target
        graph_ids = list(collection_names)
        namespace = getattr(cfg, "graph_namespace", None)
        if namespace and namespace not in graph_ids:
            graph_ids.append(namespace)
        failures: list[str] = []
        try:
            adapter = GraphStorageFactory.get_adapter(engine_type, config)
        except Exception as exc:
            return [f"图存储 {engine_type} 适配器不可用：{exc}"]
        for gid in graph_ids:
            try:
                await asyncio.to_thread(adapter.storage.clear_graph, gid)
            except Exception as exc:
                failures.append(f"图谱数据 {gid} 清理失败：{exc}")
        return failures

    async def _purge_files(
        self, file_groups: dict[int, list[str]]
    ) -> list[str]:
        from foundation.domains.ai_config.models.file_storage import FileStorage
        from foundation.engine.provider.storage import build_storage_driver

        failures: list[str] = []
        for instance_id, keys in file_groups.items():
            if not instance_id:
                continue
            row = await self.session.get(FileStorage, instance_id)
            if row is None:
                logger.warning("[KB删除] 存储实例 %s 已不存在，跳过其 %d 个文件", instance_id, len(keys))
                continue
            try:
                driver = build_storage_driver(
                    row.storage_type, row.id, _merged_storage_config(row)
                )
            except Exception as exc:
                failures.append(f"存储实例 {instance_id} 驱动构建失败：{exc}")
                continue
            for key in keys:
                try:
                    await driver.delete(key)
                except Exception as exc:
                    failures.append(f"文件 {key} 删除失败：{exc}")
        return failures

    # ===================== 阶段 2：DB 硬删 =====================

    async def _hard_delete_rows(
        self, kb_id: int, *, doc_ids: list[int], version_ids: list[int],
        collection_names: list[str],
    ) -> dict[str, Any]:
        from foundation.domains.graph.models.graph_llm_cache import GraphLlmCache
        from foundation.domains.graph.models.graph_schema_type import GraphSchemaType
        from foundation.domains.pipeline.models.kb_config import KnowledgeBaseConfig
        from foundation.domains.pipeline.models.kb_index import KnowledgeIndexRevision
        from foundation.domains.pipeline.models.kb_tasks import KnowledgeOperation
        from foundation.domains.pipeline.models.knowledge_base import KnowledgeBase
        from foundation.domains.pipeline.models.knowledge_document import (
            DocumentVersion,
            KnowledgeDocument,
        )
        from foundation.domains.pipeline.models.pipeline_job import PipelineJob

        # 显式按依赖序硬删（不依赖 DB 级联：sqlite 测试库默认不执行外键；
        # attempts 对 revisions/versions、operations 对 revisions 均 RESTRICT）
        if version_ids:
            await self.session.execute(
                sa_delete(_attempt_model()).where(
                    _attempt_model().document_version_id.in_(version_ids)
                )
            )
        await self.session.execute(
            sa_delete(KnowledgeOperation).where(KnowledgeOperation.knowledge_base_id == kb_id)
        )
        if version_ids:
            await self.session.execute(
                sa_delete(DocumentVersion).where(DocumentVersion.id.in_(version_ids))
            )
        if doc_ids:
            await self.session.execute(
                sa_delete(KnowledgeDocument).where(KnowledgeDocument.id.in_(doc_ids))
            )
        await self.session.execute(
            sa_delete(KnowledgeIndexRevision).where(
                KnowledgeIndexRevision.knowledge_base_id == kb_id
            )
        )
        await self.session.execute(
            sa_delete(KnowledgeBaseConfig).where(
                KnowledgeBaseConfig.knowledge_base_id == kb_id
            )
        )
        await self.session.execute(
            sa_delete(KnowledgeBase).where(KnowledgeBase.id == kb_id)
        )
        kb_job_ids = await self._kb_job_ids(kb_id)
        if kb_job_ids:
            await self.session.execute(
                sa_delete(PipelineJob).where(PipelineJob.id.in_(kb_job_ids))
            )
        removed_cache = 0
        if doc_ids:
            result = await self.session.execute(
                sa_delete(GraphLlmCache).where(
                    GraphLlmCache.doc_id.in_([str(i) for i in doc_ids])
                )
            )
            removed_cache = result.rowcount or 0
        removed_schema = 0
        if collection_names:
            result = await self.session.execute(
                sa_delete(GraphSchemaType).where(
                    GraphSchemaType.collection_name.in_(collection_names)
                )
            )
            removed_schema = result.rowcount or 0
        await self.session.commit()
        return {
            "knowledge_base_id": kb_id,
            "documents": len(doc_ids),
            "versions": len(version_ids),
            "collections": len(collection_names),
            "graph_cache_rows": removed_cache,
            "graph_schema_rows": removed_schema,
        }


# ===================== 模型延迟导入（避开模块级元数据注册顺序）=====================

def _revision_model():
    from foundation.domains.pipeline.models.kb_index import KnowledgeIndexRevision

    return KnowledgeIndexRevision


def _document_model():
    from foundation.domains.pipeline.models.knowledge_document import KnowledgeDocument

    return KnowledgeDocument


def _version_model():
    from foundation.domains.pipeline.models.knowledge_document import DocumentVersion

    return DocumentVersion


def _attempt_model():
    from foundation.domains.pipeline.models.document_processing import (
        DocumentProcessingAttempt,
    )

    return DocumentProcessingAttempt


def _kb_config_model():
    from foundation.domains.pipeline.models.kb_config import KnowledgeBaseConfig

    return KnowledgeBaseConfig


def _merged_storage_config(row: Any) -> dict[str, Any]:
    """connection_config + 凭据库敏感参数合并（与 intake/migration 同口径）。"""
    config: dict[str, Any] = dict(row.connection_config or {})
    if row.credential_id:
        from foundation.engine.provider.credentials import resolve_runtime_credential

        cred = resolve_runtime_credential({"credential_id": row.credential_id}) or {}
        for key in ("access_key", "secret_key", "api_key", "username", "password"):
            if cred.get(key):
                config[key] = cred[key]
    return config
