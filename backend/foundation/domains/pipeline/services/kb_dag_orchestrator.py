"""KB 直配 DAG 编排器（Weknora 直配模式 · 方案 §7 标准流水线）。

worker 线程内按冻结快照执行一条 Attempt 的完整 DAG：

- 主链 ``parse → chunk → embed → vector_index → queryable``：复用既有
  四个流水线服务（load/chunk/embed/store 能力），输出产物追加进
  ``attempt.trace`` 对应阶段的 ``artifacts``；中间文件仍在 temp 目录；
  原文件来自 StorageDriver 持久对象（按需物化）。
- 主链成功即 ``queryable``：``version.index_states`` 置可查询 + 认领
  active_attempt + chunk/vector 计数，并激活索引修订——富化不阻塞 RAG。
- 富化：summary/auto_tag/questions 由 ``KBEnrichmentService`` 执行；
  图谱（graph_extract/graph_index）经既有图谱任务链执行，携带
  attempt_id 回写 trace。
- fencing：每段执行前复核 Attempt 状态与令牌；取消后迟到写入被拒绝，
  不触碰索引状态。

JSONB 写入口径：``trace``/``index_states``/``coverage`` 均整体赋新值
（列表/字典重建），避免就地修改逃过 SQLAlchemy 变更检测。
"""

from __future__ import annotations

import asyncio
import json
import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from foundation.domains.ai_config.models.file_storage import FileStorage
from foundation.domains.pipeline.models.document_processing import (
    DocumentProcessingAttempt,
)
from foundation.domains.pipeline.models.kb_index import KnowledgeIndexRevision
from foundation.domains.pipeline.models.knowledge_base import KnowledgeBase
from foundation.domains.pipeline.models.knowledge_document import (
    DocumentVersion,
    KnowledgeDocument,
)
from foundation.engine.provider.storage import build_storage_driver, validate_object_key

logger = logging.getLogger(__name__)

#: 扩展名 → 格式组（kb_config.parser_routes 的 format_group 值域）
EXTENSION_FORMAT_GROUPS: dict[str, str] = {
    "pdf": "pdf",
    "doc": "word", "docx": "word", "rtf": "word",
    "ppt": "presentation", "pptx": "presentation",
    "xls": "spreadsheet", "xlsx": "spreadsheet", "csv": "spreadsheet",
    "md": "markdown_text", "markdown": "markdown_text", "txt": "markdown_text",
    "xml": "markdown_text",
    "json": "structured", "jsonl": "structured", "toml": "structured",
}

#: 富化三件套（LLM 加工执行器后续接入；先以 Trace 可见的 skipped 呈现）
PENDING_ENRICHMENT_STAGES = ("summary", "auto_tag", "questions")


def _utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _trace_stage(trace: list[dict[str, Any]], stage: str) -> dict[str, Any] | None:
    """按 stage 定位当前 trace 元素（retry_count=0，与原 StageRun 查询口径一致）。"""
    for item in trace:
        if item.get("stage") == stage and item.get("retry_count", 0) == 0:
            return item
    return None


def _update_trace_stage(
    session: Session, attempt_id: int, stage: str, mutate
) -> bool:
    """更新 ``attempt.trace`` 中对应 stage 元素（整体重赋值触发变更检测）。"""
    attempt = session.get(DocumentProcessingAttempt, attempt_id)
    if attempt is None:
        return False
    trace = [dict(item) for item in (attempt.trace or [])]
    target = _trace_stage(trace, stage)
    if target is None:
        return False
    mutate(target)
    attempt.trace = trace
    session.commit()
    return True


def _bump_coverage(revision: KnowledgeIndexRevision, prev: str | None, new: str) -> None:
    """revision.coverage 聚合计数（版本索引状态 JSONB 化后无法按行 COUNT）。

    键结构：{document_total, document_queryable, document_failed}——
    document_total 统计首次进入终态（queryable/failed）的版本数。
    """
    cov = dict(revision.coverage or {})
    total = int(cov.get("document_total") or 0)
    queryable = int(cov.get("document_queryable") or 0)
    failed = int(cov.get("document_failed") or 0)
    if prev != new:
        if prev == "queryable":
            queryable = max(0, queryable - 1)
        elif prev == "failed":
            failed = max(0, failed - 1)
        else:
            total += 1
        if new == "queryable":
            queryable += 1
        else:
            failed += 1
    cov["document_total"] = total
    cov["document_queryable"] = queryable
    cov["document_failed"] = failed
    revision.coverage = cov


class KBDagOrchestrator:
    """worker 线程内执行一条 KB 直配 Attempt 的标准 DAG。"""

    def __init__(self, session: Session, manager: Any | None = None):
        self.session = session
        self.manager = manager
        self._chain_result: dict[str, Any] = {}
        # 各阶段已回写的进度（整数百分位去重，避免长任务高频重写 trace JSONB）
        self._reported_progress: dict[str, float] = {}

    # ===================== 主入口 =====================

    def run(self, attempt_id: int, fencing_token: str) -> None:
        attempt = self.session.get(DocumentProcessingAttempt, attempt_id)
        if attempt is None:
            logger.error("[DAG] Attempt 不存在：%s", attempt_id)
            return
        if str(attempt.fencing_token) != str(fencing_token):
            logger.warning("[DAG] fencing 不匹配，拒绝执行 attempt=%s", attempt_id)
            return
        if attempt.status == "cancelled":
            self._mark_remaining_stages(attempt_id, "cancelled")
            return
        if attempt.status not in ("queued",):
            logger.info("[DAG] Attempt 状态 %s，跳过执行 attempt=%s", attempt.status, attempt_id)
            return

        attempt.status = "running"
        attempt.started_at = _utcnow()
        self.session.commit()

        try:
            self._run_main_chain(attempt)
        except Exception as exc:  # noqa: BLE001 - 主链任何失败 → attempt failed
            self._fail_attempt(attempt, exc)
            return

        # 主链成功：queryable + 激活修订
        try:
            chain = self._chain_result or {}
            self._mark_queryable(attempt, chain)
        except Exception as exc:  # noqa: BLE001
            self._fail_attempt(attempt, exc)
            return

        # 富化：并行/不阻塞（本期：LLM 三件套置 pending 标注；图谱入队既有链路）
        self._dispatch_enrichment(attempt)

    # ===================== 主链 =====================

    def _run_main_chain(self, attempt: DocumentProcessingAttempt) -> dict[str, Any]:
        effective = attempt.effective_config_snapshot or {}
        resources = attempt.resource_snapshot or {}
        document = self._document(attempt)
        version = self._version(attempt)
        # 解析路由权威来源：版本记录的扩展名（object key 为纯哈希名无后缀），
        # 回退原始文件名 → 文档标题（历史版本无记录时）。
        file_ext = (
            (version.file_extension if version else None)
            or (
                Path(version.original_filename).suffix.lower().lstrip(".")
                if version and version.original_filename
                else ""
            )
            or Path(document.title).suffix.lower().lstrip(".")
        )

        # 断点续跑：retry_from_stage 预标 succeeded 且产物文件仍在盘上的阶段
        # 直接复用产物，不再执行；首次断档后的阶段全部重跑（下游输入依赖上游产物）
        resume = self._resume_plan(attempt)

        # parse：物化源对象 → 本地 temp → LoadDocumentService
        if resume["parse"]:
            loaded_path = self._artifact_file(attempt, "parse")
            loaded_doc_id = self._loaded_doc_id(loaded_path)
            logger.info("[DAG] 沿用解析产物 attempt=%s path=%s doc_id=%s", attempt.id, loaded_path, loaded_doc_id)
        else:
            self._invalidate_resume(attempt.id, "parse")
            local_path = self._materialize_source(attempt, file_ext)
            loader_id = self._resolve_loader(document.title, effective, version)
            self._stage_transition(attempt.id, "parse", "running")
            loaded_path, loaded_doc_id = self._run_parse(
                attempt.id, local_path, loader_id, effective, file_ext
            )
            self._stage_transition(attempt.id, "parse", "succeeded", progress=100)
            self._record_stage_artifact(attempt.id, "parse", {"file_path": str(loaded_path), "loader": loader_id})

        self._ensure_active(attempt.id)

        # chunk
        chunk_cfg = dict(effective.get("chunk") or {})
        chunk_params = dict(chunk_cfg.get("chunk_params") or {})
        chunk_params.update(chunk_cfg.get("overrides") or {})
        chunk_strategy = chunk_cfg.get("chunk_strategy_code", "simple")
        if resume["chunk"]:
            chunk_path = self._artifact_file(attempt, "chunk")
            chunk_result = {"success": True, "file_path": chunk_path, "metadata": self._jsonl_metadata(chunk_path)}
            logger.info("[DAG] 沿用切块产物 attempt=%s path=%s", attempt.id, chunk_path)
        else:
            self._invalidate_resume(attempt.id, "chunk")
            self._stage_transition(attempt.id, "chunk", "running")
            chunk_result = self._run_chunk(attempt.id, loaded_doc_id, chunk_strategy, chunk_params)
            self._stage_transition(attempt.id, "chunk", "succeeded", progress=100)
            # metadata 冻结实际生效的切块参数（JSONL 首行 chunk.chunk_params）：
            # Trace 阶段明细/Attempt 概览据此展示块大小、重叠大小等事实
            self._record_stage_artifact(
                attempt.id, "chunk",
                {"file_path": str(chunk_result["file_path"]),
                 "item_count": int(((chunk_result.get("metadata") or {}).get("chunk") or {}).get("total") or 0),
                 "strategy": chunk_strategy,
                 "chunk_params": ((chunk_result.get("metadata") or {}).get("chunk") or {}).get("chunk_params") or {}},
            )

        # embed
        embed_binding = self._embedding_binding(attempt)
        if resume["embed"]:
            embedded_path = self._artifact_file(attempt, "embed")
            logger.info("[DAG] 沿用嵌入产物 attempt=%s path=%s", attempt.id, embedded_path)
        else:
            self._invalidate_resume(attempt.id, "embed")
            self._stage_transition(attempt.id, "embed", "running")
            # embed 以 chunk 产物的 metadata.id 检索切块文件（非输出文件名 stem）
            chunk_artifact_id = (
                str((chunk_result.get("metadata") or {}).get("id") or "")
                or Path(chunk_result["file_path"]).stem
            )
            embedded_path = self._run_embed(
                attempt.id,
                chunk_artifact_id,
                embed_binding,
                resources,
            )
            self._stage_transition(attempt.id, "embed", "succeeded", progress=100)
            self._record_stage_artifact(attempt.id, "embed", {"file_path": str(embedded_path)})

        # vector_index（总是执行；写入前先清理本版本残留的旧向量）
        collection = (resources.get("collection") or {})
        self._stage_transition(attempt.id, "vector_index", "running")
        self._purge_stale_vectors(attempt, collection, embedded_path, resume["embed"])
        stored = self._run_vector_index(
            attempt.id,
            embedded_path,
            collection,
            embed_binding,
        )
        self._stage_transition(attempt.id, "vector_index", "succeeded", progress=100)
        self._record_stage_artifact(
            attempt.id, "vector_index",
            {"stored_count": stored, "collection": collection.get("physical_name")},
        )
        # 重跑 embed 后旧嵌入产物已无引用（向量已按其 ID 清理），顺手清盘
        if not resume["embed"]:
            self._unlink_stale_embedded(attempt)
        self._chain_result = {
            "stored": stored,
            "chunk_path": str(chunk_result["file_path"]),
            "chunk_artifact_id": Path(chunk_result["file_path"]).stem,
            "chunk_total": int(((chunk_result.get("metadata") or {}).get("chunk") or {}).get("total") or 0),
        }
        return self._chain_result

    # ===================== 断点续跑 =====================

    _RESUMABLE_STAGES = ("parse", "chunk", "embed")

    def _resume_plan(self, attempt: DocumentProcessingAttempt) -> dict[str, bool]:
        """主链前三段是否可沿用：trace 预标 succeeded 且产物文件仍在盘上。

        首个断档之后的阶段一律失效（下游输入依赖上游产物）。
        """
        plan: dict[str, bool] = {}
        ok = True
        for stage in self._RESUMABLE_STAGES:
            reusable = False
            if ok and self._artifact_file(attempt, stage) is not None:
                reusable = True
            plan[stage] = reusable
            ok = ok and reusable
        return plan

    def _artifact_file(self, attempt: DocumentProcessingAttempt, stage: str) -> str | None:
        """trace 阶段产物中在盘的产物文件路径（沿用要求 status=succeeded）。"""
        item = _trace_stage(attempt.trace or [], stage)
        if item is None or item.get("status") != "succeeded":
            return None
        for art in item.get("artifacts") or []:
            meta = art.get("metadata") or {}
            path = meta.get("file_path") or art.get("storage_uri")
            if path and Path(str(path)).exists():
                return str(path)
        return None

    def _invalidate_resume(self, attempt_id: int, stage: str) -> None:
        """重跑某阶段时清除其及其后阶段的沿用标记（resumed）。

        stale_artifacts 不清：它是 vector_index 前清理残留向量的依据，
        须保留到 _purge_stale_vectors 消费。
        同时清掉沿用的 started_at/finished_at：被重跑的阶段即将真实执行，
        若保留旧 attempt 的时间戳，_stage_transition 只补 finished_at 不覆盖
        started_at，耗时会被算成「旧开始 → 新结束」的虚假值（如 2h4m）。
        """
        attempt = self.session.get(DocumentProcessingAttempt, attempt_id)
        if attempt is None:
            return
        stages = list(self._RESUMABLE_STAGES)
        if stage not in stages:
            return
        tail = stages[stages.index(stage):]
        trace = [dict(item) for item in (attempt.trace or [])]
        changed = False
        for item in trace:
            if item.get("stage") in tail and item.get("resumed"):
                item.pop("resumed", None)
                item.pop("started_at", None)
                item.pop("finished_at", None)
                changed = True
        if changed:
            attempt.trace = trace
            self.session.commit()

    @staticmethod
    def _jsonl_metadata(file_path: str) -> dict[str, Any]:
        from foundation.utils.datahub.file_util import read_jsonl_metadata

        try:
            return read_jsonl_metadata(file_path) or {}
        except Exception:  # noqa: BLE001 - 产物损坏时按空 metadata 走回退逻辑
            return {}

    @staticmethod
    def _loaded_doc_id(loaded_path: str) -> str:
        """沿用解析产物时恢复 doc_id（切块检索已加载文档的键）。"""
        doc_id = (KBDagOrchestrator._jsonl_metadata(loaded_path) or {}).get("doc_id")
        if doc_id:
            return str(doc_id)
        from foundation.utils.identity_util import derive_doc_id

        return str(derive_doc_id(loaded_path))

    def _purge_stale_vectors(
        self,
        attempt: DocumentProcessingAttempt,
        collection: dict,
        embedded_path: str,
        embed_reused: bool,
    ) -> int:
        """vector_index 写入前清理本版本残留旧向量（先清理、后写入）。

        ID 来源：
        - 重跑 embed：retry 挂在 trace embed 元素上的 stale_artifacts（旧
          attempt 的嵌入产物——重跑产生新向量 ID，旧向量只能按旧文件枚举）；
        - 沿用 embed：沿用的嵌入产物本身（同 ID 重写前先删，避免主键重复）。
        全新 attempt 两类来源皆无 → no-op。
        """
        sources: list[str] = []
        item = _trace_stage(attempt.trace or [], "embed") or {}
        for art in item.get("stale_artifacts") or []:
            meta = art.get("metadata") or {}
            path = meta.get("file_path") or art.get("storage_uri")
            if path and Path(str(path)).exists():
                sources.append(str(path))
        if embed_reused and embedded_path:
            sources.append(embedded_path)
        if not sources:
            return 0

        from foundation.domains.pipeline.services.vector_store_pipeline_service import (
            VectorStoreService,
        )

        svc = VectorStoreService()
        seen: set[str] = set()
        ids: list[str] = []
        for file_path in sources:
            for vid in svc.read_vector_ids(file_path):
                if vid not in seen:
                    seen.add(vid)
                    ids.append(vid)
        if not ids:
            return 0
        deleted = svc.delete_vectors_batch(
            provider=collection["provider"],
            vector_db_name=collection["vector_db_name"],
            collection_name=collection["physical_name"],
            ids=ids,
            db=self.session,
        )
        logger.info(
            "[DAG] vector_index 前清理残留向量 attempt=%s 删除=%d", attempt.id, deleted
        )
        return deleted

    def _unlink_stale_embedded(self, attempt: DocumentProcessingAttempt) -> None:
        """best-effort 删除已被替换的旧嵌入产物文件（cache 目录垃圾回收）。"""
        item = _trace_stage(attempt.trace or [], "embed") or {}
        for art in item.get("stale_artifacts") or []:
            meta = art.get("metadata") or {}
            path = meta.get("file_path") or art.get("storage_uri")
            if not path:
                continue
            try:
                Path(str(path)).unlink(missing_ok=True)
            except OSError as exc:
                logger.warning("[DAG] 旧嵌入产物清理失败 path=%s 错误=%s", path, exc)

    def _run_parse(
        self, attempt_id: int, local_path: str, loader_id: str, effective: dict, file_ext: str = ""
    ) -> tuple[str, str]:
        """解析 → (已加载文档路径, doc_id)。doc_id 是切块阶段检索已加载文档的键。"""
        from foundation.domains.pipeline.services.load_pipeline_service import (
            LoadDocumentService,
        )
        from foundation.utils.runtime_paths_util import ORIGINAL_DOCUMENT_DIR

        ORIGINAL_DOCUMENT_DIR.mkdir(parents=True, exist_ok=True)
        service = LoadDocumentService()
        events: list[dict] = []

        async def _consume() -> tuple[str, str]:
            async for raw in service.load_document_stream(
                file_path=local_path,
                loader_id=loader_id,
                loader_params=(effective.get("parser_override") or {}).get("loader_params"),
                file_size=Path(local_path).stat().st_size if Path(local_path).exists() else 0,
                file_extension=file_ext or Path(local_path).suffix.lower().lstrip("."),
                db=self.session,
                batch_size=10,
                progress_callback=lambda v, m: json.dumps({"type": "progress", "value": v, "message": m}),
            ):
                event = json.loads(raw) if isinstance(raw, str) else raw
                if isinstance(event, dict):
                    events.append(event)
                    # 解析进度透传 trace（load 服务按 5→92% 阶梯回调）
                    if event.get("type") == "progress":
                        self._report_progress(attempt_id, "parse", float(event.get("value") or 0.0))
            done = next((e for e in reversed(events) if e.get("type") == "done"), None)
            if not done or not done.get("file_path"):
                raise RuntimeError("解析未产出已加载文档")
            doc_id = (done.get("metadata") or {}).get("doc_id")
            if not doc_id:
                from foundation.utils.identity_util import derive_doc_id

                doc_id = derive_doc_id(local_path)
            return str(done["file_path"]), str(doc_id)

        return asyncio.run(_consume())

    def _report_progress(self, attempt_id: int, stage: str, percent: float) -> None:
        """阶段进行中回写进度到 trace（整数百分位变化才写，终值 100 除外）。

        长任务（万级切块的嵌入）子批事件非常密；不节流会按子批频度整写
        JSONB 并 commit，写放大明显。整数百分位去重后每次阶段至多 ~100 次写。
        """
        pct = max(0.0, min(100.0, float(percent)))
        last = self._reported_progress.get(stage)
        if last is not None and pct < 100.0 and int(pct) == int(last):
            return
        self._reported_progress[stage] = pct
        record_stage_progress(self.session, attempt_id, stage, pct)

    def _mark_stage_note(self, attempt_id: int, stage: str, value: str | None) -> None:
        """阶段运行注记（限流暂停等临时状态），值不变不写避免写放大；None 清除。"""
        def _mutate(item: dict[str, Any]) -> None:
            item["note"] = value

        attempt = self.session.get(DocumentProcessingAttempt, attempt_id)
        if attempt is None:
            return
        current = (_trace_stage(attempt.trace or [], stage) or {}).get("note")
        if current == value:
            return
        _update_trace_stage(self.session, attempt_id, stage, _mutate)

    def _run_chunk(self, attempt_id: int, loaded_file_id: str, strategy: str, params: dict) -> dict:
        from foundation.domains.pipeline.services.chunk_pipeline_service import (
            ChunkDocumentService,
        )

        result = ChunkDocumentService().chunk_document(
            file_id=loaded_file_id,
            chunk_strategy_code=strategy,
            chunk_strategy_params=params or None,
            db=self.session,
            progress_callback=lambda v, _m: self._report_progress(attempt_id, "chunk", v),
        )
        if not result.get("success", False):
            raise RuntimeError(f"切块失败：{result.get('message') or '未知错误'}")
        return result

    def _run_embed(self, attempt_id: int, chunk_file_id: str, embed_binding: dict, resources: dict) -> str:
        from foundation.domains.pipeline.services.embed_pipeline_service import (
            EmbeddingDocumentService,
        )

        events: list[dict] = []
        for event in EmbeddingDocumentService().embed_document_stream(
            source_type="chunked",
            source_id=chunk_file_id,
            provider=embed_binding["provider"],
            model_name=embed_binding["model_name"],
            dimension=embed_binding.get("dimension"),
            max_input_length=embed_binding.get("max_input_length"),
            db=self.session,
        ):
            if isinstance(event, dict):
                events.append(event)
                # 进度口径：预处理（token 计数/截断）占 0-10%，API 嵌入占 10-100%
                etype = event.get("type")
                current, total = event.get("current"), event.get("total")
                if etype == "preprocessing" and current and total:
                    self._report_progress(attempt_id, "embed", 10.0 * current / total)
                elif etype == "batch" and current and total:
                    self._mark_stage_note(attempt_id, "embed", None)
                    self._report_progress(attempt_id, "embed", 10.0 + 90.0 * current / total)
                elif etype == "rate_limited":
                    # 限流暂停透传 trace：进度不动但标注原因，避免 UI 像卡死
                    self._mark_stage_note(
                        attempt_id, "embed",
                        f"限流暂停 {float(event.get('wait_seconds') or 0):.0f}s"
                        f"（批次 {event.get('batch')}，{event.get('reason') or '429'}）",
                    )
        done = next((e for e in reversed(events) if e.get("type") == "done"), None)
        data = (done or {}).get("data") or {}
        file_path = data.get("file_path") or (done or {}).get("file_path")
        if not file_path:
            raise RuntimeError("嵌入未产出向量文件")
        return str(file_path)

    def _run_vector_index(self, attempt_id: int, embedded_path: str, collection: dict, embed_binding: dict) -> int:
        from foundation.domains.pipeline.services.vector_store_pipeline_service import (
            VectorStoreService,
        )

        stored = 0
        for event in VectorStoreService().store_vectors_stream(
            file_path=embedded_path,
            provider=collection["provider"],
            vector_db_name=collection["vector_db_name"],
            collection_name=collection["physical_name"],
            dimension=int(collection.get("dimension") or embed_binding.get("dimension") or 0),
            batch_size=10,
            db=self.session,
        ):
            if isinstance(event, dict):
                total_count = event.get("total_count")
                stored_count = event.get("stored_count")
                if event.get("type") == "batch" and total_count and stored_count is not None:
                    self._report_progress(attempt_id, "vector_index", 100.0 * stored_count / total_count)
                if event.get("type") == "done":
                    stored = int(event.get("stored_count") or 0)
        return stored

    # ===================== queryable / 激活 =====================

    def _mark_queryable(self, attempt: DocumentProcessingAttempt, chain: dict) -> None:
        self._stage_transition(attempt.id, "queryable", "running")
        version = self._version(attempt)
        revision = self.session.get(KnowledgeIndexRevision, attempt.index_revision_id)
        states = dict(version.index_states or {})
        key = str(attempt.index_revision_id)
        state = states.get(key)
        if state is not None:
            prev = state.get("query_state")
            state = dict(state)
            state["query_state"] = "queryable"
            state["active_attempt_id"] = attempt.id
            state["indexed_at"] = _utcnow().isoformat()
            state["chunk_count"] = int(chain.get("chunk_total") or state.get("chunk_count") or 0)
            state["vector_count"] = int(chain.get("stored") or state.get("vector_count") or 0)
            states[key] = state
            version.index_states = states
            _bump_coverage(revision, prev, "queryable")
        attempt.status = "queryable"
        attempt.finished_at = _utcnow()
        self._stage_transition(attempt.id, "queryable", "succeeded", progress=100)
        self.session.commit()

        # 激活修订（同步版：旧 active → retired；唯一 active 由部分唯一索引兜底）
        kb = self.session.get(KnowledgeBase, revision.knowledge_base_id)
        if revision.state != "active":
            if kb.active_index_revision_id and kb.active_index_revision_id != revision.id:
                old = self.session.get(KnowledgeIndexRevision, kb.active_index_revision_id)
                if old is not None:
                    old.state = "retired"
                    old.retired_at = _utcnow()
            revision.state = "active"
            revision.activated_at = _utcnow()
            kb.active_index_revision_id = revision.id
            self.session.commit()
        # 首个文档可查询即完成开通：draft → ready（provisioning 中间态由
        # 懒建 Collection 场景跳过；ready 与回填迁移口径一致）
        if kb.status == "draft":
            kb.status = "ready"
            self.session.commit()

    # ===================== 富化 =====================

    def _dispatch_enrichment(self, attempt: DocumentProcessingAttempt) -> None:
        """富化三件套：主链已 queryable 后本进程执行（失败只标注，不影响问答）。"""
        from foundation.domains.pipeline.services.kb_enrichment_service import (
            KBEnrichmentError,
            read_chunk_text,
            run_enrichment_stage,
        )

        effective = attempt.effective_config_snapshot or {}
        enrichment = effective.get("enrichment") or {}
        chunk_path = (self._chain_result or {}).get("chunk_path")
        try:
            document_text = read_chunk_text(chunk_path)
        except KBEnrichmentError as exc:
            # 输入不可用只跳过 LLM 三件套；图谱分发照常继续
            logger.warning("[DAG] 富化输入不可用 attempt=%s：%s", attempt.id, exc)
            document_text = None
            for stage in PENDING_ENRICHMENT_STAGES:
                if enrichment.get(stage, False):
                    self._stage_transition(attempt.id, stage, "skipped", error_code="no_input")
        else:
            for stage in PENDING_ENRICHMENT_STAGES:
                if not enrichment.get(stage, False):
                    continue
                try:
                    run_enrichment_stage(self.session, attempt.id, stage, document_text)
                except Exception as exc:  # noqa: BLE001 - 单阶段失败不阻断其余富化
                    logger.warning("[DAG] 富化阶段异常 attempt=%s stage=%s：%s", attempt.id, stage, exc)
                    self._stage_transition(
                        attempt.id, stage, "failed", error_code="executor_error", message=str(exc)
                    )

        graph_enabled = bool(enrichment.get("graph"))
        if graph_enabled and self.manager is not None:
            self._enqueue_graph_jobs(attempt)

    def _enqueue_graph_jobs(self, attempt: DocumentProcessingAttempt) -> None:
        """图谱两段经既有任务链执行：携带 attempt_id 回写 trace。

        file_ids 传 document_version_id（与 KB 图谱批次统一口径）：
        _run_graph_sync 按「版本最新 attempt 的 trace.stage=chunk 产物」
        解析切块文件路径（阶段 3 图谱任务改造）。
        """
        resources = attempt.resource_snapshot or {}
        graph_store_id = (resources.get("graph") or {}).get("graph_store_id")
        namespace = (resources.get("graph") or {}).get("namespace") or ""
        if not graph_store_id:
            self._stage_transition(attempt.id, "graph_extract", "skipped", error_code="graph_store_missing")
            self._stage_transition(attempt.id, "graph_index", "skipped", error_code="graph_store_missing")
            self.session.commit()
            return
        params = {
            "attempt_id": attempt.id,
            "fencing_token": str(attempt.fencing_token),
            "knowledge_base_id": self._kb_id(attempt),
            "runtime_snapshot": {
                "resources": {"graph_store_id": graph_store_id},
                "graph_namespace": namespace,
            },
            "file_ids": [attempt.document_version_id],
        }
        self.manager.enqueue("graph", params, label=f"attempt-{attempt.id}-graph-extract")
        logger.info("[DAG] 图谱抽取已入队 attempt=%s", attempt.id)

    # ===================== 工具 =====================

    def _document(self, attempt: DocumentProcessingAttempt) -> KnowledgeDocument:
        from foundation.domains.pipeline.models.knowledge_document import (
            KnowledgeDocument,
        )

        version = self._version(attempt)
        return self.session.get(KnowledgeDocument, version.document_id)

    def _version(self, attempt: DocumentProcessingAttempt) -> DocumentVersion:
        return self.session.get(DocumentVersion, attempt.document_version_id)

    def _kb_id(self, attempt: DocumentProcessingAttempt) -> int:
        return self._document(attempt).knowledge_base_id

    def _materialize_source(
        self, attempt: DocumentProcessingAttempt, file_ext: str = ""
    ) -> str:
        """持久对象 → 本地 temp 原始文件（loader 输入；中间文件可清理）。"""
        import tempfile

        from foundation.utils.runtime_paths_util import ORIGINAL_DOCUMENT_DIR

        resources = attempt.resource_snapshot or {}
        storage = (resources.get("storage") or {})
        object_key = storage.get("object_key") or ""
        validate_object_key(object_key)
        row = self.session.get(FileStorage, int(storage["instance_id"]))
        config: dict[str, Any] = dict(row.connection_config or {})
        if row.credential_id:
            from foundation.engine.provider.credentials import (
                resolve_runtime_credential,
            )

            cred = resolve_runtime_credential({"credential_id": row.credential_id}) or {}
            for key in ("access_key", "secret_key", "api_key", "username", "password"):
                if cred.get(key):
                    config[key] = cred[key]
        driver = build_storage_driver(row.storage_type, row.id, config)

        async def _download() -> bytes:
            chunks = []
            async for chunk in driver.open_stream(object_key):
                chunks.append(chunk)
            return b"".join(chunks)

        data = asyncio.run(_download())
        ORIGINAL_DOCUMENT_DIR.mkdir(parents=True, exist_ok=True)
        # object key 为纯哈希名（无后缀）；临时文件必须带回原始扩展名，
        # 否则 loader 与 LoadDocumentService 的类型识别会失败。
        suffix = Path(object_key).suffix or (f".{file_ext}" if file_ext else "")
        target = Path(tempfile.mkstemp(dir=ORIGINAL_DOCUMENT_DIR, suffix=suffix)[1])
        target.write_bytes(data)
        return str(target)

    def _resolve_loader(
        self,
        filename: str,
        effective: dict,
        version: DocumentVersion | None = None,
    ) -> str:
        """格式组 → 解析绑定 → loader id；无绑定时取该组内置默认。"""
        source_name = (version.original_filename if version else None) or filename
        extension = Path(source_name).suffix.lower().lstrip(".")
        group = EXTENSION_FORMAT_GROUPS.get(extension)
        binding = ((effective.get("parser") or {}).get(group) or {}) if group else {}
        engine_id = binding.get("parsing_engine_id")
        if engine_id:
            from foundation.domains.ai_config.models.parsing_engine import ParsingEngine

            engine = self.session.get(ParsingEngine, int(engine_id))
            if engine is not None and engine.enabled:
                return engine.engine_name
        # 版本记录的扩展名是权威来源（标题可能被改名/无后缀）
        loader_ext = (version.file_extension if version else None) or extension
        return self._default_loader(loader_ext)

    @staticmethod
    def _default_loader(extension: str) -> str:
        from foundation.engine.processing.loader.factory import LoaderFactory

        candidates = LoaderFactory.get_loaders_for_extension(extension)
        if not candidates:
            raise RuntimeError(f"没有支持 .{extension} 的内置解析器")
        return candidates[0]

    def _embedding_binding(self, attempt: DocumentProcessingAttempt) -> dict:
        """嵌入模型信息：优先 resource_snapshot 缓存，回查 KB 单行配置。"""
        cached = (attempt.resource_snapshot or {}).get("embedding")
        if cached and cached.get("provider") and cached.get("model_name"):
            return cached
        from foundation.domains.ai_config.models.embedding_config import EmbeddingConfig
        from foundation.domains.pipeline.models.kb_config import (
            KnowledgeBaseConfig,
        )

        document = self._document(attempt)
        cfg = (
            self.session.execute(
                select(KnowledgeBaseConfig).where(
                    KnowledgeBaseConfig.knowledge_base_id == document.knowledge_base_id,
                )
            )
        ).scalar_one_or_none()
        if cfg is None or cfg.embedding_config_id is None:
            raise RuntimeError("知识库缺少嵌入配置")
        row = self.session.get(EmbeddingConfig, cfg.embedding_config_id)
        from foundation.domains.pipeline.services.kb_direct_config_service import (
            embedding_default_dimension,
            embedding_supported_dimensions,
        )

        supported = embedding_supported_dimensions(row)
        # 维度与懒建 Collection 口径一致：配置显式选择的档位优先，缺省取模型默认维度
        chosen = ((cfg.model_binding_extras or {}).get("embedding") or {}).get("dimension")
        dimension = int(chosen) if chosen in supported else embedding_default_dimension(row)
        return {
            "provider": row.provider,
            "model_name": row.model_name,
            "dimension": dimension,
            "max_input_length": getattr(row, "max_input_length", None),
        }

    def _record_stage_artifact(self, attempt_id: int, stage: str, metadata: dict[str, Any]) -> None:
        """阶段产物追加进 ``trace[stage].artifacts``（原产物登记表收敛为 JSONB）。

        JSONL 中间产物仍在 temp 目录；此处为方案 §7 的诊断产物记录
        （file_path/item_count 进 metadata，storage_uri 可后补物理地址）。
        """
        attempt = self.session.get(DocumentProcessingAttempt, attempt_id)
        if attempt is None:
            return
        trace = [dict(item) for item in (attempt.trace or [])]
        target = _trace_stage(trace, stage)
        if target is None:
            return
        artifact_type = f"{stage}_output"
        artifacts = [dict(a) for a in (target.get("artifacts") or [])]
        entry = next(
            (a for a in artifacts if a.get("artifact_type") == artifact_type), None
        )
        if entry is not None:
            entry["metadata"] = dict(metadata)
            if not entry.get("storage_uri") and metadata.get("file_path"):
                entry["storage_uri"] = str(metadata["file_path"])
        else:
            artifacts.append({
                "artifact_type": artifact_type,
                "storage_uri": str(metadata.get("file_path") or "") or None,
                "metadata": dict(metadata),
            })
        target["artifacts"] = artifacts
        attempt.trace = trace
        self.session.commit()

    def _stage_transition(
        self,
        attempt_id: int,
        stage: str,
        status: str,
        *,
        progress: float | None = None,
        error_code: str | None = None,
        message: str | None = None,
    ) -> None:
        def _mutate(item: dict[str, Any]) -> None:
            item["status"] = status
            if progress is not None:
                item["progress"] = progress
            if status in ("running",):
                item["started_at"] = item.get("started_at") or _utcnow().isoformat()
            if status in ("succeeded", "failed", "skipped", "cancelled"):
                item["finished_at"] = _utcnow().isoformat()
            if error_code:
                item["error_code"] = error_code
            if message:
                # 失败原因随阶段冻结进 trace（截断防异常消息过长撑爆 JSONB）
                item["message"] = str(message)[:500]

        _update_trace_stage(self.session, attempt_id, stage, _mutate)

    def _ensure_active(self, attempt_id: int) -> None:
        attempt = self.session.get(DocumentProcessingAttempt, attempt_id)
        if attempt is None or attempt.status == "cancelled":
            raise RuntimeError("Attempt 已取消，终止主链（fencing）")

    def _fail_attempt(self, attempt: DocumentProcessingAttempt, exc: Exception) -> None:
        logger.error("[DAG] Attempt %s 主链失败：%s", attempt.id, exc)
        attempt.status = "failed"
        attempt.error = {"message": str(exc), "at": _utcnow().isoformat()}
        attempt.finished_at = _utcnow()
        now_iso = _utcnow().isoformat()
        trace = [dict(item) for item in (attempt.trace or [])]
        for item in trace:
            if item.get("status") in ("running", "queued"):
                was_running = item.get("status") == "running"
                item["status"] = "failed" if was_running else "skipped"
                item["finished_at"] = now_iso
                item["error_code"] = item.get("error_code") or "main_chain_failed"
                # 失败阶段冻结具体异常消息；排队中阶段标注跳过原因
                item["message"] = str(exc)[:500] if was_running else "前置阶段失败，已跳过"
        attempt.trace = trace
        version = self._version(attempt)
        revision = self.session.get(KnowledgeIndexRevision, attempt.index_revision_id)
        states = dict(version.index_states or {})
        key = str(attempt.index_revision_id)
        state = states.get(key)
        if state is not None:
            prev = state.get("query_state")
            state = dict(state)
            state["query_state"] = "failed"
            states[key] = state
            version.index_states = states
            _bump_coverage(revision, prev, "failed")
        self.session.commit()

    def _mark_remaining_stages(self, attempt_id: int, status: str) -> None:
        attempt = self.session.get(DocumentProcessingAttempt, attempt_id)
        if attempt is None:
            return
        trace = [dict(item) for item in (attempt.trace or [])]
        now_iso = _utcnow().isoformat()
        changed = False
        for item in trace:
            if item.get("status") in ("queued", "running"):
                item["status"] = status
                item["finished_at"] = now_iso
                changed = True
        if changed:
            attempt.trace = trace
        self.session.commit()


def record_stage_progress(session: Session, attempt_id: int, stage: str, value: float) -> None:
    """图谱任务等异步链路回写进度（worker 侧复用同一 trace）。"""
    def _mutate(item: dict[str, Any]) -> None:
        item["progress"] = max(0.0, min(100.0, float(value)))

    _update_trace_stage(session, attempt_id, stage, _mutate)
