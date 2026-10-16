"""知识库文档接入服务（Weknora 直配模式 · 方案 §7）。

一次上传 = 文档（幂等 external_id）+ 不可变版本 + 持久存储位置
（``version.storage_locations`` JSONB 追加，StorageDriver 相对 key）+
入队即冻结的加工 Attempt（effective_config_snapshot = KB 单行直配 +
白名单覆写）+ 预建阶段 Trace（主链 + 富化，``attempt.trace`` JSONB）+
索引状态（``version.index_states[str(revision_id)]``，主链完成转
queryable —— Wave C-2 worker）。

覆写白名单：仅解析器/OCR/表格/切块/富化；禁止覆盖嵌入模型、向量库、
文件存储、索引 revision 或物理 Collection。
"""

from __future__ import annotations

import hashlib
import logging
import uuid
from collections.abc import AsyncIterator
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from foundation.domains.ai_config.models.embedding_config import EmbeddingConfig
from foundation.domains.ai_config.models.file_storage import FileStorage
from foundation.domains.ai_config.models.vector_database import VectorDatabase
from foundation.domains.pipeline.models.document_processing import (
    DocumentProcessingAttempt,
)
from foundation.domains.pipeline.models.kb_config import KnowledgeBaseConfig
from foundation.domains.pipeline.models.knowledge_base import KnowledgeBase
from foundation.domains.pipeline.models.knowledge_document import (
    DocumentVersion,
    KnowledgeDocument,
)
from foundation.engine.provider.storage import build_storage_driver, validate_object_key

logger = logging.getLogger(__name__)

#: 上传覆写白名单（方案 §7「上传时覆写」）
OVERRIDE_WHITELIST = {
    "parser", "ocr", "table", "chunk", "enrichment",
    "disable_summary", "disable_auto_tag", "disable_questions", "disable_graph",
}

#: 主链阶段（顺序）
MAIN_CHAIN_STAGES = ("parse", "chunk", "embed", "vector_index", "queryable")
ENRICHMENT_STAGES = ("summary", "auto_tag", "questions")

#: 完整阶段顺序（取消/重跑按此定位）
STAGE_ORDER = (
    "source_stored",) + MAIN_CHAIN_STAGES + ENRICHMENT_STAGES + (
    "graph_extract", "graph_index",
)

_MAX_BYTES = 512 * 1024 * 1024


def _utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _trace_element(
    stage: str,
    status: str,
    *,
    progress: float = 0.0,
    started_at: str | None = None,
    finished_at: str | None = None,
) -> dict[str, Any]:
    """构造 trace 元素（字段集与 DocumentProcessingAttempt.trace 约定一致）。"""
    return {
        "stage": stage,
        "status": status,
        "progress": progress,
        "retry_count": 0,
        "queue_task_id": None,
        "error_code": None,
        "error_detail": None,
        "started_at": started_at,
        "finished_at": finished_at,
        "artifacts": [],
    }


class KBDocumentIntakeError(RuntimeError):
    """文档接入失败（资源缺失/覆写越界/存储写入失败）。"""


class KBDocumentIntakeService:
    def __init__(self, session: AsyncSession):
        self.session = session

    # ===================== 接入 =====================

    async def ingest_document(
        self,
        kb_id: int,
        *,
        filename: str,
        content_stream: AsyncIterator[bytes],
        mime_type: str = "application/octet-stream",
        folder_path: str | None = None,
        tags: list[str] | None = None,
        overrides: dict[str, Any] | None = None,
        external_id: str | None = None,
        source_type: str = "upload",
    ) -> dict[str, Any]:
        """上传并接入一个文档版本：落盘 → 冻结快照 → 预建阶段 → 入队。"""
        kb = await self.session.get(KnowledgeBase, kb_id)
        if kb is None or kb.deleted_flag:
            raise KBDocumentIntakeError(f"知识库不存在：{kb_id}")
        if not kb.storage_instance_id:
            raise KBDocumentIntakeError(f"知识库 {kb_id} 未绑定文件存储实例")

        clean_overrides = self._clean_overrides(overrides)

        # 1. 文档主数据（external_id 幂等）
        document = await self._resolve_document(
            kb_id, filename, folder_path, tags or [], external_id, source_type
        )

        # 2. 流式读入 + sha256（接入层一次读全：上限 512MB，与旧直传口径一致）
        data = bytearray()
        async for chunk in content_stream:
            data.extend(chunk)
            if len(data) > _MAX_BYTES:
                raise KBDocumentIntakeError(f"文件超过上限 {_MAX_BYTES // (1024 * 1024)}MB")
        payload = bytes(data)
        content_hash = hashlib.sha256(payload).hexdigest()
        bytes_len = len(payload)

        # 3. 不可变版本（内容 hash 去重：同内容重传不建新版本）
        version = await self._dedupe_or_create_version(
            document, content_hash, mime_type, bytes_len, clean_overrides, filename
        )

        # 4. 持久存储位置（source 角色主副本；本地/对象存储统一 StorageDriver）
        storage_row = await self.session.get(FileStorage, kb.storage_instance_id)
        if storage_row is None or storage_row.deleted_flag:
            raise KBDocumentIntakeError(f"文件存储实例不可用：{kb.storage_instance_id}")

        async def _stream() -> AsyncIterator[bytes]:
            yield payload

        object_key = (
            f"knowledge-bases/{kb_id}/documents/{version.id}/source/{content_hash}"
        )
        validate_object_key(object_key)
        driver = build_storage_driver(
            storage_row.storage_type, storage_row.id,
            self._merged_storage_config(storage_row),
        )
        try:
            stat = await driver.put_stream(object_key, _stream(), length=bytes_len)
        except Exception as e:
            raise KBDocumentIntakeError(f"文档写入存储失败：{e}") from e
        if stat.bytes != bytes_len:
            raise KBDocumentIntakeError("文档写入长度不符")

        locations = [dict(item) for item in (version.storage_locations or [])]
        existing_source = next(
            (
                item for item in locations
                if item.get("object_role") == "source"
                and bool(item.get("is_primary"))
                and item.get("state") == "available"
            ),
            None,
        )
        if existing_source is None:
            locations.append({
                "storage_instance_id": storage_row.id,
                "object_role": "source",
                "object_key": object_key,
                "checksum": content_hash,
                "bytes": bytes_len,
                "state": "available",
                "is_primary": True,
            })
            # JSON 列整体赋新值，确保变更检测（就地 append 不触发 UPDATE）
            version.storage_locations = locations

        # 5. 目标修订 + 懒建 Collection（首个可索引文档触发）
        # 延迟导入：provisioning 归并行改造面（改读单表配置），避免模块级耦合
        from foundation.domains.pipeline.services.kb_collection_provisioning_service import (
            KBCollectionProvisioningService,
        )

        provisioning = KBCollectionProvisioningService(self.session)
        revision = await provisioning.target_revision(kb)
        collection_entry = await provisioning.ensure_primary_collection(kb_id)

        # 6. 冻结快照 + Attempt（fencing_token）——worker 只消费快照，不回查配置漂移
        cfg = await self._kb_config(kb_id)
        effective_config = self._effective_config(cfg, clean_overrides)
        vector_db_row = await self.session.get(VectorDatabase, cfg.vector_database_id)
        embedding_row = await self.session.get(EmbeddingConfig, cfg.embedding_config_id)
        resource_snapshot = {
            "storage": {
                "instance_id": storage_row.id,
                "object_key": object_key,
                "checksum": content_hash,
                "bytes": bytes_len,
            },
            "index_revision": {
                "id": revision.id,
                "revision": revision.revision,
                "config_revision": revision.config_revision,
                "compatibility_fingerprint": revision.compatibility_fingerprint,
            },
            "collection": {
                # provisioning 返回 manifest 条目（name/metric）；快照沿用
                # physical_name/distance_metric 口径供 worker 消费
                "id": None,
                "physical_name": collection_entry.get("name"),
                "dimension": collection_entry.get("dimension"),
                "distance_metric": collection_entry.get("metric"),
                "provider": vector_db_row.provider,
                "vector_db_name": vector_db_row.vector_db_name,
            },
            "embedding": {
                "config_id": embedding_row.id,
                "provider": embedding_row.provider,
                "model_name": embedding_row.model_name,
                "dimension": collection_entry.get("dimension"),
                "max_input_length": getattr(embedding_row, "max_input_length", None),
            },
            "graph": {
                "graph_store_id": cfg.graph_store_id,
                "namespace": cfg.graph_namespace or "",
            },
        }
        attempt = DocumentProcessingAttempt(
            document_version_id=version.id,
            index_revision_id=revision.id,
            status="queued",
            effective_config_snapshot=effective_config,
            resource_snapshot=resource_snapshot,
            fencing_token=uuid.uuid4(),
        )
        self.session.add(attempt)
        await self.session.flush()

        # 7. 预建阶段 Trace（source_stored 即刻完成；主链排队；富化按配置排队/跳过）
        now_iso = _utcnow().isoformat()
        trace: list[dict[str, Any]] = [
            _trace_element(
                "source_stored", "succeeded",
                progress=100, started_at=now_iso, finished_at=now_iso,
            )
        ]
        for stage in MAIN_CHAIN_STAGES:
            trace.append(_trace_element(stage, "queued"))
        enrichment = effective_config.get("enrichment", {})
        graph_enabled = bool(enrichment.get("graph"))
        for stage in ENRICHMENT_STAGES:
            enabled = enrichment.get(stage, True)
            trace.append(_trace_element(stage, "queued" if enabled else "skipped"))
        for stage in ("graph_extract", "graph_index"):
            trace.append(
                _trace_element(stage, "queued" if graph_enabled else "skipped")
            )
        attempt.trace = trace

        # 8. 索引状态（pending；主链完成转 queryable —— Wave C-2 worker）
        # 每版本×修订唯一：重试/重传复用既有键
        states = dict(version.index_states or {})
        key = str(revision.id)
        if key not in states:
            states[key] = {
                "query_state": "pending",
                "graph_state": "pending" if graph_enabled else "not_requested",
                "active_attempt_id": None,
                "chunk_count": 0,
                "vector_count": 0,
                "indexed_at": None,
            }
            version.index_states = states

        document.current_version_id = version.id
        await self.session.commit()

        return {
            "document_id": document.id,
            "document_version_id": version.id,
            "version_no": version.version_no,
            "attempt_id": attempt.id,
            "fencing_token": str(attempt.fencing_token),
            "object_key": object_key,
            "checksum": content_hash,
            "bytes": bytes_len,
            "index_revision": revision.revision,
            "collection": collection_entry.get("name"),
        }

    # ===================== 取消 / 重跑 =====================

    async def cancel_attempt(self, attempt_id: int) -> bool:
        """取消未完成 Attempt：状态置 cancelled；迟到 worker 经 fencing 拒绝回写。"""
        attempt = await self.session.get(DocumentProcessingAttempt, attempt_id)
        if attempt is None or attempt.status in ("queryable", "failed", "cancelled"):
            return False
        attempt.status = "cancelled"
        attempt.finished_at = _utcnow()
        trace = [dict(item) for item in (attempt.trace or [])]
        now_iso = _utcnow().isoformat()
        changed = False
        for item in trace:
            if item.get("status") in ("queued", "running"):
                item["status"] = "cancelled"
                item["finished_at"] = now_iso
                changed = True
        if changed:
            attempt.trace = trace
        await self.session.commit()
        return True

    async def retry_from_stage(self, attempt_id: int, from_stage: str) -> dict[str, Any]:
        """从失败阶段新建 Attempt：沿用原 Attempt 的资源快照（不换模型/向量库/图库）。"""
        origin = await self.session.get(DocumentProcessingAttempt, attempt_id)
        if origin is None:
            raise KBDocumentIntakeError(f"Attempt 不存在：{attempt_id}")
        version = await self.session.get(DocumentVersion, origin.document_version_id)
        document = await self.session.get(KnowledgeDocument, version.document_id)
        new_attempt = DocumentProcessingAttempt(
            document_version_id=origin.document_version_id,
            index_revision_id=origin.index_revision_id,
            status="queued",
            effective_config_snapshot=origin.effective_config_snapshot,
            resource_snapshot=origin.resource_snapshot,
            fencing_token=uuid.uuid4(),
        )
        self.session.add(new_attempt)
        await self.session.flush()
        from_idx = STAGE_ORDER.index(from_stage) if from_stage in STAGE_ORDER else 0
        trace: list[dict[str, Any]] = []
        for idx, stage in enumerate(STAGE_ORDER):
            if stage == "source_stored":
                trace.append(_trace_element(stage, "succeeded", progress=100))
            elif idx >= from_idx:
                trace.append(_trace_element(stage, "queued"))
            else:
                trace.append(_trace_element(stage, "skipped"))
        new_attempt.trace = trace
        states = dict(version.index_states or {})
        key = str(origin.index_revision_id)
        if key in states:
            state = dict(states[key])
            state["query_state"] = "pending"
            states[key] = state
            version.index_states = states
        document.updated_at = _utcnow()
        await self.session.commit()
        return {
            "attempt_id": new_attempt.id,
            "fencing_token": str(new_attempt.fencing_token),
            "from_stage": from_stage,
        }

    # ===================== 内部工具 =====================

    def _clean_overrides(self, overrides: dict[str, Any] | None) -> dict[str, Any]:
        """仅保留白名单键；越界键直接报错（宁可拒绝也不静默丢弃）。"""
        cleaned: dict[str, Any] = {}
        for key, value in (overrides or {}).items():
            if key in OVERRIDE_WHITELIST:
                cleaned[key] = value
            else:
                raise KBDocumentIntakeError(
                    f"覆写键 {key!r} 不在白名单（禁止覆盖嵌入模型/向量库/文件存储/索引修订）"
                )
        return cleaned

    async def _kb_config(self, kb_id: int) -> KnowledgeBaseConfig:
        """取 KB 单行直配配置（原六表收敛为 KnowledgeBaseConfig）。"""
        row = (
            await self.session.execute(
                select(KnowledgeBaseConfig).where(
                    KnowledgeBaseConfig.knowledge_base_id == kb_id
                )
            )
        ).scalar_one_or_none()
        if row is None:
            raise KBDocumentIntakeError(f"知识库 {kb_id} 缺少直配配置")
        return row

    async def _resolve_document(
        self,
        kb_id: int,
        filename: str,
        folder_path: str | None,
        tags: list[str],
        external_id: str | None,
        source_type: str,
    ) -> KnowledgeDocument:
        if external_id:
            existing = (
                await self.session.execute(
                    select(KnowledgeDocument).where(
                        KnowledgeDocument.knowledge_base_id == kb_id,
                        KnowledgeDocument.source_type == source_type,
                        KnowledgeDocument.external_id == external_id,
                        KnowledgeDocument.deleted_flag.is_(False),
                    )
                )
            ).scalar_one_or_none()
        else:
            # 无外部幂等键时按「同名 + 同目录」匹配：同名重传即文件替换（新版本），
            # 不新建文档行（方案 §7：文件替换只创建新版本，不覆写旧对象）
            existing = (
                await self.session.execute(
                    select(KnowledgeDocument).where(
                        KnowledgeDocument.knowledge_base_id == kb_id,
                        KnowledgeDocument.source_type == source_type,
                        KnowledgeDocument.title == filename,
                        (
                            KnowledgeDocument.folder_path.is_(None)
                            if not folder_path
                            else KnowledgeDocument.folder_path == folder_path
                        ),
                        KnowledgeDocument.deleted_flag.is_(False),
                    )
                )
            ).scalar_one_or_none()
        if existing is not None:
            existing.tags = tags or []
            return existing
        document = KnowledgeDocument(
            knowledge_base_id=kb_id,
            title=filename,
            source_type=source_type,
            external_id=external_id,
            folder_path=folder_path,
            tags=tags or [],
            lifecycle_state="active",
        )
        self.session.add(document)
        await self.session.flush()
        return document

    async def _dedupe_or_create_version(
        self,
        document: KnowledgeDocument,
        content_hash: str,
        mime_type: str,
        bytes_len: int,
        overrides: dict[str, Any],
        filename: str | None = None,
    ) -> DocumentVersion:
        existing = (
            await self.session.execute(
                select(DocumentVersion).where(
                    DocumentVersion.document_id == document.id,
                    DocumentVersion.content_hash == content_hash,
                )
            )
        ).scalar_one_or_none()
        if existing is not None:
            return existing
        last = (
            await self.session.execute(
                select(DocumentVersion.version_no)
                .where(DocumentVersion.document_id == document.id)
                .order_by(DocumentVersion.version_no.desc())
                .limit(1)
            )
        ).scalar()
        suffix = Path(filename).suffix.lower().lstrip(".") if filename else ""
        version = DocumentVersion(
            document_id=document.id,
            version_no=(last or 0) + 1,
            content_hash=content_hash,
            mime_type=mime_type,
            bytes=bytes_len,
            original_filename=filename,
            file_extension=suffix or None,
            process_overrides=overrides,
        )
        self.session.add(version)
        await self.session.flush()
        return version

    def _effective_config(
        self, cfg: KnowledgeBaseConfig, overrides: dict[str, Any]
    ) -> dict[str, Any]:
        """KB 单行直配 + 覆写合并 → 冻结进 Attempt。"""
        enrichment_cfg = dict(cfg.enrichment_config or {})
        enrichment = {
            "summary": enrichment_cfg.get("summary", True) and not overrides.get("disable_summary", False),
            "auto_tag": enrichment_cfg.get("auto_tag", True) and not overrides.get("disable_auto_tag", False),
            "questions": enrichment_cfg.get("questions", False) and not overrides.get("disable_questions", False),
            "graph": bool(cfg.graph_enabled) and not overrides.get("disable_graph", False),
        }

        parser: dict[str, Any] = {}
        for route in cfg.parser_routes or []:
            if not isinstance(route, dict):
                continue
            group = route.get("format_group")
            if not group or not route.get("enabled", True):
                continue
            parser[str(group)] = {
                "parsing_engine_id": route.get("parsing_engine_id"),
                "fallback_engine_id": route.get("fallback_engine_id"),
                "parameter_overrides": dict(route.get("parameter_overrides") or {}),
            }

        media_cfg = dict(cfg.media_config or {})
        model_roles = {
            "embedding": cfg.embedding_config_id,
            "reranker": cfg.rerank_config_id,
            "summary": cfg.summary_llm_config_id,
            "metadata": cfg.metadata_llm_config_id,
            "question_generation": cfg.question_llm_config_id,
            "graph_extract": cfg.graph_extract_llm_config_id,
        }

        return {
            "parser": parser,
            "parser_override": overrides.get("parser") or {},
            "chunk": {
                "chunk_strategy_code": cfg.chunk_strategy_code,
                "chunk_params": dict(cfg.chunk_config or {}),
                "overrides": overrides.get("chunk") or {},
            },
            "ocr": overrides.get("ocr") or dict(cfg.ocr_config or {}),
            "table": overrides.get("table") or dict(cfg.table_config or {}),
            "enrichment": enrichment,
            "media": {
                "image_enabled": bool(media_cfg.get("image_enabled")),
                "audio_enabled": bool(media_cfg.get("audio_enabled")),
            },
            "models": {
                role: {"config_id": config_id, "enabled": True}
                for role, config_id in model_roles.items()
                if config_id is not None
            },
        }

    @staticmethod
    def _merged_storage_config(row: FileStorage) -> dict[str, Any]:
        """connection_config + 凭据库敏感参数（AccessKey 等）合并后交驱动。"""
        config: dict[str, Any] = dict(row.connection_config or {})
        if row.credential_id:
            from foundation.engine.provider.credentials import (
                resolve_runtime_credential,
            )

            cred = resolve_runtime_credential({"credential_id": row.credential_id}) or {}
            for key in ("access_key", "secret_key", "api_key", "username", "password"):
                if cred.get(key):
                    config[key] = cred[key]
        return config
