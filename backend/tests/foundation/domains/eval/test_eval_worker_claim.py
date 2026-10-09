"""
评测 worker 领取/回收逻辑测试（sqlite 降级路径）

验证场景：
- claim_next_run 领取 pending → running + claimed/heartbeat 写入
- 无 pending 时返回 None；deleted 的 run 不被领取
- fail_stale_runs 只回收心跳过期的 running，新鲜的与 pending/终态不受影响
- refresh_heartbeats 只刷新 running 状态
"""

from datetime import timedelta

import pytest
from foundation.domains.eval.models.eval_run import EvalRun
from foundation.domains.eval.services.eval_worker_claim import (
    _now,
    acquire_scheduler_lock,
    claim_next_run,
    fail_stale_runs,
    has_pending_or_running_eval,
    refresh_heartbeats,
    release_scheduler_lock,
)
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlmodel import SQLModel


@pytest.fixture(autouse=True)
def sync_db(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path / 'eval.db'}")
    SQLModel.metadata.create_all(engine, tables=[EvalRun.__table__])
    session = sessionmaker(bind=engine)()
    yield session
    session.close()
    engine.dispose()


_next_id = [0]


def _add_run(session, **kwargs) -> EvalRun:
    # sqlite 下 BigInteger 主键不自增，测试内显式分配 id
    _next_id[0] += 1
    run = EvalRun(id=_next_id[0], eval_set_id=1, **kwargs)
    session.add(run)
    session.commit()
    session.refresh(run)
    return run


def test_claim_marks_running_with_owner(sync_db):
    _add_run(sync_db, status="pending", sample_config={"method": "random", "size": 100})
    claimed = claim_next_run(sync_db, "worker-a")
    assert claimed is not None
    assert claimed["sample_method"] == "random"
    assert claimed["sample_size"] == 100
    run = sync_db.get(EvalRun, claimed["id"])
    assert run.status == "running"
    assert run.claimed_by == "worker-a"
    assert run.claimed_at is not None
    assert run.heartbeat_at is not None


def test_claim_returns_none_when_empty_or_deleted(sync_db):
    assert claim_next_run(sync_db, "worker-a") is None
    _add_run(sync_db, status="pending", deleted_flag=True)
    assert claim_next_run(sync_db, "worker-a") is None


def test_claim_skips_non_pending(sync_db):
    _add_run(sync_db, status="done")
    _add_run(sync_db, status="running", claimed_by="other")
    assert claim_next_run(sync_db, "worker-a") is None


def test_claim_uses_priority_then_fifo(sync_db):
    low = _add_run(sync_db, status="pending", priority=0)
    high_first = _add_run(sync_db, status="pending", priority=10)
    high_second = _add_run(sync_db, status="pending", priority=10)

    assert claim_next_run(sync_db, "worker-a")["id"] == high_first.id
    assert claim_next_run(sync_db, "worker-a")["id"] == high_second.id
    assert claim_next_run(sync_db, "worker-a")["id"] == low.id


def test_pending_or_running_eval_blocks_graph_scheduler(sync_db):
    assert has_pending_or_running_eval(sync_db) is False
    _add_run(sync_db, status="pending")
    assert has_pending_or_running_eval(sync_db) is True


def test_scheduler_lock_is_a_noop_for_sqlite(sync_db):
    assert acquire_scheduler_lock(sync_db) is True
    release_scheduler_lock(sync_db)


def test_fail_stale_runs_only_targets_stale_running(sync_db):
    stale = _add_run(sync_db, status="running", heartbeat_at=_now() - timedelta(minutes=10))
    no_hb = _add_run(sync_db, status="running")  # 历史遗留：无心跳
    fresh = _add_run(sync_db, status="running", heartbeat_at=_now())
    pending = _add_run(sync_db, status="pending")

    recovered = fail_stale_runs(sync_db)

    assert recovered == 2
    assert sync_db.get(EvalRun, stale.id).status == "failed"
    assert sync_db.get(EvalRun, no_hb.id).status == "failed"
    assert sync_db.get(EvalRun, fresh.id).status == "running"
    assert sync_db.get(EvalRun, pending.id).status == "pending"


def test_refresh_heartbeats_updates_running_only(sync_db):
    running = _add_run(sync_db, status="running", heartbeat_at=_now() - timedelta(minutes=4))
    done = _add_run(sync_db, status="done", heartbeat_at=None)

    refresh_heartbeats(sync_db, [running.id, done.id], "worker-b")

    assert sync_db.get(EvalRun, running.id).heartbeat_at >= _now() - timedelta(seconds=5)
    assert sync_db.get(EvalRun, running.id).claimed_by == "worker-b"
    assert sync_db.get(EvalRun, done.id).heartbeat_at is None
