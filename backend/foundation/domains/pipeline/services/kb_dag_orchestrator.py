"""KB 直配 DAG 编排器（Weknora 直配模式 · 方案 §7 标准流水线）。

worker 线程内按冻结快照执行一条 Attempt 的完整 DAG：

- 主链 ``parse → chunk → embed → vector_index → queryable``：复用既有
  四个流水线服务（load/chunk/embed/store 能力），输出产物仍走产物登记表
  与 temp 中间目录；原文件来自 StorageDriver 持久对象（按需物化）。
- 主链成功即 ``queryable``：document_index_states 置可查询 + 认领
  active_attempt + chunk/vector 计数，并激活索引修订——富化不阻塞 RAG。
- 富化：summary/auto_tag/questions 本期置 skipped(executor_pending)，
  Trace 可见；图谱（graph_extract/graph_index）经既有图谱任务链执行，
  携带 attempt_id 回写 StageRun。
- fencing：每段执行前复核 Attempt 状态与令牌；取消后迟到写入被拒绝，
  不触碰索引状态。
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
    DocumentProcessingStageRun,
)
from foundation.domains.pipeline.models.kb_index import KnowledgeIndexRevision
from foundation.domains.pipeline.models.knowledge_base import KnowledgeBase
from foundation.domains.pipeline.models.knowledge_document import (
    DocumentIndexState,
    DocumentVersion,
    KnowledgeDocument,
)
from foundation.engine.provider.storage import build_storage_driver, validate_object_key

logger = logging.getLogger(__name__)

#: 扩展名 → 格式组（方案 §5 knowledge_base_parser_bindings.format_group）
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


class KBDagOrchestrator:
    """worker 线程内执行一条 KB 直配 Attempt 的标准 DAG。"""

    def __init__(self, session: Session, manager: Any | None = None):
        self.session = session
        self.manager = manager
        self._chain_result: dict[str, Any] = {}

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

        # parse：物化源对象 → 本地 temp → LoadDocumentService
        local_path = self._materialize_source(attempt, file_ext)
        loader_id = self._resolve_loader(document.title, effective, version)
        self._stage_transition(attempt.id, "parse", "running")
        loaded_path, loaded_doc_id = self._run_parse(
            local_path, loader_id, effective, file_ext
        )
        self._stage_transition(attempt.id, "parse", "succeeded", progress=100)
        self._record_stage_artifact(attempt.id, "parse", {"file_path": str(loaded_path), "loader": loader_id})

        self._ensure_active(attempt.id)

        # chunk
        chunk_cfg = dict(effective.get("chunk") or {})
        chunk_params = dict(chunk_cfg.get("chunk_params") or {})
        chunk_params.update(chunk_cfg.get("overrides") or {})
        self._stage_transition(attempt.id, "chunk", "running")
        chunk_result = self._run_chunk(
            loaded_doc_id, chunk_cfg.get("chunk_strategy_code", "simple"), chunk_params
        )
        self._stage_transition(attempt.id, "chunk", "succeeded", progress=100)
        self._record_stage_artifact(
            attempt.id, "chunk",
            {"file_path": str(chunk_result["file_path"]),
             "item_count": int(((chunk_result.get("metadata") or {}).get("chunk") or {}).get("total") or 0),
             "strategy": chunk_cfg.get("chunk_strategy_code", "simple")},
        )

        # embed
        embed_binding = self._embedding_binding(attempt)
        self._stage_transition(attempt.id, "embed", "running")
        # embed 以 chunk 产物的 metadata.id 检索切块文件（非输出文件名 stem）
        chunk_artifact_id = (
            str((chunk_result.get("metadata") or {}).get("id") or "")
            or Path(chunk_result["file_path"]).stem
        )
        embedded_path = self._run_embed(
            chunk_artifact_id,
            embed_binding,
            resources,
        )
        self._stage_transition(attempt.id, "embed", "succeeded", progress=100)
        self._record_stage_artifact(attempt.id, "embed", {"file_path": str(embedded_path)})

        # vector_index
        collection = (resources.get("collection") or {})
        self._stage_transition(attempt.id, "vector_index", "running")
        stored = self._run_vector_index(
            embedded_path,
            collection,
            embed_binding,
        )
        self._stage_transition(attempt.id, "vector_index", "succeeded", progress=100)
        self._record_stage_artifact(
            attempt.id, "vector_index",
            {"stored_count": stored, "collection": collection.get("physical_name")},
        )
        self._chain_result = {
            "stored": stored,
            "chunk_path": str(chunk_result["file_path"]),
            "chunk_artifact_id": Path(chunk_result["file_path"]).stem,
            "chunk_total": int(((chunk_result.get("metadata") or {}).get("chunk") or {}).get("total") or 0),
        }
        return self._chain_result

    def _run_parse(
        self, local_path: str, loader_id: str, effective: dict, file_ext: str = ""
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
            done = next((e for e in reversed(events) if e.get("type") == "done"), None)
            if not done or not done.get("file_path"):
                raise RuntimeError("解析未产出已加载文档")
            doc_id = (done.get("metadata") or {}).get("doc_id")
            if not doc_id:
                from foundation.utils.identity_util import derive_doc_id

                doc_id = derive_doc_id(local_path)
            return str(done["file_path"]), str(doc_id)

        return asyncio.run(_consume())

    def _run_chunk(self, loaded_file_id: str, strategy: str, params: dict) -> dict:
        from foundation.domains.pipeline.services.chunk_pipeline_service import (
            ChunkDocumentService,
        )

        result = ChunkDocumentService().chunk_document(
            file_id=loaded_file_id,
            chunk_strategy_code=strategy,
            chunk_strategy_params=params or None,
            db=self.session,
        )
        if not result.get("success", False):
            raise RuntimeError(f"切块失败：{result.get('message') or '未知错误'}")
        return result

    def _run_embed(self, chunk_file_id: str, embed_binding: dict, resources: dict) -> str:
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
        done = next((e for e in reversed(events) if e.get("type") == "done"), None)
        data = (done or {}).get("data") or {}
        file_path = data.get("file_path") or (done or {}).get("file_path")
        if not file_path:
            raise RuntimeError("嵌入未产出向量文件")
        return str(file_path)

    def _run_vector_index(self, embedded_path: str, collection: dict, embed_binding: dict) -> int:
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
            if isinstance(event, dict) and event.get("type") == "done":
                stored = int(event.get("stored_count") or 0)
        return stored

    # ===================== queryable / 激活 =====================

    def _mark_queryable(self, attempt: DocumentProcessingAttempt, chain: dict) -> None:
        self._stage_transition(attempt.id, "queryable", "running")
        state = (
            self.session.execute(
                select(DocumentIndexState).where(
                    DocumentIndexState.document_version_id == attempt.document_version_id,
                    DocumentIndexState.index_revision_id == attempt.index_revision_id,
                )
            )
        ).scalar_one_or_none()
        if state is not None:
            state.query_state = "queryable"
            state.active_attempt_id = attempt.id
            state.indexed_at = _utcnow()
            state.chunk_count = int(chain.get("chunk_total") or state.chunk_count)
            state.vector_count = int(chain.get("stored") or state.vector_count)
        attempt.status = "queryable"
        attempt.finished_at = _utcnow()
        self._stage_transition(attempt.id, "queryable", "succeeded", progress=100)
        self.session.commit()

        # 激活修订（同步版：旧 active → retired；唯一 active 由部分唯一索引兜底）
        revision = self.session.get(KnowledgeIndexRevision, attempt.index_revision_id)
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
                    self._stage_transition(attempt.id, stage, "failed", error_code="executor_error")

        graph_enabled = bool(enrichment.get("graph"))
        if graph_enabled and self.manager is not None:
            self._enqueue_graph_jobs(attempt)

    def _enqueue_graph_jobs(self, attempt: DocumentProcessingAttempt) -> None:
        """图谱两段经既有任务链执行：携带 attempt_id 回写 StageRun。"""
        resources = attempt.resource_snapshot or {}
        graph_store_id = (resources.get("graph") or {}).get("graph_store_id")
        namespace = (resources.get("graph") or {}).get("namespace") or ""
        chunk_artifact_id = (self._chain_result or {}).get("chunk_artifact_id")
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
            "file_ids": [chunk_artifact_id] if chunk_artifact_id else [],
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
        """嵌入模型信息：优先 resource_snapshot 缓存，回查绑定行。"""
        cached = (attempt.resource_snapshot or {}).get("embedding")
        if cached and cached.get("provider") and cached.get("model_name"):
            return cached
        from foundation.domains.ai_config.models.embedding_config import EmbeddingConfig
        from foundation.domains.pipeline.models.kb_config import (
            KnowledgeBaseModelBinding,
        )

        document = self._document(attempt)
        binding = (
            self.session.execute(
                select(KnowledgeBaseModelBinding).where(
                    KnowledgeBaseModelBinding.knowledge_base_id == document.knowledge_base_id,
                    KnowledgeBaseModelBinding.role == "embedding",
                )
            )
        ).scalar_one_or_none()
        if binding is None:
            raise RuntimeError("知识库缺少嵌入绑定")
        row = self.session.get(EmbeddingConfig, binding.embedding_config_id)
        dims = row.dimensions or []
        dimension = max(dims) if isinstance(dims, list) and dims else None
        return {
            "provider": row.provider,
            "model_name": row.model_name,
            "dimension": dimension,
            "max_input_length": getattr(row, "max_input_length", None),
        }

    def _record_stage_artifact(self, attempt_id: int, stage: str, metadata: dict[str, Any]) -> None:
        """阶段产物双写 document_processing_artifacts（stage_run 关联）。

        JSONL 中间产物仍在 temp 目录、登记表承载文件链；此处为方案 §7 的
        诊断产物模型补齐 stage_run 维度（file_path/item_count 进 metadata）。
        """
        from foundation.domains.pipeline.models.document_processing import (
            DocumentProcessingArtifact,
        )

        run = (
            self.session.execute(
                select(DocumentProcessingStageRun).where(
                    DocumentProcessingStageRun.attempt_id == attempt_id,
                    DocumentProcessingStageRun.stage == stage,
                    DocumentProcessingStageRun.retry_count == 0,
                )
            )
        ).scalar_one_or_none()
        if run is None:
            return
        existing = (
            self.session.execute(
                select(DocumentProcessingArtifact).where(
                    DocumentProcessingArtifact.stage_run_id == run.id,
                    DocumentProcessingArtifact.artifact_type == f"{stage}_output",
                )
            )
        ).scalar_one_or_none()
        if existing is not None:
            existing.metadata_json = metadata
        else:
            self.session.add(
                DocumentProcessingArtifact(
                    stage_run_id=run.id,
                    artifact_type=f"{stage}_output",
                    metadata_json=metadata,
                )
            )
        self.session.commit()

    def _stage_transition(
        self,
        attempt_id: int,
        stage: str,
        status: str,
        *,
        progress: float | None = None,
        error_code: str | None = None,
    ) -> None:
        run = (
            self.session.execute(
                select(DocumentProcessingStageRun).where(
                    DocumentProcessingStageRun.attempt_id == attempt_id,
                    DocumentProcessingStageRun.stage == stage,
                    DocumentProcessingStageRun.retry_count == 0,
                )
            )
        ).scalar_one_or_none()
        if run is None:
            return
        run.status = status
        if progress is not None:
            run.progress = progress
        if status in ("running",):
            run.started_at = run.started_at or _utcnow()
        if status in ("succeeded", "failed", "skipped", "cancelled"):
            run.finished_at = _utcnow()
        if error_code:
            run.error_code = error_code
        self.session.commit()

    def _ensure_active(self, attempt_id: int) -> None:
        attempt = self.session.get(DocumentProcessingAttempt, attempt_id)
        if attempt is None or attempt.status == "cancelled":
            raise RuntimeError("Attempt 已取消，终止主链（fencing）")

    def _fail_attempt(self, attempt: DocumentProcessingAttempt, exc: Exception) -> None:
        logger.error("[DAG] Attempt %s 主链失败：%s", attempt.id, exc)
        attempt.status = "failed"
        attempt.error = {"message": str(exc), "at": _utcnow().isoformat()}
        attempt.finished_at = _utcnow()
        for run in (
            self.session.execute(
                select(DocumentProcessingStageRun).where(
                    DocumentProcessingStageRun.attempt_id == attempt.id,
                    DocumentProcessingStageRun.status.in_(("running", "queued")),
                )
            )
        ).scalars():
            run.status = "failed" if run.status == "running" else "skipped"
            run.finished_at = _utcnow()
            run.error_code = run.error_code or "main_chain_failed"
        state = (
            self.session.execute(
                select(DocumentIndexState).where(
                    DocumentIndexState.document_version_id == attempt.document_version_id,
                    DocumentIndexState.index_revision_id == attempt.index_revision_id,
                )
            )
        ).scalar_one_or_none()
        if state is not None:
            state.query_state = "failed"
        self.session.commit()

    def _mark_remaining_stages(self, attempt_id: int, status: str) -> None:
        for run in (
            self.session.execute(
                select(DocumentProcessingStageRun).where(
                    DocumentProcessingStageRun.attempt_id == attempt_id,
                    DocumentProcessingStageRun.status.in_(("queued", "running")),
                )
            )
        ).scalars():
            run.status = status
            run.finished_at = _utcnow()
        self.session.commit()


def record_stage_progress(session: Session, attempt_id: int, stage: str, value: float) -> None:
    """图谱任务等异步链路回写进度（worker 侧复用同表）。"""
    run = (
        session.execute(
            select(DocumentProcessingStageRun).where(
                DocumentProcessingStageRun.attempt_id == attempt_id,
                DocumentProcessingStageRun.stage == stage,
                DocumentProcessingStageRun.retry_count == 0,
            )
        )
    ).scalar_one_or_none()
    if run is None:
        return
    run.progress = max(0.0, min(100.0, float(value)))
    session.commit()
