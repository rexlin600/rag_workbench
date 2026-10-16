"""切块产物解析（阶段 3 · kb_pipeline_artifacts 退役）。

产物登记表下线后，图谱链路的切块文件事实源收敛为：
``document_versions`` → 该版本最新非删除 ``document_processing_attempts`` 的
``trace`` 中 ``stage=chunk`` 条目的 ``artifacts[]``（``storage_uri`` 优先，
历史行为空时回退 ``metadata.file_path``）。

doc_id 口径与抽取服务一致：从切块 JSONL 首行 metadata 读取源 doc_id——
图内 SOURCED_FROM / :BuildState / 清理扣账都以该 ID 为键，不能用版本 ID
替代（否则增量重抽无法精确删除旧贡献）。
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

logger = logging.getLogger(__name__)


def _chunk_paths_of_attempt(attempt) -> list[str]:
    """attempt.trace 中 stage=chunk 的产物路径（倒序取最新，去重保持顺序）。"""
    paths: list[str] = []
    for entry in reversed(list(attempt.trace or [])):
        if not isinstance(entry, dict) or entry.get("stage") != "chunk":
            continue
        for art in reversed(entry.get("artifacts") or []):
            if not isinstance(art, dict) or art.get("artifact_type") != "chunk_output":
                continue
            path = str(
                art.get("storage_uri")
                or (art.get("metadata") or {}).get("file_path")
                or ""
            ).strip()
            if path and path not in paths:
                paths.append(path)
    return paths


def _latest_attempt(sync_db: Session, version_id: int):
    from foundation.domains.pipeline.models.document_processing import (
        DocumentProcessingAttempt,
    )

    return (
        sync_db.execute(
            select(DocumentProcessingAttempt)
            .where(
                DocumentProcessingAttempt.document_version_id == version_id,
                DocumentProcessingAttempt.deleted_flag.is_(False),
            )
            .order_by(DocumentProcessingAttempt.id.desc())
            .limit(1)
        )
        .scalars()
        .first()
    )


def _read_chunk_metadata(file_path: str) -> dict[str, Any]:
    from foundation.utils.datahub.file_util import read_jsonl_metadata

    try:
        return read_jsonl_metadata(Path(file_path)) or {}
    except Exception as exc:  # noqa: BLE001 单文件元数据损坏不阻断其余文档
        logger.warning("[切块产物] metadata 读取失败 path=%s 错误=%s", file_path, exc)
        return {}


def _row_of(sync_db: Session, version_id: int):
    """版本 + 文档标题（版本/文档缺失或已删除返回 None）。"""
    from foundation.domains.pipeline.models.knowledge_document import (
        DocumentVersion,
        KnowledgeDocument,
    )

    return sync_db.execute(
        select(DocumentVersion, KnowledgeDocument.title)
        .join(KnowledgeDocument, DocumentVersion.document_id == KnowledgeDocument.id)
        .where(
            DocumentVersion.id == version_id,
            DocumentVersion.deleted_flag.is_(False),
        )
    ).first()


def resolve_chunk_artifacts(sync_db: Session, version_ids: list[Any]) -> list[dict[str, Any]]:
    """文档版本 ID 列表 → 图谱同步的切块产物投影。

    Returns:
        ``[{artifact_id, doc_name, doc_id, file_path}]``（与 plan_sync 契约一致）；
        无 trace 产物 / 文件缺失 / metadata 损坏的版本跳过并记日志。
    """
    artifacts: list[dict[str, Any]] = []
    for fid in version_ids or []:
        try:
            version_id = int(fid)
        except (TypeError, ValueError):
            logger.warning("[图谱输入] 非法文档版本 ID：%r，跳过", fid)
            continue
        row = _row_of(sync_db, version_id)
        if row is None:
            logger.warning("[图谱输入] 文档版本不存在或已删除 version=%s，跳过", version_id)
            continue
        version, doc_title = row
        attempt = _latest_attempt(sync_db, version_id)
        file_path = ""
        if attempt is not None:
            file_path = next(
                (p for p in _chunk_paths_of_attempt(attempt) if Path(p).exists()), ""
            )
        if not file_path:
            logger.warning(
                "[图谱输入] 版本无可用的切块产物（trace 缺失或文件不存在）"
                " version=%s doc=%s，跳过",
                version_id, doc_title,
            )
            continue
        meta = _read_chunk_metadata(file_path)
        doc_id = str(meta.get("doc_id") or "").strip()
        if not doc_id:
            logger.warning(
                "[图谱输入] 切块产物 metadata 缺 doc_id version=%s path=%s，跳过",
                version_id, file_path,
            )
            continue
        artifacts.append({
            "artifact_id": str(meta.get("id") or Path(file_path).stem),
            "doc_name": str(meta.get("doc_name") or doc_title or doc_id),
            "doc_id": doc_id,
            "file_path": file_path,
        })
    return artifacts


def list_chunk_documents(
    sync_db: Session,
    *,
    page: int = 1,
    page_size: int = 10,
    search: str | None = None,
) -> tuple[list[dict[str, Any]], int]:
    """图谱构建页的文档级列表（原登记表 list_documents_paginated 的接替）。

    一行一份文档版本（有 chunk trace 产物的最新版本优先），
    返回 (rows, total_documents)；rows 字段对齐原登记行投影。
    """
    from foundation.domains.pipeline.models.knowledge_document import (
        DocumentVersion,
        KnowledgeDocument,
    )

    stmt = (
        select(DocumentVersion, KnowledgeDocument.title)
        .join(KnowledgeDocument, DocumentVersion.document_id == KnowledgeDocument.id)
        .where(
            KnowledgeDocument.deleted_flag.is_(False),
            DocumentVersion.deleted_flag.is_(False),
        )
        .order_by(DocumentVersion.id.desc())
    )
    if search:
        stmt = stmt.where(KnowledgeDocument.title.ilike(f"%{search}%"))
    rows = sync_db.execute(stmt).all()

    items: list[dict[str, Any]] = []
    seen_doc_ids: set[str] = set()
    for version, doc_title in rows:
        attempt = _latest_attempt(sync_db, int(version.id))
        if attempt is None:
            continue
        paths = [p for p in _chunk_paths_of_attempt(attempt) if Path(p).exists()]
        if not paths:
            continue
        file_path = paths[0]
        meta = _read_chunk_metadata(file_path)
        doc_id = str(meta.get("doc_id") or "").strip()
        if not doc_id:
            continue
        # 同一文档多版本（doc_id 相同）只保留最新版本一行（版本序 id 倒序）
        if doc_id in seen_doc_ids:
            continue
        seen_doc_ids.add(doc_id)
        chunk_info = meta.get("chunk") or {}
        trace_item_count = next(
            (
                int(
                    next(
                        (a.get("metadata") or {}).get("item_count") or 0
                        for a in (e.get("artifacts") or [])
                        if isinstance(a, dict) and a.get("artifact_type") == "chunk_output"
                    )
                )
                for e in attempt.trace or []
                if isinstance(e, dict) and e.get("stage") == "chunk"
            ),
            0,
        )
        items.append({
            "artifact_id": str(meta.get("id") or Path(file_path).stem),
            "doc_id": doc_id,
            "doc_name": meta.get("doc_name") or doc_title,
            "doc_category": version.file_extension,
            "doc_size": version.bytes,
            "chunk_total": int(chunk_info.get("total") or trace_item_count or 0),
            "chunk_code": chunk_info.get("chunk_code"),
            "chunk_name": chunk_info.get("chunk_name"),
            "file_path": file_path,
            "created_at": version.created_at,
        })

    total = len(items)
    start = max(page - 1, 0) * page_size
    return items[start : start + page_size], total
