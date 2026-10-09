"""
图谱构建任务领取/退出处置逻辑测试（sqlite 降级路径）

验证场景：
- claim_next_graph_job 领取 queued → running + owner + 心跳写入
- 无 queued、终态、其他 job_type 的行不被领取；graph 的 queued 才可领取
- 多条 queued 按创建时间先后领取（FIFO）
- mark_graph_jobs_interrupted：requeue 置回 queued 并清归属；error 写原因；
  终态行跳过
"""

import uuid
from datetime import datetime

import pytest
from foundation.domains.pipeline.models.pipeline_job import PipelineJob as JobRow
from foundation.domains.pipeline.services.pipeline_job_manager import (
    claim_next_graph_job,
    mark_graph_jobs_interrupted,
)
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlmodel import SQLModel


@pytest.fixture
def sync_db(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path / 'pipeline.db'}")
    SQLModel.metadata.create_all(engine, tables=[JobRow.__table__])
    session = sessionmaker(bind=engine)()
    yield session
    session.close()
    engine.dispose()


def _add_job(session, **kwargs) -> JobRow:
    kwargs.setdefault("job_type", "graph")
    job = JobRow(id=str(uuid.uuid4()), label="构建", **kwargs)
    session.add(job)
    session.commit()
    session.refresh(job)
    return job


def test_claim_marks_running_with_owner(sync_db):
    _add_job(sync_db, status="queued", params={"file_path": "/tmp/a.jsonl"})
    job = claim_next_graph_job(sync_db, "worker-a")
    assert job is not None
    assert job.status == "running"
    row = sync_db.get(JobRow, job.id)
    assert row.status == "running"
    assert row.owner_id == "worker-a"
    assert row.heartbeat_at is not None


def test_claim_returns_none_when_empty_or_non_graph(sync_db):
    assert claim_next_graph_job(sync_db, "worker-a") is None
    _add_job(sync_db, status="done")
    _add_job(sync_db, status="error", error="x")
    # 其他 job_type 的 queued 不归图谱领取
    _add_job(sync_db, status="queued", job_type="chunk")
    assert claim_next_graph_job(sync_db, "worker-a") is None


def test_claim_fifo_by_created_at(sync_db):
    later = _add_job(sync_db, status="queued")
    earlier = _add_job(sync_db, status="queued")
    # 显式拉大 created_at 差异，避免同秒提交顺序不稳定
    earlier.created_at = later.created_at.replace(second=0, microsecond=0)
    later.created_at = later.created_at.replace(second=59, microsecond=999999)
    sync_db.add(earlier)
    sync_db.add(later)
    sync_db.commit()

    job = claim_next_graph_job(sync_db, "worker-a")
    assert job is not None
    assert job.id == earlier.id


def test_mark_interrupted_requeue_clears_ownership(sync_db):
    running = _add_job(sync_db, status="running", owner_id="worker-a",
                       heartbeat_at=datetime.utcnow(), progress={"value": 30, "message": "跑着"})
    done = _add_job(sync_db, status="done")

    changed = mark_graph_jobs_interrupted(
        sync_db, [running.id, done.id], requeue=True, message="worker 停止"
    )

    assert changed == 1
    row = sync_db.get(JobRow, running.id)
    assert row.status == "queued"
    assert row.owner_id is None
    assert row.heartbeat_at is None
    assert row.progress["message"] == "worker 停止"
    # 终态行不受影响
    assert sync_db.get(JobRow, done.id).status == "done"


def test_mark_interrupted_error_writes_reason(sync_db):
    running = _add_job(sync_db, status="running", owner_id="worker-a")

    changed = mark_graph_jobs_interrupted(
        sync_db, [running.id], requeue=False, message="worker 停止，构建已中断"
    )

    assert changed == 1
    row = sync_db.get(JobRow, running.id)
    assert row.status == "error"
    assert row.error == "worker 停止，构建已中断"
    assert row.progress["message"] == "worker 停止，构建已中断"


def test_mark_interrupted_ignores_unknown_ids(sync_db):
    assert mark_graph_jobs_interrupted(sync_db, ["no-such-id"], requeue=True, message="x") == 0
    assert mark_graph_jobs_interrupted(sync_db, [], requeue=True, message="x") == 0
