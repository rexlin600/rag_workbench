"""
记忆上下文构建器
"""
from __future__ import annotations

import re
from difflib import SequenceMatcher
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

# ── 去噪：低价值问题词表 ──────────────────────────────────────────
_LOW_VALUE_EXACT: frozenset = frozenset({
    "好", "好的", "好吧", "行", "嗯", "哦", "哦哦", "啊", "噢", "嗯嗯",
    "谢谢", "谢谢你", "谢谢了", "非常感谢", "感谢", "多谢",
    "明白", "明白了", "懂了", "知道了", "了解", "了解了", "收到",
    "好的好的", "可以", "没问题", "没事", "不客气",
    "ok", "OK", "Ok", "yes", "Yes", "no", "No", "okok",
    "继续", "继续说", "继续回答",
})

_LOW_VALUE_PATTERNS: tuple = (
    "好的，谢谢", "谢谢你的", "感谢你的", "明白了，谢谢",
    "了解了，谢谢", "好的，我知道了", "知道了，谢谢",
)

_LOW_VALUE_Q_MAX_LEN = 12
_MIN_MEANINGFUL_LEN = 15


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
            self.logger.info("[记忆] 摘要: session_id=%s, 有摘要", session_id)
            self.logger.debug("[记忆] 摘要前20字: %s", summary.strip()[:20])
        else:
            self.logger.info("[记忆] 摘要: session_id=%s, 无摘要", session_id)

        # 最近 N 轮（带去噪/去重）
        recent_turns_data = await self._load_recent_turns(
            session_id,
            memory_config.recent_turns,
            denoise=memory_config.denoise_enabled,
            dedup_threshold=memory_config.dedup_threshold,
        )
        recent_turns = [(t["q"], t["a"]) for t in recent_turns_data]

        if recent_turns_data:
            self.logger.info("[记忆] 最近对话: 共 %d 轮", len(recent_turns_data))
            if self.logger.isEnabledFor(10):  # DEBUG=10
                def _first_line_preview(text: Optional[str]) -> str:
                    if not text:
                        return ""
                    lines = text.strip().splitlines()
                    return lines[0][:10] if lines else ""
                for t in recent_turns_data:
                    self.logger.debug(
                        "[记忆] 最近对话: 问题(id=%s)='%s', 答案(id=%s)='%s'",
                        t.get("q_id"),
                        _first_line_preview(t.get("q")),
                        t.get("a_id"),
                        _first_line_preview(t.get("a")),
                    )
        else:
            self.logger.info("[记忆] 最近对话: 无")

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
        if memory_text:
            self.logger.info(
                "[记忆注入] 最终注入 memory_context | 字符数=%d | 轮次=%d",
                len(memory_text),
                len(recent_turns),
            )
            self.logger.debug("[记忆注入] 完整 memory_context:\n%s", memory_text[:3000])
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

    async def _load_recent_turns(
        self,
        session_id: int,
        turns: int,
        denoise: bool = True,
        dedup_threshold: float = 0.85,
    ) -> List[Dict[str, Optional[str]]]:
        if turns <= 0:
            return []

        # 多读一些，以便去噪/去重后仍能凑够 turns 轮
        limit = max(turns * 6, 24)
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

        collected.reverse()  # 恢复时间正序

        def _q_preview(turn: Dict) -> str:
            return (turn.get("q") or "")[:30].replace("\n", " ")

        self.logger.info("[记忆流水线] 读入 %d 轮", len(collected))
        self.logger.debug(
            "[记忆流水线] 问题预览: %s",
            " / ".join(_q_preview(t) for t in collected[:3]) or "无",
        )

        # ── 去噪：过滤低价值轮次（先过滤，再去重）──
        if denoise:
            before_denoise = len(collected)
            removed_noise = [t for t in collected if self._is_low_value_turn(t["q"], t["a"])]
            collected = [t for t in collected if not self._is_low_value_turn(t["q"], t["a"])]
            filtered = before_denoise - len(collected)
            if filtered:
                self.logger.info("[记忆去噪] 过滤 %d 条低价值轮次，保留 %d 轮", filtered, len(collected))
                self.logger.debug(
                    "[记忆去噪] 被过滤问题预览: %s",
                    " / ".join(_q_preview(t) for t in removed_noise),
                )
            else:
                self.logger.info("[记忆去噪] 无低价值轮次被过滤，保留 %d 轮", len(collected))

        # ── 去重：Q+A 联合相似度，保留更新的轮次 ──
        if dedup_threshold < 1.0 and len(collected) > 1:
            before_dedup = len(collected)
            deduped: List[Dict] = []
            removed_dup: List[Dict] = []
            for turn in reversed(collected):  # 从新到旧，保留更新的
                if not any(
                    self._turn_similarity(turn, kept) >= dedup_threshold
                    for kept in deduped
                ):
                    deduped.append(turn)
                else:
                    removed_dup.append(turn)
            collected = list(reversed(deduped))  # 恢复时间正序
            dup_removed = before_dedup - len(collected)
            if dup_removed:
                self.logger.info("[记忆去重] 去除 %d 条重复轮次，保留 %d 轮", dup_removed, len(collected))
                self.logger.debug(
                    "[记忆去重] 被去除问题预览: %s",
                    " / ".join(_q_preview(t) for t in removed_dup),
                )
            else:
                self.logger.info("[记忆去重] 无重复轮次，保留 %d 轮", len(collected))

        return collected[-turns:]

    @staticmethod
    def _is_low_value_turn(q: str, a: str) -> bool:
        q_s = (q or "").strip()
        a_s = (a or "").strip()

        if len(q_s) <= _LOW_VALUE_Q_MAX_LEN and q_s in _LOW_VALUE_EXACT:
            return True

        if any(p in q_s for p in _LOW_VALUE_PATTERNS):
            return True

        # 规则3修订：双短 + Q/A 整体均无实质内容（含数字或连续≥4个词字符则保留）
        # 纯长度阈值会误删产品名、版本号、流程步骤等有信息量的短句；
        # 加上实质性检查后只过滤确实无内容的寒暄短对。
        if len(q_s) < _MIN_MEANINGFUL_LEN and len(a_s) < _MIN_MEANINGFUL_LEN:
            combined = q_s + a_s
            if not re.search(r'\d', combined) and not re.search(r'[^\s\W]{4,}', combined):
                return True

        # 规则4：Q+A 总字数 ≤ 30 且 Q 和 A 均无实质内容（无连续≥4词字符、无数字）
        # 只检查 a_s 会误删"退款吗/支持"这类问题有信息但回答极短的轮次；
        # 改为 Q+A 联合检查，只要任一侧有实质内容就保留。
        combined_len = len(q_s) + len(a_s)
        if combined_len <= 30:
            combined = q_s + a_s
            has_digit = bool(re.search(r'\d', combined))
            has_long_word = bool(re.search(r'[^\s\W]{4,}', combined))
            if not has_digit and not has_long_word:
                return True

        return False

    @staticmethod
    def _turn_similarity(turn1: Dict, turn2: Dict) -> float:
        """Q+A 联合相似度：Q 权重 0.7，A 权重 0.3。"""
        q1 = (turn1.get("q") or "").strip()
        q2 = (turn2.get("q") or "").strip()
        a1 = (turn1.get("a") or "").strip()
        a2 = (turn2.get("a") or "").strip()

        if not q1 or not q2:
            return 0.0

        q_sim = SequenceMatcher(None, q1, q2).ratio()

        if a1 and a2 and len(a1) > 10 and len(a2) > 10:
            a_sim = SequenceMatcher(None, a1[:200], a2[:200]).ratio()
            return q_sim * 0.7 + a_sim * 0.3
        return q_sim
