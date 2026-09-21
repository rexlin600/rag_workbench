"""
流水线产物登记服务

加载/切块/嵌入产物文件（JSONL）写入磁盘后，在数据库 studio_pipeline_artifacts
登记一行元数据快照。列表查询以本表为数据源（替代目录扫描），删除前做下游
存在性校验，支持级联删除。

服务为同步实现：后台任务线程直接持有 sync Session 调用；
异步路由侧按项目惯例用 asyncio.to_thread + get_sync_db() 包装。
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from sqlalchemy import delete as sa_delete
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from rag_workbench.studio.models.pipeline_artifact import PipelineArtifact

logger = logging.getLogger(__name__)

# 阶段 → metadata 行内阶段信息键 / 下游阶段
STAGE_INFO_KEY = {"load": "loading", "chunk": "chunk", "embed": "embedding"}
DOWNSTREAM_STAGES: Dict[str, Tuple[str, ...]] = {
    "load": ("chunk", "embed"),
    "chunk": ("embed",),
    "embed": (),
}


def _stat_file_size(file_path: Path) -> Optional[int]:
    try:
        return file_path.stat().st_size
    except OSError:
        return None


def _extract_stage_fields(stage: str, metadata: Dict) -> Dict:
    """从 metadata 行提取阶段摘要字段（条目数 / 阶段标识 / 参数 / 耗时）"""
    info = metadata.get(STAGE_INFO_KEY.get(stage, "")) or {}
    if not isinstance(info, dict):
        info = {}
    return {
        "item_count": int(info.get("total") or 0),
        "stage_code": (
            info.get("loading_code") or info.get("chunk_code") or info.get("provider_code")
        ),
        "stage_name": (
            info.get("loading_name") or info.get("chunk_name") or info.get("embedding_model_name")
        ),
        "stage_params": (
            info.get("loading_params") or info.get("chunk_params") or info.get("embedding_params")
        ),
        "duration_seconds": (
            info.get("loading_duration")
            or info.get("chunk_duration")
            or info.get("embedding_duration")
        ),
    }


def register_artifact_safely(
    session: Optional[Session],
    stage: str,
    metadata: Dict,
    file_path: Path,
    upstream_artifact_id: Optional[str] = None,
) -> None:
    """
    产物写盘后的登记入口：登记失败只告警不回滚主流程。

    session 为 None 时跳过（产物照常落盘，等待启动回填补登记）。
    """
    if session is None:
        return
    try:
        ArtifactRegistryService(session).register(
            stage, metadata, file_path, upstream_artifact_id
        )
    except Exception as exc:
        try:
            session.rollback()
        except Exception:
            pass
        logger.warning(
            "[产物登记] 登记失败 stage=%s path=%s 错误=%s", stage, file_path, exc
        )


def with_registry(fn, session: Optional[Session] = None):
    """
    以登记服务执行同步操作 fn(registry)。

    session 为空时自建临时会话（get_sync_db）并负责关闭；
    测试或调用方持有会话时直接传入，由调用方管理生命周期。
    """
    from rag_workbench.core.database import get_sync_db

    if session is not None:
        return fn(ArtifactRegistryService(session))
    sync_db = get_sync_db()
    try:
        return fn(ArtifactRegistryService(sync_db))
    finally:
        sync_db.close()


def backfill_artifacts_from_dirs(dirs: Optional[Dict[str, Path]] = None) -> int:
    """
    启动回填入口：扫描三个产物目录，为未登记的存量文件补登记（幂等）。

    Returns:
        本次补登记的产物数量
    """
    if dirs is None:
        from rag_workbench.utils.runtime_paths_util import CHUNK_DIR, EMBED_DIR, LOAD_DIR
        dirs = {"load": LOAD_DIR, "chunk": CHUNK_DIR, "embed": EMBED_DIR}
    from rag_workbench.core.database import get_sync_db

    sync_db = get_sync_db()
    try:
        return ArtifactRegistryService(sync_db).backfill_dirs(dirs)
    finally:
        sync_db.close()


class ArtifactRegistryService:
    """流水线产物登记服务（同步实现）"""

    def __init__(self, session: Session):
        self.session = session
        self.logger = logger

    # ---------- 查询 ----------

    def find_by_artifact_id(
        self, artifact_id: str, stage: Optional[str] = None
    ) -> Optional[PipelineArtifact]:
        stmt = select(PipelineArtifact).where(PipelineArtifact.artifact_id == artifact_id)
        if stage:
            stmt = stmt.where(PipelineArtifact.stage == stage)
        return self.session.execute(stmt).scalars().first()

    def find_latest_load_by_doc_id(self, doc_id: str) -> Optional[PipelineArtifact]:
        """按源文档ID取最新加载产物（加载详情/下游溯源入口）"""
        stmt = (
            select(PipelineArtifact)
            .where(
                PipelineArtifact.stage == "load",
                PipelineArtifact.doc_id == doc_id,
            )
            .order_by(PipelineArtifact.id.desc())
        )
        return self.session.execute(stmt).scalars().first()

    def list_paginated(
        self, stage: str, page: int = 1, page_size: int = 20, search: Optional[str] = None
    ) -> Tuple[List[PipelineArtifact], int]:
        """分页查询某阶段产物（按登记时间倒序），search 按文档名过滤"""
        stmt = select(PipelineArtifact).where(PipelineArtifact.stage == stage)
        if search:
            stmt = stmt.where(PipelineArtifact.doc_name.ilike(f"%{search}%"))
        total = self.session.execute(
            select(func.count()).select_from(stmt.subquery())
        ).scalar_one()
        rows = self.session.execute(
            stmt.order_by(PipelineArtifact.id.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        ).scalars().all()
        return list(rows), int(total or 0)

    def count_downstream(self, artifact: PipelineArtifact) -> Dict[str, int]:
        """统计同源文档的下游产物数量（引用完整性校验依据）"""
        counts: Dict[str, int] = {}
        for downstream in DOWNSTREAM_STAGES.get(artifact.stage, ()):
            stmt = (
                select(func.count())
                .select_from(PipelineArtifact)
                .where(
                    PipelineArtifact.stage == downstream,
                    PipelineArtifact.doc_id == artifact.doc_id,
                )
            )
            counts[downstream] = int(self.session.execute(stmt).scalar_one() or 0)
        return counts

    # ---------- 登记 ----------

    def register(
        self,
        stage: str,
        metadata: Dict,
        file_path: Path,
        upstream_artifact_id: Optional[str] = None,
    ) -> PipelineArtifact:
        """
        产物写盘成功后登记（按 artifact_id / file_path 幂等 upsert）

        stage: load / chunk / embed
        metadata: 产物文件 metadata 行完整内容（含阶段摘要）
        """
        artifact_id = str(metadata.get("id") or "")
        doc_id = str(metadata.get("doc_id") or "")
        if stage not in STAGE_INFO_KEY or not artifact_id or not doc_id:
            raise ValueError(
                f"产物登记参数不完整: stage={stage} artifact_id={artifact_id!r} doc_id={doc_id!r}"
            )

        row = self.find_by_artifact_id(artifact_id)
        if row is None:
            row = self.session.execute(
                select(PipelineArtifact).where(PipelineArtifact.file_path == str(file_path))
            ).scalars().first()
        if row is None:
            row = PipelineArtifact(stage=stage, artifact_id=artifact_id, doc_id=doc_id)
            self.session.add(row)

        row.stage = stage
        row.artifact_id = artifact_id
        row.doc_id = doc_id
        row.doc_name = metadata.get("doc_name")
        row.doc_category = metadata.get("doc_category")
        row.doc_size = metadata.get("doc_size")
        row.file_path = str(file_path)
        row.file_size = _stat_file_size(file_path)
        row.upstream_artifact_id = upstream_artifact_id
        row.metadata_json = metadata
        for key, value in _extract_stage_fields(stage, metadata).items():
            setattr(row, key, value)

        self.session.commit()
        return row

    # ---------- 删除 ----------

    def delete(
        self, artifact: PipelineArtifact, cascade: bool = False
    ) -> Tuple[bool, str, int]:
        """
        删除产物：删文件 + 删登记行。

        cascade=False 时若存在下游产物则拒绝，返回下游总数；
        cascade=True 时先级联删除下游产物（文件与登记行）再删自身。

        Returns:
            (是否成功, 提示消息, 级联删除的下游产物数)
        """
        from rag_workbench.utils.datahub.file_util import delete_jsonl_file

        downstream_counts = self.count_downstream(artifact)
        downstream_total = sum(downstream_counts.values())
        if downstream_total > 0 and not cascade:
            detail = "、".join(
                f"{stage} {count} 个" for stage, count in downstream_counts.items() if count
            )
            return False, f"存在下游产物（{detail}），请先删除下游产物或使用级联删除", 0

        cascade_deleted = 0

        def _remove_one(row: PipelineArtifact, is_downstream: bool = False) -> None:
            nonlocal cascade_deleted
            if delete_jsonl_file(Path(row.file_path)):
                if is_downstream:
                    cascade_deleted += 1
            else:
                logger.warning("产物文件删除失败或不存在 path=%s", row.file_path)
            self.session.execute(
                sa_delete(PipelineArtifact).where(PipelineArtifact.id == row.id)
            )

        if downstream_total > 0:
            for downstream in DOWNSTREAM_STAGES.get(artifact.stage, ()):
                rows = self.session.execute(
                    select(PipelineArtifact).where(
                        PipelineArtifact.stage == downstream,
                        PipelineArtifact.doc_id == artifact.doc_id,
                    )
                ).scalars().all()
                for row in rows:
                    _remove_one(row, is_downstream=True)

        _remove_one(artifact)
        self.session.commit()
        return True, "删除成功", cascade_deleted

    # ---------- 存量回填 ----------

    def backfill_dirs(self, dirs: Dict[str, Path]) -> int:
        """
        扫描各阶段产物目录，为未登记的存量文件补登记（幂等）。

        服务启动时调用一次，兼容升级前已产生的产物文件；
        回填行 upstream_artifact_id 为空，下游校验按 doc_id 兜底。
        """
        from rag_workbench.utils.datahub.file_util import read_jsonl_metadata

        registered = 0
        for stage, directory in dirs.items():
            if not directory.exists():
                continue
            for file_path in sorted(directory.iterdir()):
                if not file_path.is_file() or file_path.suffix != ".jsonl":
                    continue
                try:
                    if self.session.execute(
                        select(func.count())
                        .select_from(PipelineArtifact)
                        .where(PipelineArtifact.file_path == str(file_path))
                    ).scalar_one():
                        continue
                    metadata = read_jsonl_metadata(file_path)
                    if not metadata or not metadata.get("id") or not metadata.get("doc_id"):
                        logger.warning("产物回填跳过异常文件 path=%s", file_path)
                        continue
                    self.register(stage, metadata, file_path)
                    registered += 1
                except Exception as exc:
                    logger.error("产物回填失败 path=%s 错误=%s", file_path, exc)
        if registered:
            logger.info("[产物登记] 存量回填完成 数量=%d", registered)
        return registered
