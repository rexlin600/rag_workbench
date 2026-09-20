"""
流水线后台任务：提交后在进程内线程跑完，不随 SSE / 关 Tab 取消。
"""

from __future__ import annotations

import json
import logging
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)

JOB_TYPES = ("load", "chunk", "embed", "store")
TERMINAL_STATUSES = frozenset({"done", "error"})
MAX_EVENTS = 400
PERSIST_INTERVAL_SECONDS = 2.0


def _utcnow() -> str:
    return datetime.now(timezone.utc).isoformat()


@dataclass
class PipelineJob:
    id: str
    job_type: str
    label: str
    params: Dict[str, Any]
    status: str = "queued"
    progress: Dict[str, Any] = field(default_factory=dict)
    result: Optional[Dict[str, Any]] = None
    error: Optional[str] = None
    events: List[Dict[str, Any]] = field(default_factory=list)
    created_at: str = field(default_factory=_utcnow)
    updated_at: str = field(default_factory=_utcnow)
    cond: threading.Condition = field(default_factory=threading.Condition, repr=False)
    last_persist_at: float = field(default=0.0, repr=False)
    # 事件单调递增序号（从 1 开始）。events 超过 MAX_EVENTS 会从头截断，
    # 消费方必须用 seq 过滤而非位置下标，否则截断后下标错位、SSE 永久停滞
    next_seq: int = 1

    def to_public_dict(self) -> Dict[str, Any]:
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
            "event_count": len(self.events),
        }

    def to_persist_dict(self) -> Dict[str, Any]:
        slim_events = []
        for event in self.events[-80:]:
            if event.get("type") == "document_batch":
                slim_events.append({
                    "type": "document_batch",
                    "batch_index": event.get("batch_index"),
                    "batch_size": event.get("batch_size"),
                })
            else:
                slim_events.append(event)
        return {
            **self.to_public_dict(),
            "params": self.params,
            "events": slim_events,
        }


class PipelineJobManager:
    def __init__(self, job_dir: Optional[Path] = None, max_workers: int = 4):
        if job_dir is None:
            from rag_workbench.utils.runtime_paths_util import PIPELINE_JOB_DIR
            job_dir = PIPELINE_JOB_DIR
        self.job_dir = Path(job_dir)
        self.job_dir.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._jobs: Dict[str, PipelineJob] = {}
        self._executor = ThreadPoolExecutor(max_workers=max_workers, thread_name_prefix="pipeline-job")
        self._recover_orphans()

    def _job_path(self, job_id: str) -> Path:
        return self.job_dir / f"{job_id}.json"

    def _persist(self, job: PipelineJob, force: bool = False) -> None:
        now = time.time()
        if not force and now - job.last_persist_at < PERSIST_INTERVAL_SECONDS:
            return
        job.last_persist_at = now
        path = self._job_path(job.id)
        tmp = path.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(job.to_persist_dict(), ensure_ascii=False), encoding="utf-8")
        tmp.replace(path)

    def _recover_orphans(self) -> None:
        for path in self.job_dir.glob("*.json"):
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
            except Exception as exc:
                logger.warning("读取流水线任务失败 path=%s 错误=%s", path, exc)
                continue
            job_id = data.get("id") or path.stem
            job = PipelineJob(
                id=job_id,
                job_type=data.get("job_type") or "load",
                label=data.get("label") or "",
                params=data.get("params") or {},
                status=data.get("status") or "error",
                progress=data.get("progress") or {},
                result=data.get("result"),
                error=data.get("error"),
                events=list(data.get("events") or []),
                created_at=data.get("created_at") or _utcnow(),
                updated_at=data.get("updated_at") or _utcnow(),
            )
            job.next_seq = max((event.get("seq", 0) for event in job.events), default=0) + 1
            if job.status not in TERMINAL_STATUSES:
                job.status = "error"
                job.error = "服务重启，后台任务已中断，请重新提交"
                job.events.append({"type": "error", "message": job.error, "seq": job.next_seq})
                job.next_seq += 1
                job.updated_at = _utcnow()
                self._persist(job, force=True)
            self._jobs[job.id] = job

    def get(self, job_id: str) -> Optional[PipelineJob]:
        with self._lock:
            return self._jobs.get(job_id)

    def list_jobs(
        self,
        job_type: Optional[str] = None,
        status: Optional[str] = None,
        limit: int = 50,
    ) -> List[PipelineJob]:
        with self._lock:
            items = list(self._jobs.values())
        items.sort(key=lambda job: job.created_at, reverse=True)
        if job_type:
            items = [job for job in items if job.job_type == job_type]
        if status:
            items = [job for job in items if job.status == status]
        return items[:limit]

    def submit(self, job_type: str, params: Dict[str, Any], label: str = "") -> PipelineJob:
        if job_type not in JOB_TYPES:
            raise ValueError(f"不支持的任务类型: {job_type}")
        job = PipelineJob(
            id=str(uuid.uuid4()),
            job_type=job_type,
            label=label or job_type,
            params=params,
        )
        with self._lock:
            self._jobs[job.id] = job
        self._persist(job, force=True)
        self._executor.submit(self._run_job, job.id)
        logger.info("[流水线任务] 已提交 type=%s id=%s label=%s", job_type, job.id, job.label)
        return job

    def publish(self, job_id: str, event: Dict[str, Any]) -> None:
        job = self.get(job_id)
        if job is None:
            return
        with job.cond:
            event = {**event, "seq": job.next_seq}
            job.next_seq += 1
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
            job.events.append(event)
            if len(job.events) > MAX_EVENTS:
                job.events = job.events[-MAX_EVENTS:]
            job.updated_at = _utcnow()
            self._persist(job, force=event_type in TERMINAL_STATUSES)
            job.cond.notify_all()

    def wait_events(self, job_id: str, after_seq: int, timeout: float = 1.0) -> List[Dict[str, Any]]:
        """返回 seq 大于 after_seq 的事件。

        用 seq 过滤而非位置下标：events 被截断（MAX_EVENTS）时，
        落后的消费方会跳过已丢弃的事件继续跟进，而不是永久拿不到新事件。
        """
        job = self.get(job_id)
        if job is None:
            return []
        with job.cond:
            pending = [event for event in job.events if event.get("seq", 0) > after_seq]
            if pending:
                return pending
            if job.status in TERMINAL_STATUSES:
                return []
            job.cond.wait(timeout)
            return [event for event in job.events if event.get("seq", 0) > after_seq]

    def _run_job(self, job_id: str) -> None:
        job = self.get(job_id)
        if job is None:
            return
        with job.cond:
            job.status = "running"
            job.updated_at = _utcnow()
            job.cond.notify_all()
        self._persist(job, force=True)
        try:
            from rag_workbench.studio.services.pipeline.pipeline_job_runners import run_pipeline_job
            run_pipeline_job(self, job)
            if job.status not in TERMINAL_STATUSES:
                self.publish(job.id, {"type": "error", "message": "任务结束但未返回完成事件"})
        except Exception as exc:
            logger.exception("[流水线任务] 执行失败 id=%s", job_id)
            self.publish(job.id, {"type": "error", "message": str(exc)})


_manager: Optional[PipelineJobManager] = None
_manager_lock = threading.Lock()


def get_pipeline_job_manager() -> PipelineJobManager:
    global _manager
    if _manager is None:
        with _manager_lock:
            if _manager is None:
                _manager = PipelineJobManager()
    return _manager
