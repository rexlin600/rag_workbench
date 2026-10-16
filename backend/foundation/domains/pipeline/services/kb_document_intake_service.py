"""知识库文档接入服务（Weknora 直配模式 · 方案 §7）。

一次上传 = 文档（幂等 external_id）+ 不可变版本 + 持久存储对象
（StorageDriver 相对 key）+ 入队即冻结的加工 Attempt（effective_config_
snapshot = KB 配置 + 白名单覆写）+ 预建 StageRun（主链 + 富化）+ 索引状态。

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
    DocumentProcessingStageRun,
)
from foundation.domains.pipeline.models.kb_config import (
    KnowledgeBaseGraphConfig,
    KnowledgeBaseIndexConfig,
    KnowledgeBaseMediaConfig,
    KnowledgeBaseModelBinding,
    KnowledgeBaseParserBinding,
    KnowledgeBaseProcessingConfig,
)


async def _embedding_config_id(kb_id: int, session) -> int:
    """取 KB 嵌入绑定的目标配置行 ID（直配校验保证存在）。"""
    binding = (
        await session.execute(
            select(KnowledgeBaseModelBinding).where(
                KnowledgeBaseModelBinding.knowledge_base_id == kb_id,
                KnowledgeBaseModelBinding.role == "embedding",
            )
        )
    ).scalar_one_or_none()
    if binding is None:
        raise KBDocumentIntakeError(f"知识库 {kb_id} 缺少嵌入绑定")
    return int(binding.embedding_config_id)
from foundation.domains.pipeline.models.knowledge_base import KnowledgeBase
from foundation.domains.pipeline.models.knowledge_document import (
    DocumentIndexState,
    DocumentStorageObject,
    DocumentVersion,
    KnowledgeDocument,
)
from foundation.domains.pipeline.services.kb_collection_provisioning_service import (
    KBCollectionProvisioningService,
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

_MAX_BYTES = 512 * 1024 * 1024


def _utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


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

        # 4. 持久存储对象（source 角色主副本；本地/对象存储统一 StorageDriver）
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

        storage_object = (
            await self.session.execute(
                select(DocumentStorageObject).where(
                    DocumentStorageObject.document_version_id == version.id,
                    DocumentStorageObject.object_role == "source",
                    DocumentStorageObject.is_primary.is_(True),
                    DocumentStorageObject.state == "available",
                )
            )
        ).scalar_one_or_none()
        if storage_object is None:
            storage_object = DocumentStorageObject(
                document_version_id=version.id,
                storage_instance_id=storage_row.id,
                object_role="source",
                object_key=object_key,
                checksum=content_hash,
                bytes=bytes_len,
                state="available",
                is_primary=True,
            )
            self.session.add(storage_object)

        # 5. 目标修订 + 懒建 Collection（首个可索引文档触发）
        provisioning = KBCollectionProvisioningService(self.session)
        revision = await provisioning.target_revision(kb)
        collection = await provisioning.ensure_primary_collection(kb_id)

        # 6. 冻结快照 + Attempt（fencing_token）——worker 只消费快照，不回查配置漂移
        effective_config = await self._effective_config(kb_id, clean_overrides)
        index_cfg_row = (
            await self.session.execute(
                select(KnowledgeBaseIndexConfig).where(
                    KnowledgeBaseIndexConfig.knowledge_base_id == kb_id
                )
            )
        ).scalar_one()
        vector_db_row = await self.session.get(VectorDatabase, index_cfg_row.vector_database_id)
        embedding_row = await self.session.get(
            EmbeddingConfig, await _embedding_config_id(kb_id, self.session)
        )
        graph_cfg_row = (
            await self.session.execute(
                select(KnowledgeBaseGraphConfig).where(
                    KnowledgeBaseGraphConfig.knowledge_base_id == kb_id
                )
            )
        ).scalar_one_or_none()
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
                "id": collection.id,
                "physical_name": collection.physical_collection_name,
                "dimension": collection.dimension,
                "distance_metric": collection.distance_metric,
                "provider": vector_db_row.provider,
                "vector_db_name": vector_db_row.vector_db_name,
            },
            "embedding": {
                "config_id": embedding_row.id,
                "provider": embedding_row.provider,
                "model_name": embedding_row.model_name,
                "dimension": collection.dimension,
                "max_input_length": getattr(embedding_row, "max_input_length", None),
            },
            "graph": {
                "graph_store_id": graph_cfg_row.graph_store_id if graph_cfg_row else None,
                "namespace": (graph_cfg_row.namespace if graph_cfg_row else "") or "",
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

        # 7. 预建 StageRun（source_stored 即刻完成；主链排队；富化按配置排队/跳过）
        stages: list[DocumentProcessingStageRun] = [
            DocumentProcessingStageRun(
                attempt_id=attempt.id, stage="source_stored",
                status="succeeded", progress=100,
                started_at=_utcnow(), finished_at=_utcnow(),
            )
        ]
        for stage in MAIN_CHAIN_STAGES:
            stages.append(
                DocumentProcessingStageRun(attempt_id=attempt.id, stage=stage, status="queued")
            )
        enrichment = effective_config.get("enrichment", {})
        graph_enabled = bool(enrichment.get("graph"))
        for stage in ENRICHMENT_STAGES:
            enabled = enrichment.get(stage, True)
            stages.append(
                DocumentProcessingStageRun(
                    attempt_id=attempt.id, stage=stage,
                    status="queued" if enabled else "skipped",
                )
            )
        stages.append(
            DocumentProcessingStageRun(
                attempt_id=attempt.id, stage="graph_extract",
                status="queued" if graph_enabled else "skipped",
            )
        )
        stages.append(
            DocumentProcessingStageRun(
                attempt_id=attempt.id, stage="graph_index",
                status="queued" if graph_enabled else "skipped",
            )
        )
        for s in stages:
            self.session.add(s)

        # 8. 索引状态（pending；主链完成转 queryable —— Wave C-2 worker）
        # 每版本×修订唯一：重试/重传复用既有状态行
        index_state = (
            await self.session.execute(
                select(DocumentIndexState).where(
                    DocumentIndexState.document_version_id == version.id,
                    DocumentIndexState.index_revision_id == revision.id,
                )
            )
        ).scalar_one_or_none()
        if index_state is None:
            index_state = DocumentIndexState(
                document_version_id=version.id,
                index_revision_id=revision.id,
                query_state="pending",
                graph_state="pending" if graph_enabled else "not_requested",
            )
            self.session.add(index_state)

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
            "collection": collection.physical_collection_name,
        }

    # ===================== 取消 / 重跑 =====================

    async def cancel_attempt(self, attempt_id: int) -> bool:
        """取消未完成 Attempt：状态置 cancelled；迟到 worker 经 fencing 拒绝回写。"""
        attempt = await self.session.get(DocumentProcessingAttempt, attempt_id)
        if attempt is None or attempt.status in ("queryable", "failed", "cancelled"):
            return False
        attempt.status = "cancelled"
        attempt.finished_at = _utcnow()
        for run in (
            await self.session.execute(
                select(DocumentProcessingStageRun).where(
                    DocumentProcessingStageRun.attempt_id == attempt_id,
                    DocumentProcessingStageRun.status.in_(("queued", "running")),
                )
            )
        ).scalars():
            run.status = "cancelled"
            run.finished_at = _utcnow()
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
        order = ("source_stored",) + MAIN_CHAIN_STAGES + ENRICHMENT_STAGES + ("graph_extract", "graph_index")
        from_idx = order.index(from_stage) if from_stage in order else 0
        for stage in order:
            if stage == "source_stored":
                self.session.add(DocumentProcessingStageRun(
                    attempt_id=new_attempt.id, stage=stage, status="succeeded", progress=100,
                ))
            elif order.index(stage) >= from_idx:
                self.session.add(DocumentProcessingStageRun(attempt_id=new_attempt.id, stage=stage, status="queued"))
            else:
                self.session.add(DocumentProcessingStageRun(attempt_id=new_attempt.id, stage=stage, status="skipped"))
        index_state = (
            await self.session.execute(
                select(DocumentIndexState).where(
                    DocumentIndexState.document_version_id == origin.document_version_id,
                    DocumentIndexState.index_revision_id == origin.index_revision_id,
                )
            )
        ).scalar_one_or_none()
        if index_state is not None:
            index_state.query_state = "pending"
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

    async def _effective_config(self, kb_id: int, overrides: dict[str, Any]) -> dict[str, Any]:
        """KB 配置四表 + 覆写合并 → 冻结进 Attempt。"""
        processing = (
            await self.session.execute(
                select(KnowledgeBaseProcessingConfig).where(
                    KnowledgeBaseProcessingConfig.knowledge_base_id == kb_id
                )
            )
        ).scalar_one_or_none()
        parser_bindings = (
            await self.session.execute(
                select(KnowledgeBaseParserBinding).where(
                    KnowledgeBaseParserBinding.knowledge_base_id == kb_id
                )
            )
        ).scalars().all()
        media = (
            await self.session.execute(
                select(KnowledgeBaseMediaConfig).where(
                    KnowledgeBaseMediaConfig.knowledge_base_id == kb_id
                )
            )
        ).scalar_one_or_none()
        graph = (
            await self.session.execute(
                select(KnowledgeBaseGraphConfig).where(
                    KnowledgeBaseGraphConfig.knowledge_base_id == kb_id
                )
            )
        ).scalar_one_or_none()
        bindings = (
            await self.session.execute(
                select(KnowledgeBaseModelBinding).where(
                    KnowledgeBaseModelBinding.knowledge_base_id == kb_id
                )
            )
        ).scalars().all()

        enrichment_cfg = dict(processing.enrichment_config or {}) if processing else {}
        enrichment = {
            "summary": enrichment_cfg.get("summary", True) and not overrides.get("disable_summary", False),
            "auto_tag": enrichment_cfg.get("auto_tag", True) and not overrides.get("disable_auto_tag", False),
            "questions": enrichment_cfg.get("questions", False) and not overrides.get("disable_questions", False),
            "graph": bool(graph and graph.enabled) and not overrides.get("disable_graph", False),
        }

        return {
            "parser": {
                b.format_group: {
                    "parsing_engine_id": b.parsing_engine_id,
                    "fallback_engine_id": b.fallback_engine_id,
                    "parameter_overrides": b.parameter_overrides or {},
                }
                for b in parser_bindings
            },
            "parser_override": overrides.get("parser") or {},
            "chunk": {
                "chunk_strategy_code": processing.chunk_strategy_code if processing else "simple",
                "chunk_params": dict(processing.chunk_params or {}) if processing else {},
                "overrides": overrides.get("chunk") or {},
            },
            "ocr": overrides.get("ocr") or (dict(processing.ocr_config or {}) if processing else {}),
            "table": overrides.get("table") or (dict(processing.table_config or {}) if processing else {}),
            "enrichment": enrichment,
            "media": {
                "image_enabled": bool(media and media.image_enabled),
                "audio_enabled": bool(media and media.audio_enabled),
            },
            "models": {
                b.role: {"binding_id": b.id, "enabled": b.enabled}
                for b in bindings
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
