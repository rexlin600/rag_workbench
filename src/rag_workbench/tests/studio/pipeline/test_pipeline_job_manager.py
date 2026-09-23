"""
流水线任务管理器（DB 持久化）测试

验证场景：
- submit 落库且派发执行（runner 可替换）
- publish progress/done/error 更新内存与数据库行
- 终态强制落库、非终态按节流窗口合并
- 孤儿回收：心跳过期的非终态任务被置 error，新鲜心跳不受影响
- 登记表占位行生命周期：processing → completed / failed / register 回退
"""

import time
from datetime import timedelta
from pathlib import Path

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlmodel import SQLModel

from rag_workbench.studio.models.pipeline_artifact import PipelineArtifact
from rag_workbench.studio.models.pipeline_job import PipelineJob as JobRow
from rag_workbench.studio.services.pipeline import artifact_registry_service as registry_service
from rag_workbench.studio.services.pipeline.pipeline_job_manager import (
    PipelineJobManager,
    TERMINAL_STATUSES,
    _utcnow,
)


@pytest.fixture(autouse=True)
def sync_db(monkeypatch, tmp_path):
    """sqlite 任务表+登记表；get_sync_db 替换为会话工厂（对齐生产
    '每次调用新开 session' 语义——manager 的工作线程与测试线程各自
    持有独立会话，避免 sqlite 线程亲和导致的竞态）"""
    engine = create_engine(
        f"sqlite:///{tmp_path / 'jobs.db'}",
        connect_args={"check_same_thread": False},
    )
    SQLModel.metadata.create_all(engine, tables=[JobRow.__table__, PipelineArtifact.__table__])
    factory = sessionmaker(bind=engine)
    monkeypatch.setattr("rag_workbench.core.database.get_sync_db", factory)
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
        "rag_workbench.studio.services.pipeline.pipeline_job_runners.run_pipeline_job",
        _fake_runner,
    )
    mgr = PipelineJobManager(max_workers=2)
    yield mgr
    mgr.shutdown()
    mgr._executor.shutdown(wait=False)


def _row(sync_db, job_id: str) -> JobRow:
    # 独立短会话读，读完即关：测试断言会话若持有长事务，
    # sqlite 读锁会阻塞 worker 线程的 UPDATE 到 busy-timeout
    from rag_workbench.core.database import get_sync_db

    session = get_sync_db()
    try:
        return session.get(JobRow, job_id)
    finally:
        # 只 close（expunge 但保留已加载属性）；显式 rollback 会过期实例，
        # 导致返回后属性访问触发 DetachedInstanceError
        session.close()


def _put(manager: PipelineJobManager, job_id: str = "job-x", job_type: str = "chunk"):
    """直插内存任务并落库（不经过 executor），用于精确控制事件序列"""
    from rag_workbench.studio.services.pipeline.pipeline_job_manager import PipelineJob

    job = PipelineJob(id=job_id, job_type=job_type, label="demo", params={})
    manager._insert_row(job)
    manager._jobs[job.id] = job
    return job


def test_submit_persists_and_runs_to_done(manager, sync_db):
    job = manager.submit("chunk", {"file_id": "f1"}, label="demo")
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
    manager.publish(job.id, {"type": "progress", "value": 40, "message": "切块中"})
    fetched = manager.get(job.id)
    assert fetched.progress["value"] == 40
    assert fetched.status == "queued"
    # progress 为非终态事件，受节流控制；强制落库后行内可见
    manager._update_row(manager._jobs[job.id], force=True)
    row = _row(sync_db, job.id)
    assert row.progress["value"] == 40
    assert row.status == "queued"


def test_error_event_marks_row_error_and_fails_placeholder(manager, sync_db):
    job = _put(manager, "job-err")
    registry_service.insert_processing_placeholder_safely("chunk", job.id, "a.pdf")

    manager.publish(job.id, {"type": "error", "message": "加载失败"})

    row = _row(sync_db, job.id)
    assert row.status == "error"
    assert row.error == "加载失败"
    placeholder = sync_db.execute(
        select(PipelineArtifact).where(PipelineArtifact.job_id == job.id)
    ).scalars().one()
    assert placeholder.status == "failed"
    assert placeholder.error_message == "加载失败"


def test_orphan_recovery_marks_stale_rows(sync_db, monkeypatch):
    # 两条非终态：一条心跳过期，一条新鲜
    stale = JobRow(id="stale-job", job_type="load", label="a", status="running",
                   heartbeat_at=_utcnow() - timedelta(minutes=10))
    fresh = JobRow(id="fresh-job", job_type="load", label="b", status="running",
                   heartbeat_at=_utcnow())
    sync_db.add_all([stale, fresh])
    sync_db.commit()

    PipelineJobManager(max_workers=1).shutdown()

    assert sync_db.get(JobRow, "stale-job").status == "error"
    assert "服务重启" in sync_db.get(JobRow, "stale-job").error
    assert sync_db.get(JobRow, "fresh-job").status == "running"


def test_placeholder_lifecycle_complete(sync_db):
    service = registry_service.ArtifactRegistryService(sync_db)
    service.insert_processing_placeholder("load", "job-9", "报告.docx", {"loader_id": "pdf"})

    row = sync_db.execute(select(PipelineArtifact).where(PipelineArtifact.job_id == "job-9")).scalars().one()
    assert row.status == "processing"

    metadata = {
        "id": "art-1",
        "doc_id": "doc-1",
        "doc_name": "报告.docx",
        "loading": {"total": 3, "loading_name": "PDF加载器"},
    }
    done = service.complete_placeholder("job-9", "load", metadata, Path("/tmp/art-1.jsonl"))
    assert done is True
    sync_db.refresh(row)
    assert row.status == "completed"
    assert row.artifact_id == "art-1"
    assert row.doc_id == "doc-1"
    assert row.item_count == 3
    assert row.file_path == "/tmp/art-1.jsonl"


def test_placeholder_lifecycle_fail(sync_db):
    service = registry_service.ArtifactRegistryService(sync_db)
    service.insert_processing_placeholder("chunk", "job-10", "b.pdf")
    updated = service.fail_placeholder("job-10", "切块超时")
    assert updated == 1
    row = sync_db.execute(select(PipelineArtifact).where(PipelineArtifact.job_id == "job-10")).scalars().one()
    assert row.status == "failed"
    assert row.error_message == "切块超时"
    # 幂等：再次置失败不再命中
    assert service.fail_placeholder("job-10", "again") == 0


def test_register_artifact_safely_completes_placeholder(sync_db, monkeypatch):
    service = registry_service.ArtifactRegistryService(sync_db)
    service.insert_processing_placeholder("embed", "job-11", "c.pdf")
    token = registry_service.current_job_id.set("job-11")
    try:
        registry_service.register_artifact_safely(
            sync_db, "embed",
            {"id": "art-2", "doc_id": "doc-2", "embedding": {"total": 5}},
            Path("/tmp/art-2.jsonl"),
        )
    finally:
        registry_service.current_job_id.reset(token)
    row = sync_db.execute(select(PipelineArtifact).where(PipelineArtifact.artifact_id == "art-2")).scalars().one()
    assert row.status == "completed"
    assert row.job_id == "job-11"


def test_register_artifact_safely_falls_back_without_placeholder(sync_db):
    # 无任务上下文（存量回填路径）→ 普通 register
    registry_service.register_artifact_safely(
        sync_db, "load",
        {"id": "art-3", "doc_id": "doc-3", "loading": {"total": 1}},
        Path("/tmp/art-3.jsonl"),
    )
    row = sync_db.execute(select(PipelineArtifact).where(PipelineArtifact.artifact_id == "art-3")).scalars().one()
    assert row.status == "completed"
    assert row.job_id is None


def test_complete_placeholder_yields_to_existing_artifact(sync_db):
    """重跑同一产物：真实产物已有登记行时，占位行让位并走幂等更新"""
    service = registry_service.ArtifactRegistryService(sync_db)
    registry_service.register_artifact_safely(
        sync_db, "load",
        {"id": "art-4", "doc_id": "doc-4", "loading": {"total": 2}},
        Path("/tmp/art-4.jsonl"),
    )
    service.insert_processing_placeholder("load", "job-12", "d.pdf")

    token = registry_service.current_job_id.set("job-12")
    try:
        registry_service.register_artifact_safely(
            sync_db, "load",
            {"id": "art-4", "doc_id": "doc-4", "loading": {"total": 9}},
            Path("/tmp/art-4.jsonl"),
        )
    finally:
        registry_service.current_job_id.reset(token)
    # 占位行已删除，仅剩真实产物行且被幂等更新
    rows = sync_db.execute(select(PipelineArtifact).where(PipelineArtifact.doc_id == "doc-4")).scalars().all()
    assert len(rows) == 1
    assert rows[0].artifact_id == "art-4"
    assert rows[0].item_count == 9


def test_terminal_statuses_constant():
    assert TERMINAL_STATUSES == frozenset({"done", "error"})
