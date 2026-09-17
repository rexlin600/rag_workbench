"""
对话历史 Service
"""

import asyncio
import re
from typing import Any, Dict, List, Optional, Tuple
from uuid import UUID

from fastapi.encoders import jsonable_encoder
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from rag_workbench.rag.models.chat_session import ChatSession
from rag_workbench.rag.models.message import Message
from rag_workbench.rag.models.message_retrieval_detail import MessageRetrievalDetail
from rag_workbench.rag.services.configuration.qa_config_resolver import QAConfigResolver
from rag_workbench.rag.services.memory.memory_summary_service import generate_summary
from rag_workbench.services.base_service import BaseService


class ChatService(BaseService):
    DEFAULT_TITLE = "新对话"
    LEGACY_DEFAULT_TITLES = {
        DEFAULT_TITLE,
        "新对话?",
    }

    def __init__(self, session: AsyncSession):
        super().__init__(session)

    @staticmethod
    def _normalize_message_json_fields(message: Dict[str, Any]) -> Dict[str, Any]:
        normalized = dict(message or {})
        if "retrieval_refs" in normalized:
            normalized["retrieval_refs"] = jsonable_encoder(normalized["retrieval_refs"])
        if "statistics_data" in normalized:
            normalized["statistics_data"] = jsonable_encoder(normalized["statistics_data"])
        if normalized.get("turn_id") and not isinstance(normalized["turn_id"], UUID):
            normalized["turn_id"] = UUID(str(normalized["turn_id"]))
        return normalized

    @staticmethod
    def _validate_deduplicated_identity(existing: Message, incoming: Dict[str, Any]) -> None:
        """防止 client_message_id 重试把另一个 turn 错认成本次消息。"""
        incoming_turn_id = incoming.get("turn_id")
        if incoming_turn_id is None:
            return
        existing_turn_id = getattr(existing, "turn_id", None)
        if existing_turn_id is None or str(existing_turn_id) != str(incoming_turn_id):
            raise ValueError(
                "client_message_id 已属于其他 turn_id，拒绝跨轮次复用"
            )

    async def _append_message_pair_impl(
        self,
        user_id: int,
        session_id: int,
        user_msg: Dict[str, Any],
        assistant_msg: Dict[str, Any],
    ) -> bool:
        user_msg = self._normalize_message_json_fields(user_msg)
        assistant_msg = self._normalize_message_json_fields(assistant_msg)
        stmt = select(ChatSession).where(ChatSession.id == session_id, ChatSession.user_id == user_id)
        session = (await self.session.execute(stmt)).scalar_one_or_none()
        if not session:
            return False
        user_message = None
        assistant_message = None

        user_client_id = user_msg.get("client_message_id")
        if user_client_id:
            exists_stmt = select(Message).where(
                Message.session_id == session_id,
                Message.client_message_id == user_client_id,
            )
            user_message = (await self.session.execute(exists_stmt)).scalar_one_or_none()
            if user_message:
                self._validate_deduplicated_identity(user_message, user_msg)

        if not user_message:
            user_message = Message(session_id=session_id, **user_msg)
            self.session.add(user_message)
            await self.session.flush()

        if (
            assistant_msg.get("turn_id")
            and assistant_msg.get("reply_to_message_id") is None
            and user_message.id is not None
        ):
            assistant_msg["reply_to_message_id"] = user_message.id

        assistant_client_id = assistant_msg.get("client_message_id")
        if assistant_client_id:
            exists_stmt = select(Message).where(
                Message.session_id == session_id,
                Message.client_message_id == assistant_client_id,
            )
            assistant_message = (await self.session.execute(exists_stmt)).scalar_one_or_none()
            if assistant_message:
                self._validate_deduplicated_identity(assistant_message, assistant_msg)

        if not assistant_message:
            assistant_message = Message(session_id=session_id, **assistant_msg)
            self.session.add(assistant_message)
            await self.session.flush()

        if not session.title or session.title in self.LEGACY_DEFAULT_TITLES:
            question = (user_msg.get("content") or "").strip()
            if question:
                session.title = self._build_auto_title(question)
                metadata = dict(session.metadata_json or {})
                metadata["title_source"] = "auto_generated"
                session.metadata_json = metadata

        await self.session.execute(
            update(ChatSession)
            .where(ChatSession.id == session_id)
            .values(updated_at=func.current_timestamp())
        )

        if assistant_message and assistant_message.id:
            self._persist_retrieval_details(assistant_message.id, assistant_msg)

        await self.session.commit()

        if assistant_message and assistant_message.id:
            self.logger.debug(
                "[Chat] 消息写入 | session_id=%d | tokens=%d",
                session_id,
                assistant_msg.get("total_tokens") or 0,
            )
            asyncio.create_task(self._maybe_update_summary(user_id, session_id))
            asyncio.create_task(self._run_memory_extraction(user_id, session_id))
        return True

    async def _append_message_impl(
        self,
        user_id: int,
        session_id: int,
        message: Dict[str, Any],
    ) -> Optional[Message]:
        message = self._normalize_message_json_fields(message)
        stmt = select(ChatSession).where(ChatSession.id == session_id, ChatSession.user_id == user_id)
        session = (await self.session.execute(stmt)).scalar_one_or_none()
        if not session:
            return None

        client_id = message.get("client_message_id")
        if client_id:
            exists_stmt = select(Message).where(
                Message.session_id == session_id,
                Message.client_message_id == client_id,
            )
            existing = (await self.session.execute(exists_stmt)).scalar_one_or_none()
            if existing:
                self._validate_deduplicated_identity(existing, message)
                return existing

        new_message = Message(session_id=session_id, **message)
        self.session.add(new_message)
        await self.session.flush()

        if (message.get("role") or "").lower() == "user":
            if not session.title or session.title in self.LEGACY_DEFAULT_TITLES:
                question = (message.get("content") or "").strip()
                if question:
                    session.title = self._build_auto_title(question)
                    metadata = dict(session.metadata_json or {})
                    metadata["title_source"] = "auto_generated"
                    session.metadata_json = metadata

        await self.session.execute(
            update(ChatSession)
            .where(ChatSession.id == session_id)
            .values(updated_at=func.current_timestamp())
        )

        if (message.get("role") or "").lower() == "assistant":
            self._persist_retrieval_details(new_message.id, message)

        await self.session.commit()

        if (message.get("role") or "").lower() == "assistant":
            asyncio.create_task(self._maybe_update_summary(user_id, session_id))
            asyncio.create_task(self._run_memory_extraction(user_id, session_id))

        await self.session.refresh(new_message)
        return new_message

    @staticmethod
    def _normalize_title_text(text: str) -> str:
        cleaned = re.sub(r"```[\s\S]*?```", " ", text or "")
        cleaned = re.sub(r"`([^`]+)`", r"\1", cleaned)
        cleaned = re.sub(r"[*_~>#-]+", " ", cleaned)
        cleaned = re.sub(r"\[(.*?)\]\((.*?)\)", r"\1", cleaned)
        cleaned = re.sub(r"\s+", " ", cleaned)
        return cleaned.strip()

    @classmethod
    def _truncate_title(cls, text: str, max_width: int = 24) -> str:
        if not text:
            return ""
        width = 0
        chars: List[str] = []
        for char in text:
            char_width = 1 if ord(char) <= 0x00FF else 2
            if width + char_width > max_width:
                return "".join(chars).strip() + "…"
            chars.append(char)
            width += char_width
        return "".join(chars).strip()

    @classmethod
    def _build_auto_title(cls, question: str) -> str:
        normalized = cls._normalize_title_text(question)
        normalized = re.sub(r"^[#\d.\-、)\]\s]+", "", normalized)
        normalized = re.sub(
            r"^(请问一下|请问|帮我|帮忙|麻烦你|麻烦|我想知道|我想了解|想了解|请你|你能不能|你能否|能不能|能否|可以|是否可以|是否能|是否|关于)\s*",
            "",
            normalized,
        )
        normalized = re.sub(
            r"^(总结|概括|分析|解释|介绍|说明|梳理|整理|归纳|评价|回答|告诉我|写一段|写一下|帮我总结|帮我分析|帮我介绍)(一下|一下子)?\s*",
            "",
            normalized,
        )
        normalized = re.sub(r"[。？！?!；;：:，,、]+$", "", normalized).strip()
        colon_match = re.match(r"^(.{1,10})[：:](.+)$", normalized)
        if colon_match and colon_match.group(2).strip():
            normalized = colon_match.group(2).strip()
        title = cls._truncate_title(normalized, 24)
        return title or cls.DEFAULT_TITLE

    async def create_session(self, user_id: int, title: Optional[str]) -> ChatSession:
        metadata: Dict[str, Any] = {}
        try:
            from rag_workbench.rag.services.chat.kb_snapshot import KbSnapshotService

            snapshot = await KbSnapshotService(self.session).build_snapshot_from_active_config()
            if snapshot:
                metadata["kb_snapshot"] = snapshot
        except Exception as exc:
            self.logger.warning("[Chat] 创建会话时写入知识库快照失败 | user_id=%s | 错误=%s", user_id, exc)

        session = ChatSession(
            user_id=user_id,
            title=title or self.DEFAULT_TITLE,
            metadata_json=metadata,
        )
        self.session.add(session)
        await self.session.flush()
        await self.session.refresh(session)
        self.logger.info("[Chat] 会话创建 | session_id=%d | user_id=%d | title=%s", session.id, user_id, session.title)
        return session

    async def list_sessions(self, user_id: int, page: int = 1, page_size: int = 20) -> Tuple[List[ChatSession], int]:
        stmt = select(ChatSession).where(ChatSession.user_id == user_id)
        stmt = self.filter_not_deleted(stmt, ChatSession).order_by(ChatSession.id.desc())
        count_stmt = select(func.count()).select_from(stmt.subquery())
        total = (await self.session.execute(count_stmt)).scalar() or 0
        result = await self.session.execute(stmt.offset((page - 1) * page_size).limit(page_size))
        return result.scalars().all(), total

    async def update_session(
        self,
        user_id: int,
        session_id: int,
        title: Optional[str],
        summary: Optional[str],
        metadata: Optional[Dict[str, Any]] = None,
    ) -> Optional[ChatSession]:
        stmt = select(ChatSession).where(ChatSession.id == session_id, ChatSession.user_id == user_id)
        session = (await self.session.execute(stmt)).scalar_one_or_none()
        if not session:
            return None
        next_title = title.strip() if isinstance(title, str) else title
        if title is not None:
            session.title = next_title or session.title
        if summary is not None:
            session.summary = summary
        if metadata is not None or title is not None:
            current = dict(session.metadata_json or {})
            if title is not None:
                current["title_source"] = "manual"
            if metadata is not None:
                current.update(metadata)
            session.metadata_json = current
        await self.session.flush()
        try:
            await self.session.commit()
        except Exception:
            await self.session.rollback()
            raise
        await self.session.refresh(session)
        return session

    async def delete_session(self, user_id: int, session_id: int) -> bool:
        stmt = select(ChatSession).where(ChatSession.id == session_id, ChatSession.user_id == user_id)
        session = (await self.session.execute(stmt)).scalar_one_or_none()
        if not session:
            return False
        # 三步软删除在同一 session 内，commit() 原子提交
        session.deleted_flag = True
        await self.session.execute(
            update(Message)
            .where(Message.session_id == session_id)
            .values(deleted_flag=True)
        )
        await self.session.execute(
            update(MessageRetrievalDetail)
            .where(MessageRetrievalDetail.message_id.in_(
                select(Message.id).where(Message.session_id == session_id)
            ))
            .values(deleted_flag=True)
        )
        await self.session.commit()
        self.logger.info("[Chat] 会话删除 | session_id=%d | user_id=%d", session_id, user_id)
        return True

    async def get_messages(
        self,
        user_id: int,
        session_id: int,
        page: int = 1,
        page_size: int = 50,
        before_id: Optional[int] = None,
    ) -> Tuple[List[Message], int, bool, Optional[int]]:
        stmt = (
            select(Message)
            .join(ChatSession, ChatSession.id == Message.session_id)
            .where(Message.session_id == session_id, ChatSession.user_id == user_id)
        )
        if before_id is not None:
            stmt = stmt.where(Message.id < before_id)
        stmt = self.filter_not_deleted(stmt, Message).order_by(Message.id.desc())

        count_stmt = select(func.count()).select_from(stmt.subquery())
        total = (await self.session.execute(count_stmt)).scalar() or 0

        limit = page_size
        result = await self.session.execute(stmt.limit(limit + 1))
        rows = result.scalars().all()
        has_more = len(rows) > limit
        items = rows[:limit]
        next_before_id = items[-1].id if has_more and items else None

        return list(reversed(items)), total, has_more, next_before_id

    async def list_questions(
        self,
        user_id: int,
        session_id: int,
        page_size: int = 200,
        before_id: Optional[int] = None,
    ) -> Tuple[List[Dict[str, Any]], int, bool, Optional[int]]:
        ordered_subquery = (
            select(
                Message.id.label("id"),
                Message.content.label("content"),
                Message.created_at.label("created_at"),
                Message.role.label("role"),
                func.lead(Message.role).over(
                    partition_by=Message.session_id,
                    order_by=Message.id,
                ).label("next_role"),
            )
            .join(ChatSession, ChatSession.id == Message.session_id)
            .where(
                Message.session_id == session_id,
                ChatSession.user_id == user_id,
                Message.deleted_flag.is_(False),
                ChatSession.deleted_flag.is_(False),
            )
            .subquery()
        )
        base_stmt = select(
            ordered_subquery.c.id,
            ordered_subquery.c.content,
            ordered_subquery.c.created_at,
        ).where(
            ordered_subquery.c.role == "user",
            ordered_subquery.c.next_role == "assistant",
        )
        if before_id is not None:
            base_stmt = base_stmt.where(ordered_subquery.c.id < before_id)
        count_stmt = select(func.count()).select_from(base_stmt.subquery())
        total = (await self.session.execute(count_stmt)).scalar() or 0
        limit = max(page_size, 1)
        stmt = base_stmt.order_by(ordered_subquery.c.id.desc()).limit(limit + 1)
        result = await self.session.execute(stmt)
        rows = result.all()
        has_more = len(rows) > limit
        items = rows[:limit]
        next_before_id = items[-1].id if has_more and items else None
        items = list(reversed(items))
        payload = [
            {"id": item.id, "content": item.content, "created_at": item.created_at}
            for item in items
        ]
        return payload, total, has_more, next_before_id

    async def append_message_pair(
        self,
        user_id: int,
        session_id: int,
        user_msg: Dict,
        assistant_msg: Dict,
    ) -> bool:
        self.logger.debug("[Chat] 写入消息对 session_id=%d user_id=%d tokens=%d",
                          session_id, user_id, assistant_msg.get("total_tokens") or 0)
        user_msg = self._normalize_message_json_fields(user_msg)
        assistant_msg = self._normalize_message_json_fields(assistant_msg)
        try:
            ok = await self._append_message_pair_impl(user_id, session_id, user_msg, assistant_msg)
            if not ok:
                self.logger.warning("[Chat] 消息对写入失败，会话不存在 session_id=%d user_id=%d",
                                    session_id, user_id)
            return ok
        except Exception as exc:
            self.logger.error("[Chat] 消息对写入异常 session_id=%d 错误=%s", session_id, exc)
            await self.session.rollback()
            raise

    async def append_message(
        self,
        user_id: int,
        session_id: int,
        message: Dict,
    ) -> Optional[Message]:
        role = (message.get("role") or "").lower()
        self.logger.debug("[Chat] 写入单条消息 session_id=%d user_id=%d role=%s",
                          session_id, user_id, role)
        message = self._normalize_message_json_fields(message)
        try:
            msg = await self._append_message_impl(user_id, session_id, message)
            if msg is None:
                self.logger.warning("[Chat] 单条消息写入失败，会话不存在 session_id=%d user_id=%d",
                                    session_id, user_id)
            return msg
        except Exception as exc:
            self.logger.error("[Chat] 单条消息写入异常 session_id=%d role=%s 错误=%s",
                              session_id, role, exc)
            await self.session.rollback()
            raise

    async def _maybe_update_summary(self, user_id: int, session_id: int) -> None:
        """根据 memory_config 触发增量摘要更新。

        分两阶段执行：先快速读取所需数据并释放连接，再调用 LLM，最后写回结果。
        避免在 LLM 调用（可能耗时数十秒）期间长时间占用连接池。
        """
        from rag_workbench.utils.app_context_util import get_async_session_local
        AsyncSessionLocal = get_async_session_local()

        # ── 阶段一：读取数据，尽快释放连接 ──────────────────────────────────
        read_data = None
        try:
            async with AsyncSessionLocal() as session:
                resolver = QAConfigResolver(session)
                resolved = await resolver.resolve_active()
                memory_config = resolved.memory_config
                summary_scene = resolved.summary_scene

                if not summary_scene or not getattr(summary_scene, "enabled", False):
                    self.logger.debug("[摘要] 会话 %s 摘要场景未启用，跳过", session_id)
                    return
                if not resolved.fast_llm:
                    self.logger.debug("[摘要] 会话 %s fast_llm 未配置，跳过", session_id)
                    return

                stmt = select(ChatSession).where(ChatSession.id == session_id, ChatSession.user_id == user_id)
                session_row = (await session.execute(stmt)).scalar_one_or_none()
                if not session_row:
                    return

                metadata = dict(session_row.metadata_json or {})
                cursor_id = metadata.get("summary_cursor_message_id")

                msg_stmt = select(Message).where(
                    Message.session_id == session_id,
                    Message.deleted_flag.is_(False),
                )
                if cursor_id:
                    msg_stmt = msg_stmt.where(Message.id > cursor_id)
                msg_stmt = msg_stmt.order_by(Message.id.asc())
                result = await session.execute(msg_stmt)
                messages = result.scalars().all()
                if not messages:
                    return

                messages = self._filter_summary_messages(messages)
                if not messages:
                    return

                assistant_count = sum(1 for m in messages if (m.role or "").lower() == "assistant")
                summary_scene = resolved.summary_scene
                if not summary_scene or not summary_scene.enabled:
                    self.logger.debug("[摘要] 会话 %s 摘要场景未启用，跳过", session_id)
                    return

                summary_max_tokens = summary_scene.summary_max_tokens or 0
                if summary_max_tokens <= 0:
                    self.logger.debug("[摘要] 会话 %s summary_max_tokens=%s 跳过", session_id, summary_max_tokens)
                    return

                from rag_workbench.rag.services.memory.stm_assembler import stm_tail_turns_of

                summary_update = summary_scene.summary_update or "on_overflow"
                overflow_n = stm_tail_turns_of(memory_config, default=3)
                if summary_update == "on_overflow":
                    if overflow_n <= 0:
                        return
                    has_existing_summary = bool(session_row.summary and session_row.summary.strip())
                    if has_existing_summary and assistant_count < overflow_n:
                        self.logger.debug(
                            "[摘要] 会话 %s: on_overflow 模式，当前 %d 轮 < 尾巴阈值 %d，跳过",
                            session_id, assistant_count, overflow_n,
                        )
                        return
                else:
                    if assistant_count < 1:
                        return

                new_turns_text = self._format_turns_for_summary(messages)
                if not new_turns_text.strip():
                    return

                read_data = {
                    "resolved": resolved,
                    "old_summary": session_row.summary,
                    "new_turns_text": new_turns_text,
                    "summary_max_tokens": summary_max_tokens,
                    "prompt_template": resolved.summary_prompt_template,
                    "last_message_id": messages[-1].id,
                    "metadata": metadata,
                }
        except Exception as e:
            self.logger.warning("[摘要] 会话 %s 读取数据失败 错误=%s", session_id, e)
            return

        if read_data is None:
            return

        # ── 阶段二：LLM 调用（不持有任何 DB 连接）────────────────────────────
        try:
            resolved = read_data["resolved"]
            new_summary = await generate_summary(
                llm_config=resolved.summary_llm or resolved.fast_llm,
                llm_parameters=resolved.summary_scene.llm_parameters if resolved.summary_scene else resolved.fast_llm_config.llm_parameters,
                summary=read_data["old_summary"],
                new_turns_text=read_data["new_turns_text"],
                max_tokens=read_data["summary_max_tokens"],
                prompt_template=read_data["prompt_template"],
            )
        except Exception as e:
            self.logger.warning("[摘要] 会话 %s LLM 生成失败 错误=%s", session_id, e)
            return

        if not new_summary:
            return

        # ── 阶段三：写回结果，快速释放连接 ──────────────────────────────────
        try:
            async with AsyncSessionLocal() as session:
                stmt = select(ChatSession).where(ChatSession.id == session_id, ChatSession.user_id == user_id)
                session_row = (await session.execute(stmt)).scalar_one_or_none()
                if not session_row:
                    return

                metadata = read_data["metadata"]
                metadata["summary_cursor_message_id"] = read_data["last_message_id"]
                metadata["summary_version"] = (metadata.get("summary_version") or 0) + 1
                session_row.summary = new_summary
                session_row.metadata_json = metadata
                await session.commit()
                self.logger.info(
                    "[会话摘要] 状态=更新完成 会话=%d 提供方=%s 模型=%s "
                    "新增对话约%d字 摘要上限=%dtokens 新摘要=%r",
                    session_id,
                    (resolved.summary_llm or resolved.fast_llm).provider,
                    (resolved.summary_llm or resolved.fast_llm).model_name,
                    len(read_data["new_turns_text"]),
                    read_data["summary_max_tokens"],
                    new_summary[:50],
                )
        except Exception as e:
            self.logger.warning("[摘要] 会话 %s 写回摘要失败 错误=%s", session_id, e)

    async def _run_memory_extraction(self, user_id: int, session_id: int) -> None:
        """后台经 mem0 抽取跨会话长期记忆（ADD/UPDATE/DELETE 由 mem0 内部决策）。

        三阶段纪律：阶段一快速读取并释放连接 → 阶段二 mem0.add（独立 session）
        + 刷新用户画像 → 阶段三推进游标。任何失败仅记录日志，绝不影响对话主流程。
        游标 memory_cursor_message_id 独立于摘要游标维护。
        """
        from rag_workbench.utils.app_context_util import get_async_session_local
        AsyncSessionLocal = get_async_session_local()

        # ── 阶段一：读取数据，尽快释放连接 ──────────────────────────────────
        read_data = None
        try:
            async with AsyncSessionLocal() as session:
                resolver = QAConfigResolver(session)
                resolved = await resolver.resolve_active()
                memory_config = resolved.memory_config
                long_term = getattr(memory_config, "long_term", None)

                if not long_term or not getattr(long_term, "enabled", False):
                    return

                stmt = select(ChatSession).where(ChatSession.id == session_id, ChatSession.user_id == user_id)
                session_row = (await session.execute(stmt)).scalar_one_or_none()
                if not session_row:
                    return

                metadata = dict(session_row.metadata_json or {})
                cursor_id = metadata.get("memory_cursor_message_id")

                msg_stmt = select(Message).where(
                    Message.session_id == session_id,
                    Message.deleted_flag.is_(False),
                )
                if cursor_id:
                    msg_stmt = msg_stmt.where(Message.id > cursor_id)
                msg_stmt = msg_stmt.order_by(Message.id.asc())
                messages = (await session.execute(msg_stmt)).scalars().all()
                if not messages:
                    return

                messages = self._filter_summary_messages(messages)
                if not messages:
                    return

                pairs = self._pair_dialog_turns(messages)
                from rag_workbench.rag.services.memory.stm_assembler import _plain_int
                flush_n = _plain_int(getattr(long_term, "flush_every_n_turns", None), 5, lo=1, hi=50)

                # 从最近一条 assistant 消息的 statistics_data 恢复检索/嵌入上下文
                recovery = self._recover_retrieval_context(messages)

                intent = recovery.get("intent")
                if intent and intent != "rag":
                    # 非 RAG 意图（如 no_retrieval 或 quick_reply），跳过长期记忆抽取，但需向前推进游标位置
                    metadata["memory_cursor_message_id"] = messages[-1].id
                    session_row.metadata_json = metadata
                    await session.commit()
                    self.logger.info("[长期记忆] 会话 %d 意图为 %s，跳过记忆抽取与画像刷新，游标已推进", session_id, intent)
                    return

                if len(pairs) < flush_n:
                    self.logger.debug(
                        "[长期记忆] 会话 %d 配对数 %d < flush=%d，暂不抽取",
                        session_id, len(pairs), flush_n,
                    )
                    return

                mem0_messages: List[Dict[str, Any]] = []
                for user_msg, asst_msg in pairs:
                    if getattr(asst_msg, "rating", None) is False:
                        continue
                    content = (user_msg.content or "").strip()
                    if content:
                        mem0_messages.append({"role": "user", "content": content})

                if not mem0_messages:
                    metadata["memory_cursor_message_id"] = messages[-1].id
                    session_row.metadata_json = metadata
                    await session.commit()
                    return

                read_data = {
                    "mem0_messages": mem0_messages,
                    "last_message_id": messages[-1].id,
                    "metadata": metadata,
                    "recovery": recovery,
                    "long_term": long_term,
                    "fallback_llm": resolved.summary_llm or resolved.fast_llm,
                }
        except Exception as e:  # noqa: BLE001
            self.logger.warning("[长期记忆] 会话 %d 读取数据失败: %s", session_id, e)
            return

        if read_data is None:
            return

        long_term = read_data["long_term"]
        recovery = read_data["recovery"]

        # mem0 嵌入/向量库 override：lt_cfg 留空时由恢复的 statistics_data 补齐
        embedding_override = None
        if not getattr(long_term, "embedding_config_id", None):
            embedding_override = {
                "provider": recovery.get("embedding_provider"),
                "model": recovery.get("embedding_model"),
                "dimension": recovery.get("dimension"),
            }
        vector_db_override = None
        if not getattr(long_term, "vector_db_provider", None) or not getattr(long_term, "vector_db_name", None):
            vector_db_override = {
                "provider": recovery.get("provider"),
                "name": recovery.get("vector_db_name"),
            }
        llm_override = None
        if not getattr(long_term, "llm_config_id", None):
            llm_override = read_data["fallback_llm"]

        kb_collection = recovery.get("collection_name") if getattr(long_term, "collection_isolation", False) else None
        metadata_extra = {"kb_collection": kb_collection} if kb_collection else {}

        # ── 阶段二：mem0.add + 刷新用户画像（独立 session）────────────────────
        try:
            from rag_workbench.rag.services.memory.mem0_service import Mem0Service
            from rag_workbench.rag.services.memory.memory_profile_service import (
                MemoryProfileService,
            )

            async with AsyncSessionLocal() as session:
                mem0_service = Mem0Service(session)
                add_events = await mem0_service.add(
                    lt_cfg=long_term,
                    user_id=user_id,
                    messages=read_data["mem0_messages"],
                    metadata=metadata_extra,
                    embedding_override=embedding_override,
                    vector_db_override=vector_db_override,
                    llm_override=llm_override,
                )

                # 增量刷新策略：仅当 mem0 实际发生记忆变更（ADD/UPDATE/DELETE）时
                # 才重建用户画像，避免每轮无谓地全量拉取 mem0 记忆。
                if getattr(long_term, "profile_enabled", True) and Mem0Service.has_memory_changes(add_events):
                    await MemoryProfileService(session).refresh_from_mem0(
                        lt_cfg=long_term,
                        user_id=user_id,
                        mem0_service=mem0_service,
                        embedding_override=embedding_override,
                        vector_db_override=vector_db_override,
                        llm_override=llm_override,
                    )
                    self.logger.debug("[长期记忆] 会话 %d 记忆已变更，刷新用户画像", session_id)
                else:
                    self.logger.debug("[长期记忆] 会话 %d 记忆无变更，跳过画像刷新", session_id)
        except Exception as e:  # noqa: BLE001
            self.logger.warning("[长期记忆] 会话 %d mem0 抽取/写入失败: %s", session_id, e)
            return  # 阶段二失败，不推进游标，下次仍可重试

        # ── 阶段三：推进游标（仅阶段二成功后执行）──────────────────────────
        await self._advance_memory_cursor(user_id, session_id, read_data["last_message_id"], read_data["metadata"])

    async def _advance_memory_cursor(
        self, user_id: int, session_id: int, last_message_id: int, metadata: Dict[str, Any]
    ) -> None:
        from rag_workbench.utils.app_context_util import get_async_session_local
        AsyncSessionLocal = get_async_session_local()
        try:
            async with AsyncSessionLocal() as session:
                stmt = select(ChatSession).where(ChatSession.id == session_id, ChatSession.user_id == user_id)
                session_row = (await session.execute(stmt)).scalar_one_or_none()
                if not session_row:
                    return
                meta = dict(session_row.metadata_json or {})
                meta["memory_cursor_message_id"] = last_message_id
                meta["memory_version"] = (meta.get("memory_version") or 0) + 1
                session_row.metadata_json = meta
                await session.commit()
        except Exception as e:  # noqa: BLE001
            self.logger.warning("[长期记忆] 会话 %d 推进游标失败: %s", session_id, e)

    @staticmethod
    def _recover_retrieval_context(messages: List[Message]) -> Dict[str, Any]:
        """从最近一条 assistant 消息的 statistics_data 恢复检索/嵌入上下文。"""
        for msg in reversed(messages):
            if (msg.role or "").lower() != "assistant":
                continue
            stats = msg.statistics_data if isinstance(msg.statistics_data, dict) else {}
            if not stats:
                continue
            return {
                "provider": stats.get("provider"),
                "vector_db_name": stats.get("vector_db_name"),
                "embedding_provider": stats.get("embedding_provider"),
                "embedding_model": stats.get("embedding_model"),
                "dimension": stats.get("dimension"),
                "collection_name": stats.get("collection_name"),
                "intent": stats.get("intent"),
            }
        return {}

    @staticmethod
    def _filter_summary_messages(messages: List[Message]) -> List[Message]:
        """过滤掉兜底回答（未命中知识库/闲聊/超范围）的消息对，避免产生脏摘要。"""
        skip_ids: set = set()
        for msg in messages:
            if (msg.role or "").lower() == "assistant":
                stats = msg.statistics_data if isinstance(msg.statistics_data, dict) else {}
                qa_stats = stats.get("qa_stats") if isinstance(stats, dict) else {}
                if isinstance(qa_stats, dict) and qa_stats.get("early_reason"):
                    skip_ids.add(msg.id)
                    for prev in reversed(messages):
                        if (prev.role or "").lower() == "user" and prev.id < msg.id and prev.id not in skip_ids:
                            skip_ids.add(prev.id)
                            break
        if not skip_ids:
            return messages
        return [m for m in messages if m.id not in skip_ids]

    @staticmethod
    def _pair_dialog_turns(messages: List[Message]) -> List[Tuple[Message, Message]]:
        pairs: List[Tuple[Message, Message]] = []
        pending_user: Optional[Message] = None
        for msg in messages:
            role = (msg.role or "").lower()
            if role == "user":
                pending_user = msg
            elif role == "assistant" and pending_user is not None:
                pairs.append((pending_user, msg))
                pending_user = None
        return pairs

    @staticmethod
    def _format_turns_for_summary(messages: List[Message]) -> str:
        lines: List[str] = []
        for msg in messages:
            role = (msg.role or "").lower()
            if role == "user":
                lines.append(f"Q: {msg.content}")
            elif role == "assistant":
                if getattr(msg, "rating", None) is False:
                    continue
                lines.append(f"A: {msg.content}")
        return "\n".join(lines).strip()

    def _persist_retrieval_details(self, message_id: int, assistant_msg: Dict) -> None:
        stats = assistant_msg.get("statistics_data") or {}
        search_results = stats.get("search_results_full") or stats.get("search_results") or {}
        results = search_results.get("results") if isinstance(search_results, dict) else None
        if not results:
            return

        for result in results:
            if not isinstance(result, dict):
                continue
            doc_id = result.get("id")
            title = result.get("title")
            custom_fields = result.get("custom_fields", {}) or {}
            raw_content = (
                (result.get("content") or "").strip()
                or custom_fields.get("text", "")
                or (result.get("metadata", {}) or {}).get("text", "")
            )
            score = result.get("rerank_score", result.get("score"))
            # 父子切块：raw_content 为实际注入的父块，子块原文与父子映射单独落库
            parent_injected = bool(custom_fields.get("parent_injected"))
            self.session.add(
                MessageRetrievalDetail(
                    message_id=message_id,
                    doc_id=str(doc_id) if doc_id is not None else None,
                    title=title,
                    raw_content=raw_content,
                    score=score,
                    chunk_level=custom_fields.get("chunk_level"),
                    parent_id=custom_fields.get("parent_id") if parent_injected else None,
                    child_content=custom_fields.get("child_content") if parent_injected else None,
                )
            )

    async def update_message_rating(
        self, user_id: int, session_id: int, message_id: int, rating: Optional[bool]
    ) -> bool:
        stmt = (
            select(Message)
            .join(ChatSession, ChatSession.id == Message.session_id)
            .where(
                Message.id == message_id,
                Message.session_id == session_id,
                ChatSession.user_id == user_id,
                Message.role == "assistant",
            )
        )
        stmt = self.filter_not_deleted(stmt, Message)
        msg = (await self.session.execute(stmt)).scalar_one_or_none()
        if not msg:
            return False
        msg.rating = rating
        try:
            await self.session.commit()
        except Exception:
            await self.session.rollback()
            raise
        return True

    async def get_retrieval_details(self, user_id: int, session_id: int, message_id: int) -> List[MessageRetrievalDetail]:
        stmt = (
            select(MessageRetrievalDetail)
            .join(Message, Message.id == MessageRetrievalDetail.message_id)
            .join(ChatSession, ChatSession.id == Message.session_id)
            .where(
                ChatSession.id == session_id,
                ChatSession.user_id == user_id,
                Message.id == message_id,
            )
        )
        stmt = self.filter_not_deleted(stmt, MessageRetrievalDetail)
        result = await self.session.execute(stmt)
        return result.scalars().all()

    async def get_retrieval_quality_page(
        self,
        user_id: int,
        page: int,
        size: int,
        session_id: Optional[int],
    ) -> dict:
        """检索质量看板：跨会话分页查询检索命中。"""
        offset = (page - 1) * size

        detail_agg_stmt = (
            select(
                MessageRetrievalDetail.message_id.label("message_id"),
                func.count(MessageRetrievalDetail.id).label("doc_count"),
                func.avg(MessageRetrievalDetail.score).label("avg_score"),
            )
            .where(MessageRetrievalDetail.deleted_flag == False)
            .group_by(MessageRetrievalDetail.message_id)
        )
        detail_agg = detail_agg_stmt.subquery()

        UserMsg = aliased(Message)
        question_subq = (
            select(UserMsg.content)
            .where(
                UserMsg.session_id == Message.session_id,
                UserMsg.id < Message.id,
                UserMsg.role == "user",
                UserMsg.deleted_flag == False,
            )
            .order_by(UserMsg.id.desc())
            .limit(1)
            .correlate(Message)
            .scalar_subquery()
        )

        base = (
            select(
                Message,
                question_subq.label("question"),
                ChatSession.title.label("session_title"),
                detail_agg.c.doc_count,
                detail_agg.c.avg_score,
            )
            .join(detail_agg, Message.id == detail_agg.c.message_id)
            .join(ChatSession, ChatSession.id == Message.session_id)
            .where(
                ChatSession.user_id == user_id,
                Message.deleted_flag == False,
                ChatSession.deleted_flag == False,
            )
        )

        if session_id:
            base = base.where(ChatSession.id == session_id)

        count_stmt = select(func.count()).select_from(base.subquery())
        total_result = await self.session.execute(count_stmt)
        total = total_result.scalar() or 0

        data_stmt = base.order_by(Message.id.desc()).offset(offset).limit(size)
        rows = (await self.session.execute(data_stmt)).all()

        items = []
        for row in rows:
            msg: Message = row[0]
            items.append({
                "message_id": msg.id,
                "session_id": msg.session_id,
                "session_title": row.session_title or "未命名会话",
                "question": row.question or "",
                "doc_count": int(row.doc_count or 0),
                "avg_score": float(row.avg_score or 0.0),
                "created_at": msg.created_at.isoformat() if msg.created_at else None,
            })
        return {"items": items, "total": total, "page": page, "size": size}
