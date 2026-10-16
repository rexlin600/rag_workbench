"""图谱构建批次服务（Weknora 直配模式 · 方案 §7「图谱构建」）。

- 以 ``knowledge_operations``（operation_type='graph_build'）为主对象：
  范围（全部可查询/增量/仅失败）+ 写入方式（merge / rebuild_namespace）
  等输入快照入 ``input_snapshot``，逐文档簿记入 ``progress.selected``，
  完成汇总入 ``result``；
- 只写入 KB 图谱配置绑定的 ``ai_graph_stores`` 实例；暂停只阻止后续
  图谱任务，绝不阻塞或回滚 RAG 主索引；
- 批次执行复用既有 graph/graph_index 任务链（携带 build_id=operation.id
  回填批次状态）；文档级状态由任务完成侧聚合更新；
- 文档索引事实（原 document_index_states 行）收敛在
  ``document_versions.index_states`` JSONB，按 ``str(revision_id)`` 键读写，
  整体赋新值。
"""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from foundation.domains.pipeline.models.kb_config import KnowledgeBaseConfig
from foundation.domains.pipeline.models.kb_index import KnowledgeIndexRevision
from foundation.domains.pipeline.models.kb_tasks import KnowledgeOperation
from foundation.domains.pipeline.models.knowledge_base import KnowledgeBase
from foundation.domains.pipeline.models.knowledge_document import (
    DocumentVersion,
    KnowledgeDocument,
)

logger = logging.getLogger(__name__)

SCOPES = ("all_queryable", "changed_since_last", "failed_only")
WRITE_MODES = ("merge", "rebuild_namespace")

GRAPH_BUILD = "graph_build"

#: progress.selected 条目缺省文档状态（与原 knowledge_graph_build_documents
#: 行的 server_default 一致）
_DOC_QUEUED = "queued"


def _utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


class KBGraphBuildError(RuntimeError):
    pass


class KBGraphBuildService:
    def __init__(self, session: AsyncSession, manager: Any | None = None):
        self.session = session
        self.manager = manager

    async def start_build(
        self, kb_id: int, scope: str, write_mode: str = "merge"
    ) -> dict[str, Any]:
        if scope not in SCOPES:
            raise KBGraphBuildError(f"非法构建范围：{scope}（可选 {', '.join(SCOPES)}）")
        if write_mode not in WRITE_MODES:
            raise KBGraphBuildError(f"非法写入方式：{write_mode}（可选 {', '.join(WRITE_MODES)}）")

        kb = await self.session.get(KnowledgeBase, kb_id)
        if kb is None or kb.deleted_flag:
            raise KBGraphBuildError(f"知识库不存在：{kb_id}")
        # 直配配置合同（单表）：图谱开关/绑定随配置行
        graph_cfg = await KnowledgeBaseConfig.get_for_kb(self.session, kb_id)
        if graph_cfg is None or not graph_cfg.graph_enabled or not graph_cfg.graph_store_id:
            raise KBGraphBuildError("知识库未启用图谱或未绑定图数据库实例；请先在设置侧栏开启图谱")

        if not kb.active_index_revision_id:
            raise KBGraphBuildError("知识库尚无激活的索引修订（先完成文档加工主链）")
        revision = await self.session.get(KnowledgeIndexRevision, kb.active_index_revision_id)

        versions = await self._select_documents(kb_id, revision.id, scope)
        version_ids = [v.id for v in versions]
        if not version_ids:
            raise KBGraphBuildError("所选范围内没有可构建图谱的文档版本")

        operation = KnowledgeOperation(
            knowledge_base_id=kb_id,
            target_index_revision_id=revision.id,
            operation_type=GRAPH_BUILD,
            status="queued",
            input_snapshot={
                "scope": scope,
                "write_mode": write_mode,
                "graph_store_id": graph_cfg.graph_store_id,
                "graph_config_revision": graph_cfg.config_revision,
                "index_revision_id": revision.id,
                "graph_namespace": graph_cfg.graph_namespace,
                "document_version_ids": version_ids,
            },
            progress={
                "selected": [
                    {"document_version_id": vid, "status": _DOC_QUEUED}
                    for vid in version_ids
                ],
                # 增量簿记台账（阶段 5：graph_build_state 表退役）——
                # 从上一条终态批次种子全量 ledger，跨批次增量判定不空转
                "document_ledger": await self._seed_ledger(kb_id),
            },
        )
        self.session.add(operation)
        await self.session.flush()
        # 图谱状态置 building（文档级；index_states JSONB 整体赋新值）
        for version in versions:
            self._set_graph_state(version, revision.id, "building")
        await self.session.commit()

        # 执行：入队既有 graph 任务链（携带 build_id=operation.id 批次回填）；
        # file_ids 为 document_version_ids（_run_graph_sync 按版本 trace
        # 的 chunk 产物解析切块文件，阶段 3 统一口径）
        if self.manager is not None:
            job = self.manager.enqueue(
                "graph",
                {
                    "build_id": operation.id,
                    "knowledge_base_id": kb_id,
                    "runtime_snapshot": {
                        "resources": {"graph_store_id": graph_cfg.graph_store_id},
                        "graph_namespace": graph_cfg.graph_namespace,
                    },
                    "file_ids": list(version_ids),
                    "write_mode": write_mode,
                },
                label=f"kb{kb_id}-graph-build{operation.id}",
            )
            operation.queue_task_id = str(getattr(job, "id", "") or "")
            await self.session.commit()
        logger.info("[图谱构建] 批次已创建 kb=%s operation=%s scope=%s 文档=%d",
                    kb_id, operation.id, scope, len(version_ids))
        return self._view(operation, len(version_ids))

    async def pause_build(self, build_id: int) -> dict[str, Any]:
        """暂停：只阻止后续图谱任务，不影响 RAG 检索与已写入图数据。"""
        operation = await self._get(build_id)
        if operation.status not in ("queued", "running"):
            raise KBGraphBuildError(f"批次状态 {operation.status} 不可暂停")
        operation.status = "paused"
        await self.session.commit()
        return self._view(operation)

    async def resume_build(self, build_id: int) -> dict[str, Any]:
        operation = await self._get(build_id)
        if operation.status != "paused":
            raise KBGraphBuildError(f"批次状态 {operation.status} 不可恢复")
        operation.status = "queued"
        await self.session.commit()
        return self._view(operation)

    async def cancel_build(self, build_id: int) -> dict[str, Any]:
        operation = await self._get(build_id)
        if operation.status in ("succeeded", "failed", "cancelled"):
            raise KBGraphBuildError(f"批次已处于终态 {operation.status}")
        operation.status = "cancelled"
        operation.finished_at = _utcnow()
        self._map_selected(operation, lambda status: (
            "skipped" if status in ("queued", "running") else status
        ))
        await self.session.commit()
        return self._view(operation)

    async def retry_failed(self, kb_id: int) -> dict[str, Any]:
        """为失败文档创建重试批次（scope=failed_only）。"""
        return await self.start_build(kb_id, scope="failed_only")

    async def list_builds(self, kb_id: int) -> list[dict[str, Any]]:
        operations = (
            await self.session.execute(
                select(KnowledgeOperation)
                .where(
                    KnowledgeOperation.knowledge_base_id == kb_id,
                    KnowledgeOperation.operation_type == GRAPH_BUILD,
                )
                .order_by(KnowledgeOperation.id.desc())
            )
        ).scalars().all()
        return [self._view(op) for op in operations]

    # ---- 批次状态回填（graph 任务完成侧调用）----

    async def mark_running(self, build_id: int) -> None:
        operation = await self._get(build_id)
        if operation.status == "queued":
            operation.status = "running"
            operation.started_at = operation.started_at or _utcnow()
            await self.session.commit()

    async def mark_finished(self, build_id: int, *, succeeded: bool) -> None:
        operation = await self._get(build_id)
        operation.finished_at = _utcnow()
        selected = self._selected(operation)
        failed = sum(1 for d in selected if d["status"] == "failed")
        if operation.status in ("cancelled", "paused"):
            return
        if succeeded and not failed:
            operation.status = "succeeded"
        elif succeeded and failed:
            operation.status = "partial"
        else:
            operation.status = "failed"
        for doc in selected:
            if doc["status"] in ("queued", "running"):
                doc["status"] = "succeeded" if succeeded else "failed"
        self._write_selected(operation, selected)
        snapshot = dict(operation.input_snapshot or {})
        revision_id = (
            operation.target_index_revision_id or snapshot.get("index_revision_id")
        )
        if revision_id is not None:
            revision_id = int(revision_id)
            for doc in selected:
                version = await self.session.get(
                    DocumentVersion, int(doc["document_version_id"])
                )
                if version is not None:
                    self._set_graph_state(
                        version, revision_id, "ready" if succeeded else "failed"
                    )
        operation.result = {
            **self._doc_stats(selected), "total": len(selected)
        }
        await self.session.commit()

    # ---- 内部 ----

    async def _seed_ledger(self, kb_id: int) -> dict[str, Any]:
        """上一条终态（succeeded/partial）批次的 document_ledger（无历史为空）。"""
        from foundation.domains.graph.services.build.ledger import seed_ledger_async

        try:
            return await seed_ledger_async(self.session, kb_id)
        except Exception:  # noqa: BLE001 - 种子失败不阻断批次创建（首跑全量构建）
            logger.warning("[图谱构建] 台账种子读取失败 kb=%s", kb_id, exc_info=True)
            return {}

    async def _select_documents(
        self, kb_id: int, revision_id: int, scope: str
    ) -> list[DocumentVersion]:
        """按 scope 扫 ``document_versions.index_states[str(revision_id)]``。

        键缺省视为 query_state='pending' / graph_state='not_requested'
        （与原 document_index_states 无行/空行为一致：任何 scope 都不会选中）。
        """
        key = str(revision_id)
        versions = (
            await self.session.execute(
                select(DocumentVersion)
                .join(KnowledgeDocument, DocumentVersion.document_id == KnowledgeDocument.id)
                .where(
                    KnowledgeDocument.knowledge_base_id == kb_id,
                    KnowledgeDocument.deleted_flag.is_(False),
                )
            )
        ).scalars().all()
        picked: list[DocumentVersion] = []
        for version in versions:
            state = (version.index_states or {}).get(key) or {}
            query_state = state.get("query_state") or "pending"
            graph_state = state.get("graph_state") or "not_requested"
            if scope == "all_queryable":
                ok = query_state == "queryable"
            elif scope == "failed_only":
                ok = graph_state == "failed"
            else:  # changed_since_last
                ok = query_state == "queryable" and graph_state in (
                    "not_requested", "pending",
                )
            if ok:
                picked.append(version)
        return picked

    def _set_graph_state(
        self, version: DocumentVersion, revision_id: int, graph_state: str
    ) -> None:
        """写 index_states 键值（JSONB 整体赋新值，保证变更可被 ORM 感知）。"""
        states = dict(version.index_states or {})
        key = str(revision_id)
        entry = dict(states.get(key) or {})
        entry["graph_state"] = graph_state
        states[key] = entry
        version.index_states = states

    @staticmethod
    def _selected(operation: KnowledgeOperation) -> list[dict[str, Any]]:
        return [dict(item) for item in (operation.progress or {}).get("selected") or []]

    @staticmethod
    def _write_selected(operation: KnowledgeOperation, selected: list[dict[str, Any]]) -> None:
        progress = dict(operation.progress or {})
        progress["selected"] = selected
        operation.progress = progress

    @staticmethod
    def _map_selected(
        operation: KnowledgeOperation, mapper: Any
    ) -> list[dict[str, Any]]:
        selected = [
            {**item, "status": mapper(item.get("status") or _DOC_QUEUED)}
            for item in (operation.progress or {}).get("selected") or []
        ]
        KBGraphBuildService._write_selected(operation, selected)
        return selected

    async def _get(self, build_id: int) -> KnowledgeOperation:
        operation = await self.session.get(KnowledgeOperation, build_id)
        if operation is None or operation.operation_type != GRAPH_BUILD:
            raise KBGraphBuildError(f"图谱构建批次不存在：{build_id}")
        return operation

    @staticmethod
    def _doc_stats(docs: list[dict[str, Any]]) -> dict[str, int]:
        stats = {"queued": 0, "running": 0, "succeeded": 0, "failed": 0, "skipped": 0}
        for d in docs:
            status = d.get("status") or _DOC_QUEUED
            stats[status] = stats.get(status, 0) + 1
        return stats

    def _view(
        self,
        operation: KnowledgeOperation,
        doc_count: int | None = None,
        doc_stats: dict | None = None,
    ) -> dict[str, Any]:
        snapshot = dict(operation.input_snapshot or {})
        selected = (operation.progress or {}).get("selected") or []
        return {
            "id": operation.id,
            "knowledge_base_id": operation.knowledge_base_id,
            "index_revision_id": operation.target_index_revision_id
            or snapshot.get("index_revision_id"),
            "graph_store_id": snapshot.get("graph_store_id"),
            "scope": snapshot.get("scope"),
            "write_mode": snapshot.get("write_mode"),
            "status": operation.status,
            "summary": dict(operation.result or {}),
            "error": operation.error,
            "queued_at": operation.queued_at,
            "started_at": operation.started_at,
            "finished_at": operation.finished_at,
            "document_count": doc_count if doc_count is not None else len(selected),
            "document_stats": doc_stats if doc_stats is not None else self._doc_stats(selected),
        }
