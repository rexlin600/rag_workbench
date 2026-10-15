"""图谱构建批次服务（Weknora 直配模式 · 方案 §7「图谱构建」）。

- 以 ``knowledge_graph_builds`` 为主对象：范围（全部可查询/增量/仅失败）
  + 写入方式（merge / rebuild_namespace）；
- 只写入 KB 图谱配置绑定的 ``ai_graph_stores`` 实例；暂停只阻止后续
  图谱任务，绝不阻塞或回滚 RAG 主索引；
- 批次执行复用既有 graph/graph_index 任务链（携带 build_id 回填批次
  状态）；文档级 build_documents 状态由任务完成侧聚合更新。
"""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from foundation.domains.pipeline.models.kb_config import KnowledgeBaseGraphConfig
from foundation.domains.pipeline.models.kb_index import KnowledgeIndexRevision
from foundation.domains.pipeline.models.kb_tasks import (
    KnowledgeGraphBuild,
    KnowledgeGraphBuildDocument,
)
from foundation.domains.pipeline.models.knowledge_base import KnowledgeBase
from foundation.domains.pipeline.models.knowledge_document import (
    DocumentIndexState,
)

logger = logging.getLogger(__name__)

SCOPES = ("all_queryable", "changed_since_last", "failed_only")
WRITE_MODES = ("merge", "rebuild_namespace")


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
        graph_cfg = (
            await self.session.execute(
                select(KnowledgeBaseGraphConfig).where(
                    KnowledgeBaseGraphConfig.knowledge_base_id == kb_id
                )
            )
        ).scalar_one_or_none()
        if graph_cfg is None or not graph_cfg.enabled or not graph_cfg.graph_store_id:
            raise KBGraphBuildError("知识库未启用图谱或未绑定图数据库实例；请先在设置侧栏开启图谱")

        if not kb.active_index_revision_id:
            raise KBGraphBuildError("知识库尚无激活的索引修订（先完成文档加工主链）")
        revision = await self.session.get(KnowledgeIndexRevision, kb.active_index_revision_id)

        version_ids = await self._select_documents(kb_id, revision.id, scope, graph_cfg.config_revision)
        if not version_ids:
            raise KBGraphBuildError("所选范围内没有可构建图谱的文档版本")

        build = KnowledgeGraphBuild(
            knowledge_base_id=kb_id,
            index_revision_id=revision.id,
            graph_store_id=graph_cfg.graph_store_id,
            graph_config_revision=graph_cfg.config_revision,
            scope=scope,
            write_mode=write_mode,
            status="queued",
        )
        self.session.add(build)
        await self.session.flush()
        for vid in version_ids:
            self.session.add(
                KnowledgeGraphBuildDocument(graph_build_id=build.id, document_version_id=vid)
            )
        # 图谱状态置 building（文档级）
        for vid in version_ids:
            state = await self._index_state(vid, revision.id)
            if state is not None:
                state.graph_state = "building"
        await self.session.commit()

        # 执行：入队既有 graph 任务链（携带 build_id 批次回填）
        if self.manager is not None:
            file_ids = [f"dag-{vid}" for vid in version_ids]
            self.manager.enqueue(
                "graph",
                {
                    "build_id": build.id,
                    "knowledge_base_id": kb_id,
                    "runtime_snapshot": {
                        "resources": {"graph_store_id": graph_cfg.graph_store_id},
                        "graph_namespace": graph_cfg.namespace,
                    },
                    "file_ids": file_ids,
                    "write_mode": write_mode,
                },
                label=f"kb{kb_id}-graph-build{build.id}",
            )
        logger.info("[图谱构建] 批次已创建 kb=%s build=%s scope=%s 文档=%d",
                    kb_id, build.id, scope, len(version_ids))
        return self._view(build, len(version_ids))

    async def pause_build(self, build_id: int) -> dict[str, Any]:
        """暂停：只阻止后续图谱任务，不影响 RAG 检索与已写入图数据。"""
        build = await self._get(build_id)
        if build.status not in ("queued", "running"):
            raise KBGraphBuildError(f"批次状态 {build.status} 不可暂停")
        build.status = "paused"
        await self.session.commit()
        return self._view(build, None)

    async def resume_build(self, build_id: int) -> dict[str, Any]:
        build = await self._get(build_id)
        if build.status != "paused":
            raise KBGraphBuildError(f"批次状态 {build.status} 不可恢复")
        build.status = "queued"
        await self.session.commit()
        return self._view(build, None)

    async def cancel_build(self, build_id: int) -> dict[str, Any]:
        build = await self._get(build_id)
        if build.status in ("succeeded", "failed", "cancelled"):
            raise KBGraphBuildError(f"批次已处于终态 {build.status}")
        build.status = "cancelled"
        build.finished_at = _utcnow()
        for row in await self._build_documents(build_id):
            if row.status in ("queued", "running"):
                row.status = "skipped"
        await self.session.commit()
        return self._view(build, None)

    async def retry_failed(self, kb_id: int) -> dict[str, Any]:
        """为失败文档创建重试批次（scope=failed_only）。"""
        return await self.start_build(kb_id, scope="failed_only")

    async def list_builds(self, kb_id: int) -> list[dict[str, Any]]:
        builds = (
            await self.session.execute(
                select(KnowledgeGraphBuild)
                .where(KnowledgeGraphBuild.knowledge_base_id == kb_id)
                .order_by(KnowledgeGraphBuild.id.desc())
            )
        ).scalars().all()
        views = []
        for build in builds:
            docs = await self._build_documents(build.id)
            views.append(self._view(build, len(docs), doc_stats=self._doc_stats(docs)))
        return views

    # ---- 批次状态回填（graph 任务完成侧调用）----

    async def mark_running(self, build_id: int) -> None:
        build = await self._get(build_id)
        if build.status == "queued":
            build.status = "running"
            build.started_at = build.started_at or _utcnow()
            await self.session.commit()

    async def mark_finished(self, build_id: int, *, succeeded: bool) -> None:
        build = await self._get(build_id)
        build.finished_at = _utcnow()
        docs = await self._build_documents(build_id)
        failed = sum(1 for d in docs if d.status == "failed")
        if build.status in ("cancelled", "paused"):
            return
        if succeeded and not failed:
            build.status = "succeeded"
        elif succeeded and failed:
            build.status = "partial"
        else:
            build.status = "failed"
        for doc in docs:
            if doc.status in ("queued", "running"):
                doc.status = "succeeded" if succeeded else "failed"
        for doc in docs:
            state = await self._index_state(doc.document_version_id, build.index_revision_id)
            if state is not None:
                state.graph_state = "ready" if succeeded else "failed"
        await self.session.commit()

    # ---- 内部 ----

    async def _select_documents(
        self, kb_id: int, revision_id: int, scope: str, graph_config_revision: int
    ) -> list[int]:
        stmt = (
            select(DocumentIndexState.document_version_id)
            .where(DocumentIndexState.index_revision_id == revision_id)
        )
        if scope == "all_queryable":
            stmt = stmt.where(DocumentIndexState.query_state == "queryable")
        elif scope == "failed_only":
            stmt = stmt.where(DocumentIndexState.graph_state == "failed")
        elif scope == "changed_since_last":
            stmt = stmt.where(
                DocumentIndexState.query_state == "queryable",
                DocumentIndexState.graph_state.in_(("not_requested", "pending")),
            )
        rows = (await self.session.execute(stmt)).scalars().all()
        return [int(v) for v in rows]

    async def _index_state(self, version_id: int, revision_id: int) -> DocumentIndexState | None:
        return (
            await self.session.execute(
                select(DocumentIndexState).where(
                    DocumentIndexState.document_version_id == version_id,
                    DocumentIndexState.index_revision_id == revision_id,
                )
            )
        ).scalar_one_or_none()

    async def _build_documents(self, build_id: int) -> list[KnowledgeGraphBuildDocument]:
        return list(
            (
                await self.session.execute(
                    select(KnowledgeGraphBuildDocument).where(
                        KnowledgeGraphBuildDocument.graph_build_id == build_id
                    )
                )
            ).scalars().all()
        )

    async def _get(self, build_id: int) -> KnowledgeGraphBuild:
        build = await self.session.get(KnowledgeGraphBuild, build_id)
        if build is None:
            raise KBGraphBuildError(f"图谱构建批次不存在：{build_id}")
        return build

    @staticmethod
    def _doc_stats(docs: list[KnowledgeGraphBuildDocument]) -> dict[str, int]:
        stats = {"queued": 0, "running": 0, "succeeded": 0, "failed": 0, "skipped": 0}
        for d in docs:
            stats[d.status] = stats.get(d.status, 0) + 1
        return stats

    def _view(self, build: KnowledgeGraphBuild, doc_count: int | None, doc_stats: dict | None = None) -> dict[str, Any]:
        return {
            "id": build.id,
            "knowledge_base_id": build.knowledge_base_id,
            "index_revision_id": build.index_revision_id,
            "graph_store_id": build.graph_store_id,
            "scope": build.scope,
            "write_mode": build.write_mode,
            "status": build.status,
            "summary": dict(build.summary or {}),
            "error": build.error,
            "queued_at": build.queued_at,
            "started_at": build.started_at,
            "finished_at": build.finished_at,
            "document_count": doc_count,
            "document_stats": doc_stats,
        }
