import time

from rag_workbench.studio.services.pipeline.pipeline_job_manager import (
    PipelineJob,
    PipelineJobManager,
)


def _idle_manager(tmp_path) -> PipelineJobManager:
    manager = PipelineJobManager(job_dir=tmp_path, max_workers=1)
    manager._executor.shutdown(wait=False)
    return manager


def _put(manager: PipelineJobManager, job_type="chunk") -> PipelineJob:
    job = PipelineJob(id="job-1", job_type=job_type, label="demo", params={})
    manager._jobs[job.id] = job
    return job


def test_publish_progress_does_not_cancel_job(tmp_path):
    manager = _idle_manager(tmp_path)
    job = _put(manager)
    manager.publish(job.id, {"type": "progress", "value": 40, "message": "切块中"})
    events = manager.wait_events(job.id, 0, timeout=0.1)
    assert any(item.get("type") == "progress" for item in events)
    fetched = manager.get(job.id)
    assert fetched is not None
    assert fetched.progress["value"] == 40
    assert fetched.status == "queued"


def test_done_event_marks_terminal(tmp_path):
    manager = _idle_manager(tmp_path)
    job = _put(manager, "store")
    manager.publish(job.id, {"type": "done", "stored_count": 3, "total_count": 3})
    fetched = manager.get(job.id)
    assert fetched.status == "done"
    assert fetched.result["stored_count"] == 3


def test_orphan_running_job_marked_error(tmp_path):
    path = tmp_path / "dead.json"
    path.write_text(
        '{"id":"dead","job_type":"load","label":"f","params":{},"status":"running","progress":{},"events":[]}',
        encoding="utf-8",
    )
    manager = PipelineJobManager(job_dir=tmp_path, max_workers=1)
    manager._executor.shutdown(wait=False)
    job = manager.get("dead")
    assert job is not None
    assert job.status == "error"
    assert "服务重启" in (job.error or "")


def test_wait_events_does_not_cancel_running_job(tmp_path):
    manager = _idle_manager(tmp_path)
    job = _put(manager)
    job.status = "running"
    events = manager.wait_events(job.id, 0, timeout=0.05)
    assert events == []
    fetched = manager.get(job.id)
    assert fetched is not None
    assert fetched.status == "running"
    assert fetched.error is None


def test_wait_events_returns_new_items(tmp_path):
    manager = _idle_manager(tmp_path)
    job = _put(manager, "embed")
    manager.publish(job.id, {"type": "started", "total": 10})
    first = manager.wait_events(job.id, 0, timeout=0.05)
    assert first
    later = manager.wait_events(job.id, len(first), timeout=0.05)
    assert later == []
    manager.publish(job.id, {"type": "progress", "current": 2, "total": 10})
    time.sleep(0.02)
    later = manager.wait_events(job.id, len(first), timeout=0.2)
    assert later and later[0]["type"] == "progress"


def test_wait_events_survives_event_buffer_trim(tmp_path):
    """事件超过 MAX_EVENTS 被截断后，落后的消费方仍能继续拿到新事件。

    回归用例：写入 14342 个向量（batch_size=10）会产生 1400+ 个批次事件，
    旧的位置下标语义在截断后 SSE 永久停滞在前端（如 4000/14342）。
    """
    manager = _idle_manager(tmp_path)
    job = _put(manager, "store")
    for i in range(410):  # 超过 MAX_EVENTS=400，触发截断
        manager.publish(job.id, {"type": "batch", "batch_index": i + 1})
    first = manager.wait_events(job.id, 0, timeout=0.1)
    assert first and first[-1]["seq"] == 410
    assert first[0]["seq"] == 11  # 最早的 10 条已被截断丢弃，消费方跳过

    for i in range(10):
        manager.publish(job.id, {"type": "batch", "batch_index": 411 + i})

    # 旧的位置下标语义下 events[410:] 恒为空 → 流停滞；seq 语义下应拿到新事件
    rest = manager.wait_events(job.id, 410, timeout=0.2)
    assert rest, "截断后消费方必须还能拿到新事件"
    assert rest[0]["seq"] == 411
    assert rest[-1]["seq"] == 420
