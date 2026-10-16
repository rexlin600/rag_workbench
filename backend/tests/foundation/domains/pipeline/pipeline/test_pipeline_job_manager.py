"""
流水线任务管理器（DB 持久化）测试

验证场景：
- submit 落库且派发执行（runner 可替换）
- publish progress/done/error 更新内存与数据库行
- 终态强制落库、非终态按节流窗口合并
- 孤儿回收：心跳过期的非终态任务被置 error，新鲜心跳不受影响
- 任务类型收敛（阶段 3）：仅 kb_dag/kb_task/graph/graph_index
"""

import time
from datetime import timedelta

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlmodel import SQLModel

from foundation.domains.pipeline.models.pipeline_job import PipelineJob as JobRow
from foundation.domains.pipeline.services.pipeline_job_manager import (
    JOB_TYPES,
    PipelineJobManager,
    TERMINAL_STATUSES,
    _now,
)


@pytest.fixture(autouse=True)
def sync_db(monkeypatch, tmp_path):
    """sqlite 任务表；get_sync_db 替换为会话工厂（对齐生产
    '每次调用新开 session' 语义——manager 的工作线程与测试线程各自
    持有独立会话，避免 sqlite 线程亲和导致的竞态）"""
    engine = create_engine(
        f"sqlite:///{tmp_path / 'jobs.db'}",
        connect_args={"check_same_thread": False},
    )
    SQLModel.metadata.create_all(engine, tables=[JobRow.__table__])
    factory = sessionmaker(bind=engine)
    monkeypatch.setattr("foundation.infra.database.get_sync_db", factory)
    session = factory()
    yield session
    session.close()
    engine.dispose()


@pytest.fixture
def manager(sync_db, monkeypatch):
    """执行器被替换为可控行为的管理器（不发真实加载/嵌入请求）"""
    def _fake_runner(mgr, job):
        mgr.publish(job.id, {"type": "done", "summary": "ok"})

    monkeypatch.setattr(
        "foundation.domains.pipeline.services.pipeline_job_runners.run_pipeline_job",
        _fake_runner,
    )
    mgr = PipelineJobManager(max_workers=2)
    yield mgr
    mgr.shutdown()
    mgr._executor.shutdown(wait=False)


def _row(sync_db, job_id: str) -> JobRow:
    # 独立短会话读，读完即关：测试断言会话若持有长事务，
    # sqlite 读锁会阻塞 worker 线程的 UPDATE 到 busy-timeout
    from foundation.infra.database import get_sync_db

    session = get_sync_db()
    try:
        return session.get(JobRow, job_id)
    finally:
        # 只 close（expunge 但保留已加载属性）；显式 rollback 会过期实例，
        # 导致返回后属性访问触发 DetachedInstanceError
        session.close()


def _put(manager: PipelineJobManager, job_id: str = "job-x", job_type: str = "graph_index"):
    """直插内存任务并落库（不经过 executor），用于精确控制事件序列"""
    from foundation.domains.pipeline.services.pipeline_job_manager import PipelineJob

    job = PipelineJob(id=job_id, job_type=job_type, label="demo", params={})
    manager._insert_row(job)
    manager._jobs[job.id] = job
    return job


def test_submit_persists_and_runs_to_done(manager, sync_db):
    job = manager.submit("kb_task", {"task_type": "storage_migration", "migration_id": 1}, label="demo")
    for _ in range(50):
        row = _row(sync_db, job.id)
        if row is not None and row.status == "done":
            break
        time.sleep(0.05)
    row = _row(sync_db, job.id)
    assert row is not None
    assert row.status == "done"
    assert row.result == {"summary": "ok"}
    assert row.owner_id == manager.owner_id
    # 终态后内存缓存摘除，读取回落到数据库
    fetched = manager.get(job.id)
    assert fetched is not None
    assert fetched.status == "done"


def test_publish_progress_updates_memory_and_row(manager, sync_db):
    job = _put(manager)
    manager.publish(job.id, {"type": "progress", "value": 40, "message": "读取图谱快照"})
    fetched = manager.get(job.id)
    assert fetched.progress["value"] == 40
    assert fetched.status == "queued"
    # progress 为非终态事件，受节流控制；强制落库后行内可见
    manager._update_row(manager._jobs[job.id], force=True)
    row = _row(sync_db, job.id)
    assert row.progress["value"] == 40
    assert row.status == "queued"


def test_error_event_marks_row_error(manager, sync_db):
    job = _put(manager, "job-err")

    manager.publish(job.id, {"type": "error", "message": "构建失败"})

    row = _row(sync_db, job.id)
    assert row.status == "error"
    assert row.error == "构建失败"


def test_orphan_recovery_marks_stale_rows(sync_db, monkeypatch):
    # 两条非终态：一条心跳过期，一条新鲜
    stale = JobRow(id="stale-job", job_type="graph", label="a", status="running",
                   heartbeat_at=_now() - timedelta(minutes=10))
    fresh = JobRow(id="fresh-job", job_type="graph", label="b", status="running",
                   heartbeat_at=_now())
    sync_db.add_all([stale, fresh])
    sync_db.commit()

    PipelineJobManager(max_workers=1).shutdown()

    assert sync_db.get(JobRow, "stale-job").status == "error"
    assert "服务重启" in sync_db.get(JobRow, "stale-job").error
    assert sync_db.get(JobRow, "fresh-job").status == "running"


def test_terminal_statuses_constant():
    assert TERMINAL_STATUSES == frozenset({"done", "error"})


def test_job_types_converged_after_phase3(manager):
    # 阶段 3：load/chunk/embed/store 旧链任务类型退役
    assert JOB_TYPES == ("kb_dag", "kb_task", "graph", "graph_index")
    with pytest.raises(ValueError):
        manager.submit("load", {"file_path": "/tmp/a.txt"})
    with pytest.raises(ValueError):
        manager.enqueue("store", {"file_path": "/tmp/a.jsonl"})
