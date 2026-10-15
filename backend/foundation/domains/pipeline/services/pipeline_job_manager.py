"""
流水线后台任务：提交后在进程内专属线程池执行，不随关 Tab 取消。

状态与进度的可信源是 studio_pipeline_jobs 数据库表（而非进程内存），
任意 API worker 都能读取任务状态驱动前端轮询，从而支持多 worker 部署。
执行仍发生在提交任务的进程内：owner_id + heartbeat_at 供其他 worker
启动时判定孤儿任务（心跳超过阈值未刷新 → 判定执行进程已死亡）。
"""

from __future__ import annotations

import logging
import os
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any

logger = logging.getLogger(__name__)

JOB_TYPES = ("kb_dag", "kb_task", "load", "chunk", "embed", "store", "graph", "graph_index")
TERMINAL_STATUSES = frozenset({"done", "error"})
# 图谱族（构建/索引）：长任务，全 worker 共享串行额度；其余四类短任务
# 可并行领取（受 manager 线程池 max_workers 约束）
GRAPH_JOB_TYPES = frozenset({"graph", "graph_index"})
# 进度写库节流：活跃期间至多每秒一次，终态强制落库
FLUSH_INTERVAL_SECONDS = 1.0
# 心跳刷新间隔与孤儿判定阈值：执行进程死亡后，其他 worker 至多 ORPHAN_TTL 内回收
HEARTBEAT_INTERVAL_SECONDS = 5.0
ORPHAN_TTL = timedelta(minutes=3)


def _now() -> datetime:
    # 库内时间戳统一存服务器本地时间（北京时间，naive）：表列为 TIMESTAMP
    # without time zone，aware datetime 会在 asyncpg/psycopg2 与 sqlite 之间
    # 产生类型/比较问题；PG 实例时区已设为 Asia/Shanghai（docker-compose
    # command 与 ALTER DATABASE 双保险），server_default 与此处写入口径一致
    return datetime.now()


def _iso(value: datetime | None) -> str | None:
    return value.isoformat() if value else None


@dataclass
class PipelineJob:
    """任务视图对象：本进程内存缓存与 DB 行的双向映射"""

    id: str
    job_type: str
    label: str
    params: dict[str, Any]
    status: str = "queued"
    progress: dict[str, Any] = field(default_factory=dict)
    result: dict[str, Any] | None = None
    error: str | None = None
    created_at: str = field(default_factory=lambda: _now().isoformat())
    updated_at: str = field(default_factory=lambda: _now().isoformat())
    # 写库节流时间戳（进程内，无需跨进程一致）
    last_flush_at: float = field(default=0.0, repr=False)

    def to_public_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "job_type": self.job_type,
            "label": self.label,
            "status": self.status,
            "progress": dict(self.progress),
            "result": self.result,
            "error": self.error,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
        }


def _row_to_job(row) -> PipelineJob:
    return PipelineJob(
        id=row.id,
        job_type=row.job_type,
        label=row.label or "",
        params=row.params or {},
        status=row.status,
        progress=row.progress or {},
        result=row.result,
        error=row.error,
        created_at=_iso(row.created_at) or "",
        updated_at=_iso(row.updated_at) or "",
    )


def claim_next_graph_job(session, owner_id: str, job_type: str = "graph") -> PipelineJob | None:
    """领取一条 queued 的图谱任务（graph / graph_index，跨进程安全原子领取）。

    PG 用 FOR UPDATE SKIP LOCKED；sqlite/不支持的后端降级为普通读 + 条件更新
    抢占（与评测领取同一套路）。成功置 running + owner + 心跳并提交；
    无可领取任务或并发被抢返回 None。
    """
    from sqlalchemy import select, update

    from foundation.domains.pipeline.models.pipeline_job import PipelineJob as JobRow

    base_stmt = (
        select(JobRow)
        .where(JobRow.job_type == job_type, JobRow.status == "queued")
        .order_by(JobRow.created_at, JobRow.id)
        .limit(1)
    )
    try:
        row = session.execute(base_stmt.with_for_update(skip_locked=True)).scalars().first()
    except Exception:
        session.rollback()
        row = session.execute(base_stmt).scalars().first()
    if row is None:
        session.commit()
        return None
    claimed = session.execute(
        update(JobRow)
        .where(JobRow.id == row.id, JobRow.status == "queued")
        .values(
            status="running",
            owner_id=owner_id,
            heartbeat_at=_now(),
            updated_at=_now(),
        )
    )
    session.commit()
    if not claimed.rowcount:
        return None
    job = _row_to_job(row)
    job.status = "running"
    return job


def mark_graph_jobs_interrupted(session, job_ids, *, requeue: bool, message: str) -> int:
    """进程退出前处置在跑的图谱构建，返回实际处置数（终态行跳过）。

    requeue=True 置回 queued 由下一个 worker 自动续跑（已抽取窗口命中
    LLM 响应缓存，续跑近乎零成本）；False 置 error。两者都清空心跳归属。
    """
    if not job_ids:
        return 0
    from foundation.domains.pipeline.models.pipeline_job import PipelineJob as JobRow

    now = _now()
    changed = 0
    try:
        for job_id in job_ids:
            row = session.get(JobRow, job_id)
            if row is None or row.status in TERMINAL_STATUSES:
                continue
            if requeue:
                row.status = "queued"
                row.owner_id = None
                row.heartbeat_at = None
            else:
                row.status = "error"
                row.error = message
            row.progress = {**(row.progress or {}), "message": message}
            row.updated_at = now
            changed += 1
        session.commit()
    except Exception:
        session.rollback()
        logger.warning("[流水线任务] 退出处置图谱构建失败 ids=%s", job_ids, exc_info=True)
    return changed


class PipelineJobManager:
    def __init__(self, max_workers: int = 4):
        self.owner_id = f"{uuid.uuid4().hex[:12]}:{os.getpid()}"
        self.max_workers = max_workers
        self._lock = threading.RLock()
        # 本进程提交的任务的写穿缓存；跨 worker 读取直接查库
        self._jobs: dict[str, PipelineJob] = {}
        self._executor = ThreadPoolExecutor(max_workers=max_workers, thread_name_prefix="pipeline-job")
        self._stop_heartbeat = threading.Event()
        self._heartbeat_thread = threading.Thread(
            target=self._heartbeat_loop,
            name="pipeline-job-heartbeat",
            daemon=True,
        )
        self._recover_orphans()
        self._heartbeat_thread.start()

    # ─── 数据库访问 ─────────────────────────────────────────────────────

    @staticmethod
    def _session():
        from foundation.infra.database import get_sync_db
        return get_sync_db()

    def _insert_row(self, job: PipelineJob) -> None:
        from foundation.domains.pipeline.models.pipeline_job import (
            PipelineJob as JobRow,
        )

        session = self._session()
        try:
            session.add(JobRow(
                id=job.id,
                job_type=job.job_type,
                label=job.label,
                params=job.params,
                status=job.status,
                progress=job.progress,
                heartbeat_at=_now(),
                owner_id=self.owner_id,
            ))
            session.commit()
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    def _update_row(self, job: PipelineJob, force: bool) -> None:
        from foundation.domains.pipeline.models.pipeline_job import (
            PipelineJob as JobRow,
        )

        now = time.monotonic()
        if not force and now - job.last_flush_at < FLUSH_INTERVAL_SECONDS:
            return
        job.last_flush_at = now
        session = self._session()
        try:
            row = session.get(JobRow, job.id)
            if row is None:
                return
            row.status = job.status
            row.progress = dict(job.progress) if job.progress else None
            row.result = job.result
            row.error = job.error
            row.updated_at = _now()
            if job.status not in TERMINAL_STATUSES:
                row.heartbeat_at = _now()
                row.owner_id = self.owner_id
            session.commit()
        except Exception:
            session.rollback()
            # 进度落库失败不中断任务执行，下一轮节流窗口重试
            logger.warning("[流水线任务] 进度写库失败 id=%s", job.id, exc_info=True)
            job.last_flush_at = 0.0
        finally:
            session.close()

    def _recover_orphans(self) -> None:
        """回收执行进程已死亡的孤儿任务（多 worker 安全）。

        只回收心跳超过 ORPHAN_TTL 未刷新的非终态任务：本进程与其他存活
        worker 的任务心跳由各自的心跳线程持续刷新，不会被误杀。
        """
        from sqlalchemy import select

        from foundation.domains.pipeline.models.pipeline_job import (
            PipelineJob as JobRow,
        )

        stale_before = _now() - ORPHAN_TTL
        session = self._session()
        try:
            rows = session.execute(
                select(JobRow).where(
                    JobRow.status.in_(("queued", "running")),
                    (JobRow.heartbeat_at.is_(None)) | (JobRow.heartbeat_at < stale_before),
                )
            ).scalars().all()
            # 六类任务的 queued 都是合法长态（等待 ingest worker 领取——
            # R2 起全部任务出 API 进程，见 submit(enqueue_only)），不按孤儿回收；
            # 只有 running 且心跳过期的行才判定执行进程死亡。
            rows = [r for r in rows if r.status != "queued"]
            for row in rows:
                row.status = "error"
                row.error = "服务重启，后台任务已中断，请重新提交"
                row.progress = {**(row.progress or {}), "message": row.error}
                row.updated_at = _now()
            if rows:
                session.commit()
                logger.warning("[流水线任务] 孤儿回收 数量=%d ids=%s", len(rows), [r.id for r in rows])
                for row in rows:
                    self._fail_job_placeholder(row.id, row.error)
        except Exception:
            session.rollback()
            logger.warning("[流水线任务] 孤儿回收失败", exc_info=True)
        finally:
            session.close()

    @staticmethod
    def _fail_job_placeholder(job_id: str, message: str) -> None:
        """任务转 error 时联动把登记表占位行置 failed（幂等，失败仅告警）"""
        try:
            from foundation.domains.pipeline.services.artifact_registry_service import (
                fail_placeholder_safely,
            )

            fail_placeholder_safely(job_id, message)
        except Exception:
            logger.debug("[流水线任务] 占位行置失败联动异常 id=%s", job_id, exc_info=True)

    def _heartbeat_loop(self) -> None:
        from sqlalchemy import update

        from foundation.domains.pipeline.models.pipeline_job import (
            PipelineJob as JobRow,
        )

        while not self._stop_heartbeat.wait(HEARTBEAT_INTERVAL_SECONDS):
            with self._lock:
                active_ids = [
                    job.id for job in self._jobs.values()
                    if job.status not in TERMINAL_STATUSES
                ]
            if not active_ids:
                continue
            session = self._session()
            try:
                session.execute(
                    update(JobRow)
                    .where(JobRow.id.in_(active_ids), JobRow.status.in_(("queued", "running")))
                    .values(heartbeat_at=_now(), owner_id=self.owner_id)
                )
                session.commit()
            except Exception:
                session.rollback()
                logger.warning("[流水线任务] 心跳刷新失败 ids=%s", active_ids, exc_info=True)
            finally:
                session.close()

    def shutdown(self) -> None:
        self._stop_heartbeat.set()

    # ─── 对外接口 ───────────────────────────────────────────────────────

    def get(self, job_id: str) -> PipelineJob | None:
        with self._lock:
            job = self._jobs.get(job_id)
        if job is not None:
            return job
        return self._load_from_db(job_id)

    def _load_from_db(self, job_id: str) -> PipelineJob | None:
        from foundation.domains.pipeline.models.pipeline_job import (
            PipelineJob as JobRow,
        )

        session = self._session()
        try:
            row = session.get(JobRow, job_id)
            return _row_to_job(row) if row else None
        finally:
            session.close()

    def list_jobs(
        self,
        job_type: str | None = None,
        status: str | None = None,
        limit: int = 50,
    ) -> list[PipelineJob]:
        from sqlalchemy import select

        from foundation.domains.pipeline.models.pipeline_job import (
            PipelineJob as JobRow,
        )

        stmt = select(JobRow)
        if job_type:
            stmt = stmt.where(JobRow.job_type == job_type)
        if status:
            stmt = stmt.where(JobRow.status == status)
        stmt = stmt.order_by(JobRow.created_at.desc(), JobRow.id.desc()).limit(limit)
        session = self._session()
        try:
            rows = session.execute(stmt).scalars().all()
            return [_row_to_job(row) for row in rows]
        finally:
            session.close()

    def list_jobs_paged(
        self,
        job_types: list[str] | None = None,
        status: str | None = None,
        page: int = 1,
        page_size: int = 10,
    ) -> dict[str, Any]:
        """分页列出任务（created_at 倒序），返回 {items, total, page, page_size}。

        job_types 传多个类型时合并为一个时间线。
        """
        from sqlalchemy import func, select

        from foundation.domains.pipeline.models.pipeline_job import (
            PipelineJob as JobRow,
        )

        filters = []
        if job_types:
            filters.append(JobRow.job_type.in_(job_types))
        if status:
            filters.append(JobRow.status == status)
        session = self._session()
        try:
            total = session.execute(
                select(func.count()).select_from(JobRow).where(*filters)
            ).scalar_one()
            stmt = (
                select(JobRow)
                .where(*filters)
                .order_by(JobRow.created_at.desc(), JobRow.id.desc())
                .offset((page - 1) * page_size)
                .limit(page_size)
            )
            rows = session.execute(stmt).scalars().all()
            return {
                "items": [_row_to_job(row) for row in rows],
                "total": int(total),
                "page": page,
                "page_size": page_size,
            }
        finally:
            session.close()

    def cancel(self, job_id: str, message: str = "任务已取消") -> PipelineJob | None:
        """取消任务（M4：应用层枚举 canceled，任务表无 DDL）。

        仅 queued / running 可取消：先从写穿缓存摘除（执行线程后续 publish
        变 no-op，不会覆盖终态），再写库 status=canceled。终态任务原样返回，
        由调用方判定冲突；不存在返回 None。
        """
        with self._lock:
            self._jobs.pop(job_id, None)
        from foundation.domains.pipeline.models.pipeline_job import (
            PipelineJob as JobRow,
        )

        session = self._session()
        try:
            row = session.get(JobRow, job_id)
            if row is None:
                return None
            if row.status in ("done", "error", "canceled"):
                return _row_to_job(row)
            row.status = "canceled"
            row.error = None
            row.progress = {**(row.progress or {}), "message": message}
            row.updated_at = _now()
            session.commit()
            session.refresh(row)
            logger.info("[流水线任务] 已取消 id=%s type=%s", job_id, row.job_type)
            return _row_to_job(row)
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    def submit(
        self,
        job_type: str,
        params: dict[str, Any],
        label: str = "",
        *,
        enqueue_only: bool = False,
    ) -> PipelineJob:
        """提交任务。

        enqueue_only=False（默认）：入库后在**本进程**线程池执行（R2 之前的
        load/chunk/embed/store 行为，兼容单进程部署与既有调用方）。
        enqueue_only=True：纯入队——只建 queued 占位行，由 ingest worker
        领取执行（R2 六类任务全部出 API 进程）。
        """
        if job_type not in JOB_TYPES:
            raise ValueError(f"不支持的任务类型: {job_type}")
        job = PipelineJob(
            id=str(uuid.uuid4()),
            job_type=job_type,
            label=label or job_type,
            params=params,
        )
        self._insert_row(job)
        if enqueue_only:
            logger.info(
                "[流水线任务] 已入队待领取 type=%s id=%s label=%s", job_type, job.id, job.label
            )
            return job
        with self._lock:
            self._jobs[job.id] = job
        self._executor.submit(self._run_job, job.id)
        logger.info("[流水线任务] 已提交 type=%s id=%s label=%s owner=%s", job_type, job.id, job.label, self.owner_id)
        return job

    def enqueue(self, job_type: str, params: dict[str, Any], label: str = "") -> PipelineJob:
        """只入库排队，不在本进程执行；由独立 worker 轮询领取（当前用于 graph 构建）。"""
        if job_type not in JOB_TYPES:
            raise ValueError(f"不支持的任务类型: {job_type}")
        job = PipelineJob(
            id=str(uuid.uuid4()),
            job_type=job_type,
            label=label or job_type,
            params=params,
        )
        self._insert_row(job)
        logger.info("[流水线任务] 已入队待领取 type=%s id=%s label=%s", job_type, job.id, job.label)
        return job

    def try_claim_graph_job(self, job_type: str = "graph") -> str | None:
        """领取一条 queued 的图谱任务到本进程执行（独立 worker 调用）。

        领取后纳入内存写穿缓存，进度落库与心跳由本 manager 的既有机制接管。
        同一 worker 同时只跑一个图谱任务（构建/索引均为长任务串行，
        避免双倍供应商开销——graph 与 graph_index 共享该串行额度）。
        返回任务 id；无可领取任务或已有图谱任务在跑返回 None。
        """
        with self._lock:
            active_graph = sum(
                1 for job in self._jobs.values()
                if job.job_type in ("graph", "graph_index")
                and job.status not in TERMINAL_STATUSES
            )
        if active_graph >= 1:
            return None

        session = self._session()
        try:
            claimed_job = claim_next_graph_job(session, self.owner_id, job_type=job_type)
        finally:
            session.close()
        if claimed_job is None:
            return None

        with self._lock:
            self._jobs[claimed_job.id] = claimed_job
        self._executor.submit(self._run_job, claimed_job.id)
        logger.info(
            "[流水线任务] worker 已领取图谱构建 id=%s label=%s owner=%s",
            claimed_job.id, claimed_job.label, self.owner_id,
        )
        return claimed_job.id

    def try_claim_graph_index_job(self) -> str | None:
        """领取图检索索引构建任务（graph_index）；与图谱构建共享串行额度。"""
        return self.try_claim_graph_job(job_type="graph_index")

    def try_claim_job(self, job_type: str) -> str | None:
        """领取任意一类任务到本进程执行（ingest worker 调用，R2 起六类全出进程）。

        - graph / graph_index：沿用图谱串行额度（全 worker 同时至多 1 个）；
        - load / chunk / embed / store：短任务，按 manager 线程池容量并行。

        领取后纳入内存写穿缓存，进度落库与心跳由本 manager 既有机制接管；
        无可领取任务或额度已满返回 None。
        """
        if job_type not in JOB_TYPES:
            raise ValueError(f"不支持的任务类型: {job_type}")
        if job_type in GRAPH_JOB_TYPES:
            return self.try_claim_graph_job(job_type=job_type)

        with self._lock:
            active_short = sum(
                1 for job in self._jobs.values()
                if job.job_type not in GRAPH_JOB_TYPES
                and job.status not in TERMINAL_STATUSES
            )
        if active_short >= self.max_workers:
            return None

        session = self._session()
        try:
            claimed_job = claim_next_graph_job(session, self.owner_id, job_type=job_type)
        finally:
            session.close()
        if claimed_job is None:
            return None

        with self._lock:
            self._jobs[claimed_job.id] = claimed_job
        self._executor.submit(self._run_job, claimed_job.id)
        logger.info(
            "[流水线任务] worker 已领取任务 type=%s id=%s label=%s owner=%s",
            job_type, claimed_job.id, claimed_job.label, self.owner_id,
        )
        return claimed_job.id

    def stop_active_jobs(self, *, requeue: bool, message: str) -> int:
        """进程退出前处置本进程在跑的**全部类型**任务，返回实际处置数。

        worker 排水语义：requeue=True 置回 queued 由下一个 worker 续跑，
        False 置 error；被处置后调用方应 os._exit 强退（见 WorkerLoop）。
        图谱族沿用 stop_active_graph_builds（历史调用方不变）。
        """
        with self._lock:
            active_ids = [
                job.id for job in self._jobs.values()
                if job.status not in TERMINAL_STATUSES
            ]
            for job_id in active_ids:
                self._jobs.pop(job_id, None)
        if not active_ids:
            return 0
        session = self._session()
        try:
            changed = mark_graph_jobs_interrupted(
                session, active_ids, requeue=requeue, message=message
            )
        finally:
            session.close()
        if changed:
            logger.warning(
                "[流水线任务] 进程退出处置在跑任务 requeue=%s 数量=%d ids=%s",
                requeue, changed, active_ids,
            )
        return changed

    def has_active_graph_job(self) -> bool:
        """当前 worker 是否正在执行图谱构建/索引任务（供全局串行调度判定）。"""
        with self._lock:
            return any(
                job.job_type in ("graph", "graph_index")
                and job.status not in TERMINAL_STATUSES
                for job in self._jobs.values()
            )

    def stop_active_graph_builds(self, *, requeue: bool, message: str) -> int:
        """进程退出前处置本进程在跑的图谱构建，返回实际处置数。

        构建线程没有协作取消令牌，无法真正中断：这里把任务从写穿缓存摘除
        （后续 publish 变 no-op，不会再覆盖状态）并写 DB 终态。调用方处置
        后应强制退出进程（os._exit）——否则 ThreadPoolExecutor 的 atexit
        会等构建线程跑完（小时级）才放行。
        """
        with self._lock:
            active_ids = [
                job.id for job in self._jobs.values()
                if job.job_type in ("graph", "graph_index")
                and job.status not in TERMINAL_STATUSES
            ]
            for job_id in active_ids:
                self._jobs.pop(job_id, None)
        if not active_ids:
            return 0
        session = self._session()
        try:
            changed = mark_graph_jobs_interrupted(
                session, active_ids, requeue=requeue, message=message
            )
        finally:
            session.close()
        if changed:
            logger.warning(
                "[流水线任务] 进程退出处置图谱构建 requeue=%s 数量=%d ids=%s",
                requeue, changed, active_ids,
            )
        return changed

    def publish(self, job_id: str, event: dict[str, Any]) -> None:
        with self._lock:
            job = self._jobs.get(job_id)
        if job is None:
            return
        event_type = event.get("type")
        if event_type == "progress":
            job.progress = {
                **job.progress,
                "value": event.get("value"),
                "message": event.get("message"),
            }
        elif event_type in {"started", "preprocessing", "batch"}:
            job.progress = {
                **job.progress,
                "current": event.get("current") or event.get("stored_count"),
                "total": event.get("total") or event.get("total_count"),
                "message": event.get("message") or event_type,
                **{
                    key: event[key]
                    for key in (
                        "elapsed_ms",
                        "throughput_per_second",
                        "eta_seconds",
                        "retry_count",
                        "concurrency",
                    )
                    if key in event
                },
            }
        elif event_type == "done":
            job.status = "done"
            job.result = {k: v for k, v in event.items() if k != "type"}
            job.progress = {**job.progress, "value": 100, "message": "已完成"}
        elif event_type == "error":
            job.status = "error"
            job.error = event.get("message") or "任务失败"
        job.updated_at = _now().isoformat()
        self._update_row(job, force=event_type in TERMINAL_STATUSES)
        if job.status == "error":
            self._fail_job_placeholder(job_id, job.error or "任务失败")

    def _run_job(self, job_id: str) -> None:
        with self._lock:
            job = self._jobs.get(job_id)
        if job is None:
            return
        job.status = "running"
        job.updated_at = _now().isoformat()
        self._update_row(job, force=True)
        try:
            from foundation.domains.pipeline.services.pipeline_job_runners import (
                run_pipeline_job,
            )
            run_pipeline_job(self, job)
            if job.status not in TERMINAL_STATUSES:
                self.publish(job.id, {"type": "error", "message": "任务结束但未返回完成事件"})
        except Exception as exc:
            logger.exception("[流水线任务] 执行失败 id=%s", job_id)
            self.publish(job.id, {"type": "error", "message": str(exc)})
        finally:
            # 终态后从写穿缓存摘除，读取路径回落数据库
            with self._lock:
                if self._jobs.get(job_id) is job:
                    self._jobs.pop(job_id, None)


_manager: PipelineJobManager | None = None
_manager_lock = threading.Lock()


def get_pipeline_job_manager() -> PipelineJobManager:
    global _manager
    if _manager is None:
        with _manager_lock:
            if _manager is None:
                _manager = PipelineJobManager()
    return _manager
