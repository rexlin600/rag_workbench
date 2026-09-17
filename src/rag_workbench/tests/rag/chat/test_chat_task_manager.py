"""graphrag_app QATaskManager 单元测试"""
import asyncio
import json
from unittest.mock import AsyncMock, patch

import fakeredis.aioredis
import pytest

from rag_workbench.rag.services.chat.chat_task_manager import (
    QATaskManager,
    QATaskStatus,
    TASK_TTL,
)


@pytest.fixture
def fake_redis():
    return fakeredis.aioredis.FakeRedis()


@pytest.fixture
def task_manager(fake_redis):
    with patch("rag_workbench.rag.services.chat.chat_task_manager.get_redis", return_value=fake_redis):
        yield QATaskManager()


class TestCreateTask:
    async def test_create_task_stores_turn_binding_metadata(self, task_manager):
        task_id = await task_manager.create_task(
            user_id=1,
            session_id=10,
            turn_id="turn-1",
            user_message_id=99,
            user_client_id="client-1",
            question="当前问题",
        )

        meta = await task_manager.get_task_meta(task_id)
        assert meta is not None
        assert meta["turn_id"] == "turn-1"
        assert meta["user_message_id"] == "99"
        assert meta["user_client_id"] == "client-1"
        assert meta["question"] == "当前问题"

    async def test_create_task_returns_uuid_string(self, task_manager):
        """create_task 返回 UUID 格式的任务 ID"""
        task_id = await task_manager.create_task(user_id=1, session_id=10)

        assert isinstance(task_id, str)
        assert len(task_id) == 36

    async def test_create_task_stores_meta_in_redis(self, task_manager, fake_redis):
        """create_task 将任务元数据写入 Redis"""
        task_id = await task_manager.create_task(user_id=1, session_id=10, status=QATaskStatus.PENDING)

        meta = await fake_redis.hgetall(f"qa:task:{task_id}")
        assert meta is not None
        status_val = meta.get(b"status") or meta.get("status")
        assert status_val in (b"pending", "pending")

    async def test_create_task_sets_ttl(self, task_manager, fake_redis):
        """create_task 为任务 key 设置 TTL"""
        task_id = await task_manager.create_task(user_id=1, session_id=10)

        ttl = await fake_redis.ttl(f"qa:task:{task_id}")
        assert ttl > 0
        assert ttl <= TASK_TTL

    async def test_create_task_with_queued_status(self, task_manager, fake_redis):
        """create_task 支持初始状态为 queued"""
        task_id = await task_manager.create_task(user_id=2, session_id=20, status=QATaskStatus.QUEUED)

        meta = await fake_redis.hgetall(f"qa:task:{task_id}")
        status_val = meta.get(b"status") or meta.get("status")
        assert status_val in (b"queued", "queued")


class TestSetStatus:
    async def test_set_status_updates_task_status(self, task_manager, fake_redis):
        """set_status 更新 Redis 中的任务状态字段"""
        task_id = await task_manager.create_task(user_id=1, session_id=1)

        await task_manager.set_status(task_id, QATaskStatus.GENERATING)

        meta = await fake_redis.hgetall(f"qa:task:{task_id}")
        status_val = meta.get(b"status") or meta.get("status")
        assert status_val in (b"generating", "generating")

    async def test_set_status_with_extra_fields(self, task_manager, fake_redis):
        """set_status 可写入额外字段"""
        task_id = await task_manager.create_task(user_id=1, session_id=1)

        await task_manager.set_status(task_id, QATaskStatus.DONE, error="none")

        meta = await fake_redis.hgetall(f"qa:task:{task_id}")
        error_val = meta.get(b"error") or meta.get("error")
        assert error_val in (b"none", "none")


class TestGetTaskMeta:
    async def test_get_task_meta_returns_dict_for_existing_task(self, task_manager):
        """get_task_meta 对存在的任务返回字典"""
        task_id = await task_manager.create_task(user_id=1, session_id=1)

        meta = await task_manager.get_task_meta(task_id)

        assert meta is not None
        assert isinstance(meta, dict)

    async def test_get_task_meta_returns_none_for_missing_task(self, task_manager):
        """get_task_meta 对不存在的任务返回 None"""
        meta = await task_manager.get_task_meta("nonexistent-task-id")

        assert meta is None


class TestIsTaskAlive:
    async def test_is_task_alive_returns_true_for_pending_task(self, task_manager):
        """is_task_alive 对 pending 状态任务返回 True"""
        from unittest.mock import AsyncMock as _AsyncMock
        task_manager.get_task_meta = _AsyncMock(return_value={"status": QATaskStatus.PENDING})

        alive = await task_manager.is_task_alive("any-task-id")

        assert alive is True

    async def test_is_task_alive_returns_false_for_done_task(self, task_manager):
        """is_task_alive 对 done 状态任务返回 False"""
        from unittest.mock import AsyncMock as _AsyncMock
        task_manager.get_task_meta = _AsyncMock(return_value={"status": QATaskStatus.DONE})

        alive = await task_manager.is_task_alive("any-task-id")

        assert alive is False

    async def test_is_task_alive_returns_false_for_error_task(self, task_manager):
        """is_task_alive 对 error 状态任务返回 False"""
        from unittest.mock import AsyncMock as _AsyncMock
        task_manager.get_task_meta = _AsyncMock(return_value={"status": QATaskStatus.ERROR})

        alive = await task_manager.is_task_alive("any-task-id")

        assert alive is False

    async def test_is_task_alive_returns_false_for_missing_task(self, task_manager):
        """is_task_alive 对不存在任务返回 False"""
        from unittest.mock import AsyncMock as _AsyncMock
        task_manager.get_task_meta = _AsyncMock(return_value=None)

        alive = await task_manager.is_task_alive("ghost-task-id")

        assert alive is False

    async def test_is_task_alive_returns_false_for_cancelled_task(self, task_manager):
        """is_task_alive 对 cancelled 状态任务返回 False"""
        from unittest.mock import AsyncMock as _AsyncMock
        task_manager.get_task_meta = _AsyncMock(return_value={"status": QATaskStatus.CANCELLED})

        alive = await task_manager.is_task_alive("cancelled-task-id")

        assert alive is False


class TestAppendChunkAndStream:
    async def test_append_chunk_stores_in_redis_list(self, task_manager, fake_redis):
        """append_chunk 将 chunk JSON 追加到 Redis list"""
        task_id = await task_manager.create_task(user_id=1, session_id=1)
        chunk_data = json.dumps({"type": "text", "content": "hello"})

        await task_manager.append_chunk(task_id, chunk_data)

        stored = await fake_redis.lrange(f"qa:task:{task_id}:chunks", 0, -1)
        assert len(stored) == 1
        parsed = json.loads(stored[0])
        assert parsed["content"] == "hello"

    async def test_stream_chunks_yields_all_chunks_then_terminates(self):
        """stream_chunks 读取所有 chunk 后在 DONE 状态终止（mock Redis）"""
        chunk_list = [
            json.dumps({"type": "text", "content": "part1"}),
            json.dumps({"type": "text", "content": "part2"}),
        ]

        mock_redis = AsyncMock()
        mock_redis.lrange = AsyncMock(side_effect=[
            chunk_list,
            [],
        ])
        mock_redis.hget = AsyncMock(return_value=QATaskStatus.DONE)

        with patch("rag_workbench.rag.services.chat.chat_task_manager.get_redis", return_value=mock_redis):
            manager = QATaskManager()
            collected = []
            async for idx, chunk_json in manager.stream_chunks("test-task", from_index=0):
                if idx >= 0:
                    decoded = chunk_json.decode() if isinstance(chunk_json, bytes) else chunk_json
                    collected.append(json.loads(decoded))

        assert len(collected) == 2
        assert collected[0]["content"] == "part1"
        assert collected[1]["content"] == "part2"

    async def test_stream_chunks_from_index_skips_already_read(self):
        """stream_chunks 指定 from_index 时跳过已读取的 chunk（mock Redis）"""
        chunk_list = [
            json.dumps({"seq": 1}),
            json.dumps({"seq": 2}),
        ]

        mock_redis = AsyncMock()
        mock_redis.lrange = AsyncMock(side_effect=[
            chunk_list,
            [],
        ])
        mock_redis.hget = AsyncMock(return_value=QATaskStatus.DONE)

        with patch("rag_workbench.rag.services.chat.chat_task_manager.get_redis", return_value=mock_redis):
            manager = QATaskManager()
            collected = []
            async for idx, chunk_json in manager.stream_chunks("test-task", from_index=1):
                if idx >= 0:
                    decoded = chunk_json.decode() if isinstance(chunk_json, bytes) else chunk_json
                    collected.append(json.loads(decoded))

        assert len(collected) == 2
        assert collected[0]["seq"] == 1
        assert collected[1]["seq"] == 2


class TestSessionActiveSlot:
    async def test_try_set_active_succeeds_when_no_active_task(self, task_manager, fake_redis):
        """try_set_active 无活跃任务时返回 True 并设置 active key"""
        success = await task_manager.try_set_active(session_id=100, task_id="task-abc")

        assert success is True
        stored = await fake_redis.get("qa:session:100:active")
        assert stored is not None

    async def test_try_set_active_fails_when_task_already_active(self, task_manager, fake_redis):
        """try_set_active 已有活跃任务时返回 False（NX 语义）"""
        await task_manager.try_set_active(session_id=100, task_id="task-first")
        success = await task_manager.try_set_active(session_id=100, task_id="task-second")

        assert success is False

    async def test_get_session_active_task_returns_task_id(self, task_manager, fake_redis):
        """get_session_active_task 返回当前活跃任务 ID"""
        await task_manager.try_set_active(session_id=200, task_id="task-xyz")

        result = await task_manager.get_session_active_task(200)

        assert result is not None
        result_str = result.decode() if isinstance(result, bytes) else result
        assert result_str == "task-xyz"

    async def test_clear_session_active_task_removes_key(self, task_manager, fake_redis):
        """clear_session_active_task 删除活跃槽位 key"""
        await task_manager.try_set_active(session_id=300, task_id="task-del")

        await task_manager.clear_session_active_task(300)

        result = await task_manager.get_session_active_task(300)
        assert result is None


class TestSessionQueue:
    async def test_set_session_queued_stores_data(self, task_manager, fake_redis):
        """set_session_queued 将队列数据序列化存入 Redis"""
        data = {"task_id": "queued-task-1", "question": "test"}

        await task_manager.set_session_queued(session_id=10, data=data)

        raw = await fake_redis.get("qa:session:10:queue")
        assert raw is not None
        parsed = json.loads(raw)
        assert parsed["task_id"] == "queued-task-1"

    async def test_set_session_queued_replaces_old_queued_task(self, task_manager, fake_redis):
        """set_session_queued 替换旧排队任务时清理旧任务 key"""
        old_task_id = "old-queued-task"
        await task_manager.create_task(user_id=1, session_id=10)
        await fake_redis.set(f"qa:task:{old_task_id}", "dummy")

        await task_manager.set_session_queued(10, {"task_id": old_task_id, "q": "old"})
        await task_manager.set_session_queued(10, {"task_id": "new-queued-task", "q": "new"})

        old_key_exists = await fake_redis.exists(f"qa:task:{old_task_id}")
        assert old_key_exists == 0

    async def test_get_session_queued_returns_data(self, task_manager):
        """get_session_queued 返回已存入的队列数据"""
        data = {"task_id": "q-task", "question": "hello"}
        await task_manager.set_session_queued(session_id=50, data=data)

        result = await task_manager.get_session_queued(50)

        assert result is not None
        assert result["task_id"] == "q-task"

    async def test_get_session_queued_returns_none_when_empty(self, task_manager):
        """get_session_queued 无排队任务时返回 None"""
        result = await task_manager.get_session_queued(session_id=9999)

        assert result is None

    async def test_clear_session_queued_removes_key(self, task_manager, fake_redis):
        """clear_session_queued 删除队列 key"""
        await task_manager.set_session_queued(60, {"task_id": "t1"})

        await task_manager.clear_session_queued(60)

        result = await task_manager.get_session_queued(60)
        assert result is None


class TestStreamChunksDrainOnTerminal:
    async def test_stream_chunks_drains_final_chunks_on_done(self):
        """stream_chunks 在 DONE 状态检测后排空最后写入的 chunk（drain 分支）"""
        initial_chunks = [json.dumps({"seq": 0})]
        final_drain_chunks = [json.dumps({"seq": 1}), json.dumps({"seq": 2})]

        lrange_calls = [0]

        async def _lrange(key, start, end):
            lrange_calls[0] += 1
            if lrange_calls[0] == 1:
                return initial_chunks
            if lrange_calls[0] == 2:
                return final_drain_chunks
            return []

        mock_redis = AsyncMock()
        mock_redis.lrange = AsyncMock(side_effect=_lrange)
        mock_redis.hget = AsyncMock(return_value=QATaskStatus.DONE)

        with patch("rag_workbench.rag.services.chat.chat_task_manager.get_redis", return_value=mock_redis):
            manager = QATaskManager()
            collected = []
            async for idx, chunk_json in manager.stream_chunks("drain-task", from_index=0):
                if idx >= 0:
                    decoded = chunk_json.decode() if isinstance(chunk_json, bytes) else chunk_json
                    collected.append(json.loads(decoded))

        assert len(collected) == 3
        assert collected[0]["seq"] == 0
        assert collected[1]["seq"] == 1
        assert collected[2]["seq"] == 2


class TestStreamChunksHeartbeat:
    async def test_stream_chunks_yields_heartbeat_at_interval(self):
        """stream_chunks 在等待时每 HEARTBEAT_EVERY ticks 产出一次 heartbeat"""
        from rag_workbench.rag.services.chat.chat_task_manager import HEARTBEAT_EVERY

        call_count = [0]

        async def _lrange(key, start, end):
            call_count[0] += 1
            if call_count[0] <= HEARTBEAT_EVERY:
                return []
            return []

        async def _hget(key, field):
            if call_count[0] > HEARTBEAT_EVERY:
                return QATaskStatus.DONE
            return QATaskStatus.GENERATING

        mock_redis = AsyncMock()
        mock_redis.lrange = AsyncMock(side_effect=_lrange)
        mock_redis.hget = AsyncMock(side_effect=_hget)

        heartbeats = []
        with patch("rag_workbench.rag.services.chat.chat_task_manager.get_redis", return_value=mock_redis):
            manager = QATaskManager()
            async for idx, chunk_json in manager.stream_chunks("hb-task", from_index=0):
                if idx == -1:
                    heartbeats.append(json.loads(chunk_json))

        assert len(heartbeats) >= 1
        assert heartbeats[0]["type"] == "heartbeat"


class TestClearSessionActiveTaskSafe:
    async def test_clears_on_first_attempt(self, task_manager, fake_redis):
        """clear_session_active_task_safe 第一次尝试成功时不重试"""
        await task_manager.try_set_active(session_id=500, task_id="task-safe")

        await task_manager.clear_session_active_task_safe(500)

        result = await task_manager.get_session_active_task(500)
        assert result is None

    async def test_retries_and_eventually_clears(self):
        """clear_session_active_task_safe Redis delete 首次失败时重试成功"""
        delete_calls = [0]

        async def _failing_delete(key):
            delete_calls[0] += 1
            if delete_calls[0] < 2:
                raise ConnectionError("Redis 短暂不可用")

        mock_redis = AsyncMock()
        mock_redis.delete = AsyncMock(side_effect=_failing_delete)

        with patch("rag_workbench.rag.services.chat.chat_task_manager.get_redis", return_value=mock_redis):
            manager = QATaskManager()
            with patch("asyncio.sleep", new_callable=AsyncMock):
                await manager.clear_session_active_task_safe(session_id=600)

        assert delete_calls[0] == 2

    async def test_logs_error_after_max_retries(self):
        """clear_session_active_task_safe 三次都失败时记录 error 日志"""
        async def _always_fail(key):
            raise ConnectionError("持续故障")

        mock_redis = AsyncMock()
        mock_redis.delete = AsyncMock(side_effect=_always_fail)

        with patch("rag_workbench.rag.services.chat.chat_task_manager.get_redis", return_value=mock_redis):
            manager = QATaskManager()
            with patch("asyncio.sleep", new_callable=AsyncMock):
                with patch("rag_workbench.rag.services.chat.chat_task_manager.logger") as mock_logger:
                    await manager.clear_session_active_task_safe(session_id=700)

        mock_logger.error.assert_called_once()


class TestSetSessionQueuedEdgeCases:
    async def test_set_session_queued_exception_during_cleanup_is_handled(self, task_manager, fake_redis):
        """set_session_queued 清理旧任务时 JSON 解析失败不抛出异常"""
        await fake_redis.set("qa:session:999:queue", b"invalid-json-bytes")

        await task_manager.set_session_queued(999, {"task_id": "new-task"})

        result = await task_manager.get_session_queued(999)
        assert result is not None
        assert result["task_id"] == "new-task"

    async def test_set_session_queued_same_task_id_not_deleted(self, task_manager, fake_redis):
        """set_session_queued 旧排队任务 ID 与新任务 ID 相同时不删除任务 key"""
        existing_task_id = "same-task-id"
        await task_manager.create_task(user_id=1, session_id=1)
        await fake_redis.set(f"qa:task:{existing_task_id}", "dummy")
        await task_manager.set_session_queued(888, {"task_id": existing_task_id, "q": "first"})

        await task_manager.set_session_queued(888, {"task_id": existing_task_id, "q": "same"})

        key_exists = await fake_redis.exists(f"qa:task:{existing_task_id}")
        assert key_exists == 1


class TestCreateBgTask:
    async def test_create_bg_task_returns_task(self):
        """create_bg_task 返回 asyncio.Task 对象"""
        from rag_workbench.rag.services.chat.chat_task_manager import create_bg_task

        async def _dummy():
            pass

        task = create_bg_task(_dummy(), name="test-bg")
        assert isinstance(task, asyncio.Task)
        await task

    async def test_create_bg_task_logs_exception(self):
        """create_bg_task done_callback 对未处理异常记录 error 日志"""
        from rag_workbench.rag.services.chat.chat_task_manager import create_bg_task

        async def _failing():
            raise ValueError("bg 任务错误")

        with patch("rag_workbench.rag.services.chat.chat_task_manager.logger") as mock_logger:
            task = create_bg_task(_failing(), name="fail-task")
            try:
                await task
            except Exception:
                pass
            await asyncio.sleep(0)

        mock_logger.error.assert_called_once()


class TestUserGeneratingIndex:
    async def test_refresh_adds_session_when_active(self, task_manager, fake_redis):
        await task_manager.try_set_active(10, "task-a")
        await task_manager.refresh_user_generating(1, 10)

        members = await fake_redis.smembers("qa:user:1:generating")
        decoded = {m.decode() if isinstance(m, bytes) else str(m) for m in members}
        assert "10" in decoded

    async def test_refresh_removes_session_when_idle(self, task_manager, fake_redis):
        await fake_redis.sadd("qa:user:1:generating", "10")
        await task_manager.refresh_user_generating(1, 10)

        members = await fake_redis.smembers("qa:user:1:generating")
        assert len(members) == 0

    async def test_list_user_active_tasks_returns_generating_session(self, task_manager):
        task_id = await task_manager.create_task(1, 10, QATaskStatus.GENERATING)
        await task_manager.try_set_active(10, task_id)
        await task_manager.refresh_user_generating(1, 10)

        items = await task_manager.list_user_active_tasks(1)

        assert len(items) == 1
        assert items[0]["session_id"] == 10
        assert items[0]["task_id"] == task_id
        assert items[0]["status"] == QATaskStatus.GENERATING


class TestOrphanReclaim:
    async def test_reclaim_session_slots_cancels_active_and_queue(self, task_manager, fake_redis):
        """reclaim_session_slots 取消 active + queue 并清槽（行为 B，不拉起排队）"""
        active_id = await task_manager.create_task(1, 10, QATaskStatus.GENERATING)
        queued_id = await task_manager.create_task(1, 10, QATaskStatus.QUEUED)
        await task_manager.try_set_active(10, active_id)
        await task_manager.set_session_queued(
            10, {"task_id": queued_id, "user_id": 1, "session_id": 10},
        )
        await task_manager.refresh_user_generating(1, 10)

        n = await task_manager.reclaim_session_slots(10, reason="process_restart")

        assert n == 2
        assert await task_manager.get_session_active_task(10) is None
        assert await task_manager.get_session_queued(10) is None
        assert (await task_manager.get_task_meta(active_id))["status"] == QATaskStatus.CANCELLED
        assert (await task_manager.get_task_meta(queued_id))["status"] == QATaskStatus.CANCELLED
        members = await fake_redis.smembers("qa:user:1:generating")
        assert len(members) == 0

    async def test_reclaim_stale_session_skips_live_runner(self, task_manager):
        """有本地 runner 时不回收"""
        from rag_workbench.rag.services.chat.chat_task_manager import create_bg_task

        started = asyncio.Event()

        async def _hang():
            started.set()
            await asyncio.sleep(30)

        task_id = await task_manager.create_task(1, 10, QATaskStatus.GENERATING)
        await task_manager.try_set_active(10, task_id)
        bg = create_bg_task(_hang(), name="live", qa_task_id=task_id)
        await started.wait()

        reclaimed = await task_manager.reclaim_stale_session_if_needed(10)

        assert reclaimed is False
        active = await task_manager.get_session_active_task(10)
        assert (active.decode() if isinstance(active, bytes) else active) == task_id
        bg.cancel()
        try:
            await bg
        except asyncio.CancelledError:
            pass

    async def test_reclaim_stale_session_clears_orphan_active(self, task_manager):
        """无 runner 的 active 锁视为僵死并回收"""
        task_id = await task_manager.create_task(1, 10, QATaskStatus.GENERATING)
        await task_manager.try_set_active(10, task_id)

        reclaimed = await task_manager.reclaim_stale_session_if_needed(10)

        assert reclaimed is True
        assert await task_manager.get_session_active_task(10) is None
        assert (await task_manager.get_task_meta(task_id))["status"] == QATaskStatus.CANCELLED

    async def test_reclaim_orphaned_tasks_scans_redis_slots(self, task_manager):
        """启动回收扫描 active/queue 并全部取消"""
        a1 = await task_manager.create_task(1, 11, QATaskStatus.GENERATING)
        q1 = await task_manager.create_task(1, 11, QATaskStatus.QUEUED)
        a2 = await task_manager.create_task(2, 22, QATaskStatus.GENERATING)
        await task_manager.try_set_active(11, a1)
        await task_manager.set_session_queued(11, {"task_id": q1, "user_id": 1})
        await task_manager.try_set_active(22, a2)
        await task_manager.refresh_user_generating(1, 11)
        await task_manager.refresh_user_generating(2, 22)

        n = await task_manager.reclaim_orphaned_tasks()

        assert n == 3
        assert await task_manager.get_session_active_task(11) is None
        assert await task_manager.get_session_active_task(22) is None
        assert await task_manager.get_session_queued(11) is None
        for tid in (a1, q1, a2):
            assert (await task_manager.get_task_meta(tid))["status"] == QATaskStatus.CANCELLED


class TestRequestCancel:
    async def test_cancel_missing_task_raises_key_error(self, task_manager):
        with pytest.raises(KeyError):
            await task_manager.request_cancel("missing", 1)

    async def test_cancel_other_users_task_raises_permission_error(self, task_manager):
        task_id = await task_manager.create_task(1, 10)
        with pytest.raises(PermissionError):
            await task_manager.request_cancel(task_id, 2)

    async def test_cancel_done_task_is_idempotent(self, task_manager):
        task_id = await task_manager.create_task(1, 10, QATaskStatus.DONE)
        status = await task_manager.request_cancel(task_id, 1)
        assert status == QATaskStatus.DONE

    async def test_cancel_queued_task_marks_cancelled_and_clears_queue(self, task_manager):
        task_id = await task_manager.create_task(1, 10, QATaskStatus.QUEUED)
        await task_manager.set_session_queued(10, {"task_id": task_id})
        await task_manager.refresh_user_generating(1, 10)

        status = await task_manager.request_cancel(task_id, 1)

        assert status == QATaskStatus.CANCELLED
        meta = await task_manager.get_task_meta(task_id)
        status_val = meta.get("status") or meta.get(b"status")
        if isinstance(status_val, bytes):
            status_val = status_val.decode()
        assert status_val == QATaskStatus.CANCELLED
        assert await task_manager.get_session_queued(10) is None

    async def test_cancel_running_asyncio_task(self, task_manager):
        from rag_workbench.rag.services.chat.chat_task_manager import create_bg_task

        started = asyncio.Event()

        async def _hang():
            started.set()
            await asyncio.sleep(30)

        task_id = await task_manager.create_task(1, 10, QATaskStatus.GENERATING)
        bg = create_bg_task(_hang(), name="cancel-me", qa_task_id=task_id)
        await started.wait()

        status = await task_manager.request_cancel(task_id, 1)
        assert status == QATaskStatus.CANCELLED
        try:
            await asyncio.wait_for(asyncio.shield(bg), timeout=1)
        except (asyncio.CancelledError, asyncio.TimeoutError):
            pass
        await asyncio.sleep(0)
        assert bg.cancelled() or bg.done()
