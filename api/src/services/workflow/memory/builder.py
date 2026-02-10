"""
记忆上下文构建器
"""
from __future__ import annotations

from typing import Dict, List, Optional, Tuple

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.models.chat_session import ChatSession
from src.models.message import Message
from src.models.llm_config import LLMConfig
from src.schemas.config.qa_config_sections import MemoryConfig
from src.services.base_service import BaseService
from src.services.workflow.memory.formatter import format_memory_context
from src.utils.tokenizer_utils import count_llm_tokens


class MemoryBuilder(BaseService):
    """构建记忆上下文"""

    def __init__(self, session: AsyncSession):
        super().__init__(session)

    async def build(
        self,
        session_id: int,
        memory_config: MemoryConfig,
        answer_llm: LLMConfig,
    ) -> tuple[str, Dict[str, object]]:
        if not memory_config.enabled:
            self.logger.info("[记忆] 使用情况: 记忆已关闭，未注入任何会话内容")
            return "", {"memory_tokens": 0}

        # 读取会话摘要
        summary = None
        stmt = select(ChatSession).where(ChatSession.id == session_id)
        stmt = self.filter_not_deleted(stmt, ChatSession)
        session_row = (await self.session.execute(stmt)).scalar_one_or_none()
        if session_row:
            summary = session_row.summary
        if summary and summary.strip():
            self.logger.info(
                "[记忆] 摘要: session_id=%s, 前20字=%s",
                session_id,
                summary.strip()[:20],
            )
        else:
            self.logger.info("[记忆] 摘要: session_id=%s, 无摘要", session_id)

        # 最近 N 轮
        recent_turns_data = await self._load_recent_turns(session_id, memory_config.recent_turns)
        recent_turns = [(t["q"], t["a"]) for t in recent_turns_data]

        if recent_turns_data:
            def _first_line_preview(text: Optional[str]) -> str:
                if not text:
                    return ""
                lines = text.strip().splitlines()
                if not lines:
                    return ""
                return lines[0][:10]

            for t in recent_turns_data:
                q_preview = _first_line_preview(t.get("q"))
                a_preview = _first_line_preview(t.get("a"))
                self.logger.info(
                    "[记忆] 最近对话: 问题(id=%s)='%s', 答案(id=%s)='%s'",
                    t.get("q_id"),
                    q_preview,
                    t.get("a_id"),
                    a_preview,
                )
        else:
            self.logger.info("[记忆] 最近对话(前20字): 无")

        summary_preview = summary.strip().splitlines()[0][:10] if summary and summary.strip() else None
        def _first_line_preview(text: Optional[str]) -> str:
            if not text:
                return ""
            lines = text.strip().splitlines()
            if not lines:
                return ""
            return lines[0][:10]

        recent_turns_brief = [
            {
                "q_id": t.get("q_id"),
                "a_id": t.get("a_id"),
                "q_preview": _first_line_preview(t.get("q")),
                "a_preview": _first_line_preview(t.get("a")),
            }
            for t in recent_turns_data
        ]

        memory_text = format_memory_context(summary, recent_turns)
        if not memory_text:
            self.logger.info(
                "[记忆] 使用情况: 无可注入内容（摘要=%s, 最近对话轮数=%s/%s）",
                "有" if (summary and summary.strip()) else "无",
                len(recent_turns),
                memory_config.recent_turns,
            )
            return "", {
                "memory_tokens": 0,
                "summary_preview": summary_preview,
                "recent_turns": recent_turns_brief,
            }

        tokens = count_llm_tokens(memory_text, answer_llm.provider, answer_llm.model_name)

        def _safe_count(text: str) -> int:
            if not text:
                return 0
            try:
                return count_llm_tokens(text, answer_llm.provider, answer_llm.model_name)
            except Exception:
                return len(text) // 3

        summary_block = format_memory_context(summary, [])
        recent_block = format_memory_context(None, recent_turns)

        summary_tokens = _safe_count(summary_block)
        recent_tokens = _safe_count(recent_block)
        total_tokens = tokens or 0
        overhead_tokens = max(total_tokens - (summary_tokens + recent_tokens), 0)

        if total_tokens > 0:
            summary_pct = summary_tokens / total_tokens * 100
            recent_pct = recent_tokens / total_tokens * 100
            self.logger.info(
                "[记忆] 组成占比: 会话摘要=%s Token(%.1f%%), 最近对话=%s Token(%.1f%%), "
                "分隔/标题开销=%s Token, 总计=%s Token",
                summary_tokens,
                summary_pct,
                recent_tokens,
                recent_pct,
                overhead_tokens,
                total_tokens,
            )
            self.logger.info(
                "[记忆] 使用情况: 摘要注入=%s, 摘要Tokens=%s, 最近对话轮数=%s/%s, 总记忆Tokens=%s",
                "是" if summary_tokens > 0 else "否",
                summary_tokens,
                len(recent_turns),
                memory_config.recent_turns,
                total_tokens,
            )

        return memory_text, {
            "memory_tokens": tokens,
            "summary_preview": summary_preview,
            "recent_turns": recent_turns_brief,
        }

    async def _load_recent_turns(self, session_id: int, turns: int) -> List[Dict[str, Optional[str]]]:
        if turns <= 0:
            return []

        # 估算读取消息数量：每轮约 2 条
        limit = max(turns * 4, 20)
        stmt = (
            select(Message)
            .where(Message.session_id == session_id, Message.deleted_flag == False)
            .order_by(Message.id.desc())
            .limit(limit)
        )
        result = await self.session.execute(stmt)
        rows = result.scalars().all()
        if not rows:
            return []

        collected: List[Dict[str, Optional[str]]] = []
        pending_answer: Optional[str] = None
        pending_answer_id: Optional[int] = None
        for msg in rows:
            role = (msg.role or "").lower()
            if role == "assistant" and pending_answer is None:
                pending_answer = msg.content
                pending_answer_id = msg.id
                continue
            if role == "user":
                # 跳过最新一条未匹配到回答的用户问题（通常是当前问题）
                if pending_answer is None:
                    continue
                q = msg.content
                a = pending_answer or ""
                collected.append(
                    {
                        "q": q,
                        "a": a,
                        "q_id": msg.id,
                        "a_id": pending_answer_id,
                    }
                )
                pending_answer = None
                pending_answer_id = None
            if len(collected) >= turns:
                break

        collected.reverse()
        return collected
