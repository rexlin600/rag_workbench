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
from contextvars import ContextVar
from pathlib import Path

from sqlalchemy import delete as sa_delete
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from foundation.domains.pipeline.models.pipeline_artifact import PipelineArtifact

logger = logging.getLogger(__name__)

# 当前线程正在执行的流水线任务ID：runner 线程入口设置，
# register_artifact_safely 读取它把产物登记回填到对应占位行
current_job_id: ContextVar[str | None] = ContextVar("pipeline_job_id", default=None)
# 当前任务的知识库归属（job_params.knowledge_base_id）：runner 线程入口设置，
# 产物登记据此写 kb_id 归属列（知识库文档/分块精确计数的数据源）
current_kb_id: ContextVar[int | None] = ContextVar("pipeline_kb_id", default=None)

# 阶段 → metadata 行内阶段信息键 / 下游阶段
STAGE_INFO_KEY = {
    "load": "loading",
    "chunk": "chunk",
    "embed": "embedding",
    "graph": "graph",
    "graph_index": "graph_index",
}
DOWNSTREAM_STAGES: dict[str, tuple[str, ...]] = {
    "load": ("chunk", "embed"),
    "chunk": ("embed",),
    "embed": (),
    "graph": ("graph_index",),
    "graph_index": (),
}


def _stat_file_size(file_path: Path) -> int | None:
    try:
        return file_path.stat().st_size
    except OSError:
        return None


def _extract_stage_fields(stage: str, metadata: dict) -> dict:
    """从 metadata 行提取阶段摘要字段（条目数 / 阶段标识 / 参数 / 耗时）"""
    info = metadata.get(STAGE_INFO_KEY.get(stage, "")) or {}
    if not isinstance(info, dict):
        info = {}
    return {
        "item_count": int(
            info.get("total") or info.get("graph_total")
            or info.get("graph_index_rows") or 0
        ),
        "stage_code": (
            info.get("loading_code") or info.get("chunk_code")
            or info.get("provider_code") or info.get("graph_code")
        ),
        "stage_name": (
            info.get("loading_name") or info.get("chunk_name")
            or info.get("embedding_model_name") or info.get("graph_name")
        ),
        "stage_params": (
            info.get("loading_params") or info.get("chunk_params")
            or info.get("embedding_params") or info.get("graph_params")
        ),
        "duration_seconds": (
            info.get("loading_duration") or info.get("chunk_duration")
            or info.get("embedding_duration") or info.get("graph_duration")
        ),
    }


def register_artifact_safely(
    session: Session | None,
    stage: str,
    metadata: dict,
    file_path: Path,
    upstream_artifact_id: str | None = None,
) -> None:
    """
    产物写盘后的登记入口：登记失败只告警不回滚主流程。

    session 为 None 时跳过（产物照常落盘，等待启动回填补登记）。
    当前线程带有任务上下文（current_job_id）且存在 processing 占位行时，
    优先把产物字段回填到占位行（列表页"处理中"记录转为完成态）；
    无占位行时退回普通登记。kb_id 归属取当前任务上下文（current_kb_id）。
    """
    if session is None:
        return
    try:
        service = ArtifactRegistryService(session)
        job_id = current_job_id.get()
        kb_id = current_kb_id.get()
        if job_id and service.complete_placeholder(
            job_id, stage, metadata, file_path, upstream_artifact_id, kb_id=kb_id
        ):
            return
        service.register(stage, metadata, file_path, upstream_artifact_id, kb_id=kb_id)
    except Exception as exc:
        try:
            session.rollback()
        except Exception:
            pass
        logger.warning(
            "[产物登记] 登记失败 stage=%s path=%s 错误=%s", stage, file_path, exc
        )


def attribute_doc_lineage_safely(file_path: str | Path, kb_id: int | None) -> int:
    """store 入库成功后的归属回填入口：失败只告警（自建会话）。

    把入库文件（embed 产物）对应 doc 系谱的全部登记行打上 kb_id——
    load/chunk/embed 任务通常不携带 KB 上下文，入库动作才是文档
    真正进入知识库的时刻。返回回填行数。
    """
    if not kb_id:
        return 0
    from foundation.infra.database import get_sync_db

    sync_db = get_sync_db()
    try:
        return ArtifactRegistryService(sync_db).attribute_doc_lineage(file_path, int(kb_id))
    except Exception as exc:
        try:
            sync_db.rollback()
        except Exception:
            pass
        logger.warning(
            "[产物登记] KB 归属回填失败 kb_id=%s path=%s 错误=%s", kb_id, file_path, exc
        )
        return 0
    finally:
        sync_db.close()


def insert_processing_placeholder_safely(
    stage: str,
    job_id: str,
    label: str = "",
    stage_params: dict | None = None,
    kb_id: int | None = None,
) -> None:
    """
    任务提交时插入 processing 占位行（自建会话）。

    占位行 doc_id/file_path 为空、artifact_id 用 pending:{job_id} 哨兵；
    kb_id 归属随占位行落库（完成回填时原地保留）；
    失败只告警——任务照常执行，完成登记走 register 回退路径。
    """
    from foundation.infra.database import get_sync_db

    sync_db = get_sync_db()
    try:
        ArtifactRegistryService(sync_db).insert_processing_placeholder(
            stage, job_id, label, stage_params, kb_id=kb_id
        )
    except Exception as exc:
        try:
            sync_db.rollback()
        except Exception:
            pass
        logger.warning("[产物登记] 占位行插入失败 stage=%s job=%s 错误=%s", stage, job_id, exc)
    finally:
        sync_db.close()


def fail_placeholder_safely(job_id: str, error_message: str) -> None:
    """任务失败时把 processing 占位行置为 failed（自建会话，幂等）"""
    from foundation.infra.database import get_sync_db

    sync_db = get_sync_db()
    try:
        ArtifactRegistryService(sync_db).fail_placeholder(job_id, error_message)
    except Exception as exc:
        try:
            sync_db.rollback()
        except Exception:
            pass
        logger.warning("[产物登记] 占位行置失败出错 job=%s 错误=%s", job_id, exc)
    finally:
        sync_db.close()


def with_registry(fn, session: Session | None = None):
    """
    以登记服务执行同步操作 fn(registry)。

    session 为空时自建临时会话（get_sync_db）并负责关闭；
    测试或调用方持有会话时直接传入，由调用方管理生命周期。
    """
    from foundation.infra.database import get_sync_db

    if session is not None:
        return fn(ArtifactRegistryService(session))
    sync_db = get_sync_db()
    try:
        return fn(ArtifactRegistryService(sync_db))
    finally:
        sync_db.close()


def backfill_artifacts_from_dirs(dirs: dict[str, Path] | None = None) -> int:
    """
    启动回填入口：扫描三个产物目录，为未登记的存量文件补登记（幂等）。

    Returns:
        本次补登记的产物数量
    """
    if dirs is None:
        from foundation.utils.runtime_paths_util import CHUNK_DIR, EMBED_DIR, LOAD_DIR
        dirs = {"load": LOAD_DIR, "chunk": CHUNK_DIR, "embed": EMBED_DIR}
    from foundation.infra.database import get_sync_db

    sync_db = get_sync_db()
    try:
        return ArtifactRegistryService(sync_db).backfill_dirs(dirs)
    finally:
        sync_db.close()


def backfill_kb_attribution() -> int:
    """
    存量归属回填：按历史 store 任务记录补 kb_id（幂等，启动时调用）。

    资源绑定改造前的 store 任务无 knowledge_base_id，对应产物保持无归属。
    按任务时间升序回放（后入库覆盖先入库，与线上回填语义一致）。
    """
    from foundation.domains.pipeline.models.pipeline_job import PipelineJob as JobRow
    from foundation.infra.database import get_sync_db

    sync_db = get_sync_db()
    attributed = 0
    try:
        rows = sync_db.execute(
            select(JobRow)
            .where(JobRow.job_type == "store", JobRow.status == "done")
            .order_by(JobRow.created_at, JobRow.id)
        ).scalars().all()
        registry = ArtifactRegistryService(sync_db)
        for row in rows:
            params = row.params or {}
            kb_id = params.get("knowledge_base_id")
            file_path = params.get("file_path")
            if not kb_id or not file_path:
                continue
            try:
                attributed += registry.attribute_doc_lineage(str(file_path), int(kb_id))
            except Exception as exc:
                logger.warning(
                    "[产物登记] 存量归属回填单条失败 job=%s kb=%s 错误=%s",
                    row.id, kb_id, exc,
                )
                sync_db.rollback()
        if attributed:
            logger.info("[产物登记] 存量 KB 归属回填完成 行数=%d", attributed)
        return attributed
    finally:
        sync_db.close()


class ArtifactRegistryService:
    """流水线产物登记服务（同步实现）"""

    def __init__(self, session: Session):
        self.session = session
        self.logger = logger

    # ---------- 查询 ----------

    def find_by_artifact_id(
        self, artifact_id: str, stage: str | None = None
    ) -> PipelineArtifact | None:
        stmt = select(PipelineArtifact).where(PipelineArtifact.artifact_id == artifact_id)
        if stage:
            stmt = stmt.where(PipelineArtifact.stage == stage)
        return self.session.execute(stmt).scalars().first()

    def find_latest_load_by_doc_id(self, doc_id: str) -> PipelineArtifact | None:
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
        self, stage: str, page: int = 1, page_size: int = 20, search: str | None = None
    ) -> tuple[list[PipelineArtifact], int]:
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

    def list_documents_paginated(
        self, stage: str, page: int = 1, page_size: int = 20, search: str | None = None
    ) -> tuple[list[PipelineArtifact], int]:
        """按 doc_id 去重后的分页（每份文档取最新产物）——构建页「以文档为标准」。

        用 group_by(doc_id)+max(id) 实现，兼容 SQLite/PG（不用 DISTINCT ON）。
        返回 (rows, total_documents)；rows 按最新 id 倒序。
        """
        latest = (
            select(
                PipelineArtifact.doc_id.label("doc_id"),
                func.max(PipelineArtifact.id).label("max_id"),
            )
            .where(PipelineArtifact.stage == stage, PipelineArtifact.doc_id.is_not(None))
        )
        if search:
            latest = latest.where(PipelineArtifact.doc_name.ilike(f"%{search}%"))
        latest = latest.group_by(PipelineArtifact.doc_id).subquery()

        total = int(
            self.session.execute(
                select(func.count()).select_from(latest)
            ).scalar_one() or 0
        )
        ids = self.session.execute(
            select(latest.c.max_id)
            .order_by(latest.c.max_id.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        ).scalars().all()
        if not ids:
            return [], total
        rows = self.session.execute(
            select(PipelineArtifact).where(PipelineArtifact.id.in_(ids))
        ).scalars().all()
        by_id = {r.id: r for r in rows}
        return [by_id[i] for i in ids if i in by_id], total

    def count_downstream(self, artifact: PipelineArtifact) -> dict[str, int]:
        """统计同源文档的下游产物数量（引用完整性校验依据）"""
        counts: dict[str, int] = {}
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

    @staticmethod
    def _apply_metadata(
        row: PipelineArtifact,
        stage: str,
        metadata: dict,
        file_path: Path,
        upstream_artifact_id: str | None,
    ) -> None:
        """把产物 metadata 行填充到登记行（register 与占位行回填共用）"""
        row.stage = stage
        row.artifact_id = str(metadata.get("id") or "")
        row.doc_id = str(metadata.get("doc_id") or "") or None
        row.doc_name = metadata.get("doc_name")
        row.doc_category = metadata.get("doc_category")
        row.doc_size = metadata.get("doc_size")
        row.file_path = str(file_path)
        row.file_size = _stat_file_size(file_path)
        row.upstream_artifact_id = upstream_artifact_id
        row.metadata_json = metadata
        for key, value in _extract_stage_fields(stage, metadata).items():
            setattr(row, key, value)

    def register(
        self,
        stage: str,
        metadata: dict,
        file_path: Path,
        upstream_artifact_id: str | None = None,
        kb_id: int | None = None,
    ) -> PipelineArtifact:
        """
        产物写盘成功后登记（按 artifact_id / file_path 幂等 upsert）

        stage: load / chunk / embed
        metadata: 产物文件 metadata 行完整内容（含阶段摘要）
        kb_id: 归属知识库；提供时写入（幂等重登不清洗既有归属）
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

        self._apply_metadata(row, stage, metadata, file_path, upstream_artifact_id)
        if kb_id is not None:
            row.kb_id = int(kb_id)
        row.status = "completed"
        row.error_message = None

        self.session.commit()
        return row

    # ---------- 任务占位行（processing 可视化） ----------

    def insert_processing_placeholder(
        self,
        stage: str,
        job_id: str,
        label: str = "",
        stage_params: dict | None = None,
        kb_id: int | None = None,
    ) -> PipelineArtifact:
        """插入 processing 占位行（任务提交时立即可见于列表页）"""
        row = PipelineArtifact(
            stage=stage,
            artifact_id=f"pending:{job_id}",
            doc_name=label or None,
            stage_params=stage_params,
            status="processing",
            job_id=job_id,
            kb_id=int(kb_id) if kb_id is not None else None,
        )
        self.session.add(row)
        self.session.commit()
        return row

    def complete_placeholder(
        self,
        job_id: str,
        stage: str,
        metadata: dict,
        file_path: Path,
        upstream_artifact_id: str | None = None,
        kb_id: int | None = None,
    ) -> bool:
        """
        任务完成后回填占位行。返回是否原地回填；False 时调用方走 register 兜底。

        - 占位行命中 → 原地回填真实产物字段并置 completed。
        - 真实产物已有登记行（重跑同一产物的幂等场景）→ 删除占位行让位，
          返回 False 由 register 更新既有行。
        - 占位行不存在（提交时插入失败/已被删除）→ 返回 False，由 register
          兜底登记，产物不因占位行缺失而失去列表可见性。
        - kb_id 提供时补写（占位行插入失败后 register 兜底路径的归属对齐）。
        """
        placeholder = self.session.execute(
            select(PipelineArtifact).where(
                PipelineArtifact.job_id == job_id,
                PipelineArtifact.status == "processing",
            )
        ).scalars().first()
        if placeholder is None:
            return False

        artifact_id = str(metadata.get("id") or "")
        existing = self.find_by_artifact_id(artifact_id) if artifact_id else None
        if existing is None:
            existing = self.session.execute(
                select(PipelineArtifact).where(PipelineArtifact.file_path == str(file_path))
            ).scalars().first()
        if existing is not None and existing.id != placeholder.id:
            # 真实产物已有登记行：占位行让位，走 register 幂等更新
            self.session.delete(placeholder)
            self.session.commit()
            return False

        self._apply_metadata(placeholder, stage, metadata, file_path, upstream_artifact_id)
        if kb_id is not None:
            placeholder.kb_id = int(kb_id)
        placeholder.status = "completed"
        placeholder.error_message = None
        self.session.commit()
        return True

    def fail_placeholder(self, job_id: str, error_message: str) -> int:
        """把该任务的 processing 占位行置为 failed（幂等，返回更新行数）"""
        from sqlalchemy import update

        result = self.session.execute(
            update(PipelineArtifact)
            .where(
                PipelineArtifact.job_id == job_id,
                PipelineArtifact.status == "processing",
            )
            .values(status="failed", error_message=error_message[:2000])
        )
        self.session.commit()
        return int(result.rowcount or 0)

    # ---------- KB 归属 ----------

    def attribute_doc_lineage(self, file_path: str | Path, kb_id: int) -> int:
        """
        按入库文件定位 doc 系谱，把同 doc_id 的全部登记行打上 kb_id。

        store 任务入库成功后调用：embed 产物文件 → doc_id → 全系谱归属。
        幂等（重复调用写同值）；返回更新行数；文件无登记行返回 0。
        """
        from sqlalchemy import update

        row = self.session.execute(
            select(PipelineArtifact).where(PipelineArtifact.file_path == str(file_path))
        ).scalars().first()
        if row is None or not row.doc_id:
            return 0
        result = self.session.execute(
            update(PipelineArtifact)
            .where(PipelineArtifact.doc_id == row.doc_id)
            .values(kb_id=int(kb_id))
        )
        self.session.commit()
        return int(result.rowcount or 0)

    # ---------- 删除 ----------

    def delete(
        self, artifact: PipelineArtifact, cascade: bool = False
    ) -> tuple[bool, str, int]:
        """
        删除产物：删文件 + 删登记行。

        cascade=False 时若存在下游产物则拒绝，返回下游总数；
        cascade=True 时先级联删除下游产物（文件与登记行）再删自身。

        Returns:
            (是否成功, 提示消息, 级联删除的下游产物数)
        """
        from foundation.utils.datahub.file_util import delete_jsonl_file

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

    def backfill_dirs(self, dirs: dict[str, Path]) -> int:
        """
        扫描各阶段产物目录，为未登记的存量文件补登记（幂等）。

        服务启动时调用一次，兼容升级前已产生的产物文件；
        回填行 upstream_artifact_id 为空，下游校验按 doc_id 兜底。
        """
        from foundation.utils.datahub.file_util import read_jsonl_metadata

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
