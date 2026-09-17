"""Redis-backed QA task lifecycle manager.

Design:
- Each submitted question becomes a task (UUID).
- Chunks are appended to a Redis list; clients read/replay via polling.
- One active + one queued slot per session; queue is replaced on overflow.
- On task completion the background runner automatically starts any queued task.
"""
import asyncio
import json
import logging
import uuid
from datetime import datetime, timezone
from typing import AsyncGenerator, Optional

from rag_workbench.utils.app_context_util import get_redis

logger = logging.getLogger(__name__)

TASK_TTL = 7200       # 2 hours – keeps buffers for reconnect windows
QUEUE_TTL = 600       # 10 min  – queued requests expire if never started
POLL_INTERVAL = 0.05  # 50 ms   – polling granularity for stream_chunks
HEARTBEAT_EVERY = 100 # ticks -> 100 * 50 ms = 5 s heartbeat while queued/generating


class QATaskStatus:
    PENDING = "pending"
    QUEUED = "queued"
    GENERATING = "generating"
    DONE = "done"
    ERROR = "error"
    CANCELLED = "cancelled"


TERMINAL_STATUSES = frozenset({
    QATaskStatus.DONE,
    QATaskStatus.ERROR,
    QATaskStatus.CANCELLED,
})

_RUNNING_TASKS: dict[str, asyncio.Task] = {}


def _as_str(value: object) -> str:
    if value is None:
        return ""
    if isinstance(value, bytes):
        return value.decode()
    return str(value)


class QATaskManager:
    """Manages QA task lifecycle backed by Redis."""

    # ── Key helpers ──────────────────────────────────────────────────────────

    @staticmethod
    def _task_key(task_id: str) -> str:
        return f"qa:task:{task_id}"

    @staticmethod
    def _chunks_key(task_id: str) -> str:
        return f"qa:task:{task_id}:chunks"

    @staticmethod
    def _session_active_key(session_id: int) -> str:
        return f"qa:session:{session_id}:active"

    @staticmethod
    def _session_queue_key(session_id: int) -> str:
        return f"qa:session:{session_id}:queue"

    @staticmethod
    def _user_generating_key(user_id: int) -> str:
        return f"qa:user:{user_id}:generating"

    @staticmethod
    def _queue_hset_fields(pipe, key: str, mapping: dict[str, str]) -> None:
        """Enqueue single-field HSET commands for compatibility with older Redis servers."""
        for field, value in mapping.items():
            pipe.hset(key, field, value)

    # ── Task lifecycle ────────────────────────────────────────────────────────

    async def create_task(
        self,
        user_id: int,
        session_id: Optional[int],
        status: str = QATaskStatus.PENDING,
        *,
        task_id: Optional[str] = None,
        turn_id: Optional[str] = None,
        user_message_id: Optional[int] = None,
        user_client_id: Optional[str] = None,
        question: Optional[str] = None,
    ) -> str:
        r = get_redis()
        task_id = task_id or str(uuid.uuid4())
        task_key = self._task_key(task_id)
        meta = {
            "status": status,
            "user_id": str(user_id),
            "session_id": str(session_id) if session_id is not None else "",
            "turn_id": turn_id or "",
            "user_message_id": str(user_message_id) if user_message_id is not None else "",
            "user_client_id": user_client_id or "",
            "question": question or "",
            "created_at": datetime.now(timezone.utc).isoformat(),
        }
        pipe = r.pipeline()
        self._queue_hset_fields(pipe, task_key, meta)
        pipe.expire(task_key, TASK_TTL)
        await pipe.execute()
        logger.debug("[问答任务] 已创建 任务ID=%s 状态=%s", task_id, status)
        return task_id

    async def delete_task(self, task_id: str) -> None:
        r = get_redis()
        pipe = r.pipeline()
        pipe.delete(self._task_key(task_id))
        pipe.delete(self._chunks_key(task_id))
        await pipe.execute()

    async def set_status(self, task_id: str, status: str, **extra) -> None:
        r = get_redis()
        task_key = self._task_key(task_id)
        updates: dict = {"status": status}
        for k, v in extra.items():
            updates[k] = str(v) if v is not None else ""
        pipe = r.pipeline()
        self._queue_hset_fields(pipe, task_key, updates)
        await pipe.execute()

    async def get_task_meta(self, task_id: str) -> Optional[dict]:
        r = get_redis()
        data = await r.hgetall(self._task_key(task_id))
        if not data:
            return None
        return {_as_str(k): _as_str(v) for k, v in data.items()}

    async def is_task_alive(self, task_id: str) -> bool:
        """True if task exists and is not yet in a terminal state."""
        meta = await self.get_task_meta(task_id)
        if not meta:
            return False
        return _as_str(meta.get("status")) not in TERMINAL_STATUSES

    # ── Chunk buffer ──────────────────────────────────────────────────────────

    async def append_chunk(self, task_id: str, chunk_json: str) -> None:
        r = get_redis()
        pipe = r.pipeline()
        pipe.rpush(self._chunks_key(task_id), chunk_json)
        pipe.expire(self._chunks_key(task_id), TASK_TTL)
        await pipe.execute()

    async def stream_chunks(
        self,
        task_id: str,
        from_index: int = 0,
    ) -> AsyncGenerator[tuple[int, str], None]:
        """
        Yield (chunk_index, chunk_json) until the task reaches a terminal state.

        Heartbeat entries (index = -1) are yielded every ~5 s while the task is
        in QUEUED or GENERATING state so the SSE connection stays alive.
        Callers should emit these as SSE comments / keep-alive, not as data.
        """
        r = get_redis()
        current = from_index
        ticks = 0

        while True:
            new_chunks = await r.lrange(self._chunks_key(task_id), current, -1)
            for chunk_json in new_chunks:
                yield current, chunk_json
                current += 1
            ticks += 1

            raw_status = await r.hget(self._task_key(task_id), "status")
            if raw_status is None or _as_str(raw_status) in TERMINAL_STATUSES:
                # Drain any last writes that raced with the status update
                final = await r.lrange(self._chunks_key(task_id), current, -1)
                for chunk_json in final:
                    yield current, chunk_json
                    current += 1
                return

            # Keep-alive heartbeat while waiting / generating
            if ticks % HEARTBEAT_EVERY == 0:
                heartbeat = json.dumps({"type": "heartbeat", "status": _as_str(raw_status)})
                yield -1, heartbeat

            await asyncio.sleep(POLL_INTERVAL)

    # ── Session-level concurrency control ────────────────────────────────────

    async def try_set_active(self, session_id: int, task_id: str) -> bool:
        """Atomically set active task only when no task is currently active.
        Returns True on success (this task is now active)."""
        r = get_redis()
        result = await r.set(
            self._session_active_key(session_id),
            task_id,
            nx=True,     # SET if Not eXists -- atomic
            ex=TASK_TTL, # TTL prevents permanent lock when process is killed
        )
        return bool(result)

    async def get_session_active_task(self, session_id: int) -> Optional[str]:
        return await get_redis().get(self._session_active_key(session_id))

    async def clear_session_active_task_safe(self, session_id: int) -> None:
        """Delete active-slot key with exponential-backoff retry (max 3 attempts).
        Failure here is equivalent to a session deadlock, so we retry aggressively.
        """
        key = self._session_active_key(session_id)
        delay = 0.2
        for attempt in range(3):
            try:
                await get_redis().delete(key)
                return
            except Exception as exc:
                logger.warning(
                    "[问答任务] 清理活跃槽位失败 第%d次尝试 错误=%s",
                    attempt + 1, exc,
                )
                if attempt < 2:
                    await asyncio.sleep(delay)
                    delay *= 2
        logger.error(
            "[问答任务] 清理活跃槽位失败 会话ID=%s 已达最大重试次数", session_id
        )

    async def clear_session_active_task(self, session_id: int) -> None:
        await get_redis().delete(self._session_active_key(session_id))

    async def get_session_queued(self, session_id: int) -> Optional[dict]:
        raw = await get_redis().get(self._session_queue_key(session_id))
        return json.loads(raw) if raw else None

    async def set_session_queued(self, session_id: int, data: dict) -> None:
        r = get_redis()
        old_raw = await r.get(self._session_queue_key(session_id))
        if old_raw:
            try:
                old_data = json.loads(old_raw)
                old_tid = old_data.get("task_id")
                if old_tid and old_tid != data.get("task_id"):
                    pipe = r.pipeline()
                    pipe.delete(self._task_key(old_tid))
                    pipe.delete(self._chunks_key(old_tid))
                    await pipe.execute()
                    logger.debug("[问答任务] 已清理被替换的排队任务 任务ID=%s", old_tid)
            except Exception as exc:
                logger.warning("[问答任务] 清理旧排队任务失败 错误=%s", exc)
        await r.set(
            self._session_queue_key(session_id),
            json.dumps(data),
            ex=QUEUE_TTL,
        )

    async def clear_session_queued(self, session_id: int) -> None:
        await get_redis().delete(self._session_queue_key(session_id))

    # ── User-level generating index ───────────────────────────────────────────

    async def refresh_user_generating(self, user_id: int, session_id: int) -> None:
        """Keep qa:user:{uid}:generating in sync with this session's active/queue slots."""
        active = await self.get_session_active_task(session_id)
        queued = await self.get_session_queued(session_id)
        r = get_redis()
        key = self._user_generating_key(user_id)
        if active or queued:
            pipe = r.pipeline()
            pipe.sadd(key, str(session_id))
            pipe.expire(key, TASK_TTL)
            await pipe.execute()
        else:
            await r.srem(key, str(session_id))

    async def list_user_active_tasks(self, user_id: int) -> list[dict]:
        r = get_redis()
        key = self._user_generating_key(user_id)
        raw_ids = await r.smembers(key)
        items: list[dict] = []
        stale: list[str] = []
        for sid_raw in raw_ids:
            sid = int(_as_str(sid_raw))
            active_id = await self.get_session_active_task(sid)
            queued = await self.get_session_queued(sid)
            if active_id:
                tid = _as_str(active_id)
                meta = await self.get_task_meta(tid)
                if meta and _as_str(meta.get("user_id")) != str(user_id):
                    stale.append(str(sid))
                    continue
                status = _as_str((meta or {}).get("status")) or QATaskStatus.GENERATING
                if status in TERMINAL_STATUSES:
                    stale.append(str(sid))
                    continue
                items.append({
                    "session_id": sid,
                    "task_id": tid,
                    "status": status,
                    "turn_id": (meta or {}).get("turn_id") or None,
                    "user_message_id": int(meta["user_message_id"])
                    if (meta or {}).get("user_message_id") else None,
                    "user_client_id": (meta or {}).get("user_client_id") or None,
                    "question": (meta or {}).get("question") or None,
                })
            elif queued and queued.get("task_id"):
                items.append({
                    "session_id": sid,
                    "task_id": queued["task_id"],
                    "status": QATaskStatus.QUEUED,
                    "turn_id": queued.get("turn_id"),
                    "user_message_id": queued.get("user_message_id"),
                    "user_client_id": queued.get("user_client_id"),
                    "question": queued.get("question"),
                })
            else:
                stale.append(str(sid))
        if stale:
            await r.srem(key, *stale)
        return items

    async def _mark_task_cancelled(self, task_id: str, *, reason: str = "") -> bool:
        """Mark a non-terminal task as cancelled and append a cancelled chunk.

        Returns True if the status was updated.
        """
        meta = await self.get_task_meta(task_id)
        if not meta:
            return False
        if _as_str(meta.get("status")) in TERMINAL_STATUSES:
            return False
        extra = {"error": reason} if reason else {}
        await self.set_status(task_id, QATaskStatus.CANCELLED, **extra)
        chunk: dict = {
            "type": "cancelled",
            "task_id": task_id,
            "turn_id": meta.get("turn_id") or None,
        }
        if reason:
            chunk["reason"] = reason
        await self.append_chunk(task_id, json.dumps(chunk))
        return True

    async def reclaim_session_slots(
        self,
        session_id: int,
        *,
        reason: str = "orphan_reclaim",
    ) -> int:
        """Cancel active + queued tasks for a session and clear Redis slots.

        Does not start any queued work (behavior B). Returns cancelled task count.
        """
        cancelled = 0
        user_ids: set[int] = set()

        active_id = await self.get_session_active_task(session_id)
        if active_id:
            tid = _as_str(active_id)
            meta = await self.get_task_meta(tid)
            if meta and meta.get("user_id"):
                try:
                    user_ids.add(int(_as_str(meta["user_id"])))
                except ValueError:
                    pass
            if await self._mark_task_cancelled(tid, reason=reason):
                cancelled += 1
            await self.clear_session_active_task(session_id)

        queued = await self.get_session_queued(session_id)
        if queued:
            if queued.get("user_id") is not None:
                try:
                    user_ids.add(int(queued["user_id"]))
                except (TypeError, ValueError):
                    pass
            qtid = queued.get("task_id")
            if qtid:
                meta = await self.get_task_meta(str(qtid))
                if meta and meta.get("user_id"):
                    try:
                        user_ids.add(int(_as_str(meta["user_id"])))
                    except ValueError:
                        pass
                if await self._mark_task_cancelled(str(qtid), reason=reason):
                    cancelled += 1
            await self.clear_session_queued(session_id)

        for uid in user_ids:
            await self.refresh_user_generating(uid, session_id)
        return cancelled

    async def reclaim_stale_session_if_needed(self, session_id: int) -> bool:
        """If the session active slot has no live local runner, reclaim slots.

        Returns True when a reclaim ran. Safe under the single-process model
        where generation is always bound to ``_RUNNING_TASKS``.
        """
        active_id = await self.get_session_active_task(session_id)
        if not active_id:
            return False
        tid = _as_str(active_id)
        running = _RUNNING_TASKS.get(tid)
        if running is not None and not running.done():
            return False
        logger.warning(
            "[问答任务] 回收僵死会话槽 会话ID=%s 任务ID=%s",
            session_id, tid,
        )
        await self.reclaim_session_slots(session_id, reason="stale_active_no_runner")
        return True

    @staticmethod
    def _parse_session_id_from_slot_key(key: str, suffix: str) -> Optional[int]:
        # qa:session:{session_id}:active|queue
        parts = key.split(":")
        if (
            len(parts) == 4
            and parts[0] == "qa"
            and parts[1] == "session"
            and parts[3] == suffix
        ):
            try:
                return int(parts[2])
            except ValueError:
                return None
        return None

    async def reclaim_orphaned_tasks(self) -> int:
        """Startup reclaim: cancel all Redis active/queued QA slots (no runners).

        Behavior B: do not auto-start queued tasks. Returns cancelled task count.
        """
        r = get_redis()
        session_ids: set[int] = set()

        async for raw_key in r.scan_iter(match="qa:session:*:active", count=100):
            sid = self._parse_session_id_from_slot_key(_as_str(raw_key), "active")
            if sid is not None:
                session_ids.add(sid)

        async for raw_key in r.scan_iter(match="qa:session:*:queue", count=100):
            sid = self._parse_session_id_from_slot_key(_as_str(raw_key), "queue")
            if sid is not None:
                session_ids.add(sid)

        async for raw_key in r.scan_iter(match="qa:user:*:generating", count=100):
            members = await r.smembers(raw_key)
            for member in members:
                try:
                    session_ids.add(int(_as_str(member)))
                except ValueError:
                    continue

        total = 0
        for sid in session_ids:
            total += await self.reclaim_session_slots(sid, reason="process_restart")
        if total:
            logger.info("[问答任务] 启动回收孤儿任务 已取消=%d 会话数=%d", total, len(session_ids))
        return total

    async def request_cancel(self, task_id: str, user_id: int) -> str:
        """Cancel a task. Returns the resulting status.

        Raises KeyError if missing, PermissionError if not owned.
        Terminal tasks are a no-op (idempotent).
        Running tasks are cancelled via asyncio; the runner persists partial output.
        Queued / orphan tasks are marked cancelled here.
        """
        meta = await self.get_task_meta(task_id)
        if not meta:
            raise KeyError(task_id)
        if _as_str(meta.get("user_id")) != str(user_id):
            raise PermissionError()
        status = _as_str(meta.get("status"))
        if status in TERMINAL_STATUSES:
            return status

        running = _RUNNING_TASKS.get(task_id)
        if running is not None and not running.done():
            running.cancel()
            return QATaskStatus.CANCELLED

        await self._mark_task_cancelled(task_id)
        session_raw = meta.get("session_id")
        if session_raw:
            sid = int(_as_str(session_raw))
            queued = await self.get_session_queued(sid)
            if queued and queued.get("task_id") == task_id:
                await self.clear_session_queued(sid)
            active = await self.get_session_active_task(sid)
            if active and _as_str(active) == task_id:
                await self.clear_session_active_task(sid)
            await self.refresh_user_generating(user_id, sid)
        return QATaskStatus.CANCELLED


def get_running_qa_task(task_id: str) -> Optional[asyncio.Task]:
    return _RUNNING_TASKS.get(task_id)


def create_bg_task(coro, name: str = "qa_bg", qa_task_id: Optional[str] = None) -> asyncio.Task:
    """Wrap asyncio.create_task with a done-callback that logs unhandled exceptions.

    显式复制当前 contextvars 上下文（含 request_id_var），确保后台任务的日志
    携带与发起请求相同的 trace_id，而不是默认的 '-'。
    asyncio.create_task 的 context 参数在 Python 3.7+ 可用。
    """
    import contextvars
    ctx = contextvars.copy_context()
    task = asyncio.create_task(coro, name=name, context=ctx)
    if qa_task_id:
        _RUNNING_TASKS[qa_task_id] = task

    def _on_done(t: asyncio.Task) -> None:
        if qa_task_id:
            _RUNNING_TASKS.pop(qa_task_id, None)
        if not t.cancelled():
            exc = t.exception()
            if exc:
                logger.error(
                    "[问答任务] 后台任务出现未处理异常 任务名=%s 错误=%s",
                    t.get_name(), exc, exc_info=exc,
                )

    task.add_done_callback(_on_done)
    return task
