"""
图谱构建任务领取逻辑测试（sqlite 降级路径）

验证场景：
- claim_next_graph_job 领取 queued → running + owner + 心跳写入
- 无 queued、终态、其他 job_type 的行不被领取；graph 的 queued 才可领取
- 多条 queued 按创建时间先后领取（FIFO）
"""

import uuid

import pytest
from rag_workbench.studio.models.pipeline_job import PipelineJob as JobRow
from rag_workbench.studio.services.pipeline.pipeline_job_manager import (
    claim_next_graph_job,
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
