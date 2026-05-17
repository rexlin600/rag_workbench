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

# 用于统计 Q+A 中有效词字符总数（中文字、ASCII 字母数字、下划线）
_WORD_CHAR_RE = re.compile(r'[^\s\W]')
_SUBSTANCE_MIN_WORD_CHARS = 4  # Q+A 合计至少 4 个词字符才视为有实质内容


class MemoryBuilder(BaseService):
    """构建记忆上下文"""

    def __init__(self, session: AsyncSession):
        super().__init__(session)

    async def load_context_for_rewrite(
        self,
        session_id: int,
        memory_config: MemoryConfig,
    ) -> Tuple[Optional[str], List[Dict], str]:
        """Phase 1（重写前）：加载摘要 + 去噪去重轮次，按时序截取，格式化为重写上下文。

        只做去噪和去重，不做相关性评分，保证重写器拿到的是"受控增强"的历史上下文，
        而不是基于原始问题相关性筛选后的版本（那会导致循环依赖）。

        返回: (summary, denoised_turns, memory_text_for_rewrite)
        """
        # 读取会话摘要
        summary = None
        stmt = select(ChatSession).where(ChatSession.id == session_id)
        stmt = self.filter_not_deleted(stmt, ChatSession)
        session_row = (await self.session.execute(stmt)).scalar_one_or_none()
        if session_row:
            summary = session_row.summary

        # 去噪 + 去重，不做相关性评分（current_question="" 走时序截取路径）
        denoised_turns, _ = await self._load_recent_turns(
            session_id,
            memory_config.recent_turns,
            denoise=memory_config.denoise_enabled,
            dedup_threshold=memory_config.dedup_threshold,
            current_question="",
        )

        recent_pairs = [(t["q"], t["a"]) for t in denoised_turns]
        memory_text_for_rewrite = format_memory_context(summary, recent_pairs)
        return summary, denoised_turns, memory_text_for_rewrite

    async def build(
        self,
        session_id: int,
        memory_config: MemoryConfig,
        answer_llm: LLMConfig,
        current_question: str = "",
        embed_fn=None,
        preloaded: Optional[Tuple[Optional[str], List[Dict]]] = None,
    ) -> tuple[str, Dict[str, object]]:
        """构建最终注入 LLM 的记忆上下文。

        preloaded: 若提供 (summary, denoised_turns)，跳过 DB 加载和去噪去重阶段，
        直接对预加载轮次做相关性评分（用于"先重写后评分"的两阶段流程）。
        """
        if not memory_config.enabled:
            self.logger.info("记忆已关闭，跳过注入")
            return "", {"memory_tokens": 0}

        if preloaded is not None:
            # 两阶段流程：使用外部传入的已去噪数据，只做相关性评分
            summary, preloaded_turns = preloaded
            if summary and summary.strip():
                self.logger.info("记忆摘要: session_id=%s, 有摘要（preloaded）", session_id)
            else:
                self.logger.info("记忆摘要: session_id=%s, 无摘要（preloaded）", session_id)
            recent_turns_data, relevance_mode = await self._apply_relevance(
                preloaded_turns,
                memory_config.recent_turns,
                current_question=current_question,
                relevance_min_score=getattr(memory_config, "relevance_min_score", 0.0),
                embed_fn=embed_fn,
            )
        else:
            # 单阶段流程：完整执行（向下兼容）
            summary = None
            stmt = select(ChatSession).where(ChatSession.id == session_id)
            stmt = self.filter_not_deleted(stmt, ChatSession)
            session_row = (await self.session.execute(stmt)).scalar_one_or_none()
            if session_row:
                summary = session_row.summary
            if summary and summary.strip():
                self.logger.info("记忆摘要: session_id=%s, 有摘要", session_id)
                self.logger.debug("摘要前20字: %s", summary.strip()[:20])
            else:
                self.logger.info("记忆摘要: session_id=%s, 无摘要", session_id)

            recent_turns_data, relevance_mode = await self._load_recent_turns(
                session_id,
                memory_config.recent_turns,
                denoise=memory_config.denoise_enabled,
                dedup_threshold=memory_config.dedup_threshold,
                current_question=current_question,
                relevance_min_score=getattr(memory_config, "relevance_min_score", 0.0),
                embed_fn=embed_fn,
            )

        recent_turns = [(t["q"], t["a"]) for t in recent_turns_data]

        if recent_turns_data:
            self.logger.info("记忆最近对话: 共 %d 轮", len(recent_turns_data))
            if self.logger.isEnabledFor(10):  # DEBUG=10
                def _first_line_preview(text: Optional[str]) -> str:
                    if not text:
                        return ""
                    lines = text.strip().splitlines()
                    return lines[0][:10] if lines else ""
                for t in recent_turns_data:
                    self.logger.debug(
                        "记忆对话: 问题(id=%s)='%s', 答案(id=%s)='%s'", t.get("q_id"),
                        _first_line_preview(t.get("q")),
                        t.get("a_id"),
                        _first_line_preview(t.get("a")),
                    )
        else:
            self.logger.info("记忆最近对话: 无")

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
                "rel_score": round(t["_rel_score"], 2) if "_rel_score" in t else None,
            }
            for t in recent_turns_data
        ]

        memory_text = format_memory_context(summary, recent_turns)
        if memory_text:
            self.logger.info(
                "记忆注入 | 字符数=%d | 轮次=%d", len(memory_text), len(recent_turns),
            )
            self.logger.debug("完整 memory_context:\n%s", memory_text[:3000])
        if not memory_text:
            self.logger.info(
                "记忆无可注入内容 | 摘要=%s | 对话轮数=%s/%s", "有" if (summary and summary.strip()) else "无",
                len(recent_turns),
                memory_config.recent_turns,
            )
            return "", {
                "memory_tokens": 0,
                "summary_preview": summary_preview,
                "recent_turns": recent_turns_brief,
                "memory_relevance_mode": relevance_mode,
                "memory_turns_injected": 0,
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
                "记忆组成 | 摘要=%s tok(%.1f%%) | 对话=%s tok(%.1f%%) | 开销=%s tok | 总=%s tok", summary_tokens, summary_pct,
                recent_tokens, recent_pct,
                overhead_tokens, total_tokens,
            )
            self.logger.info(
                "记忆使用 | 摘要注入=%s | 轮次=%s/%s | 总tokens=%s", "是" if summary_tokens > 0 else "否",
                len(recent_turns),
                memory_config.recent_turns,
                total_tokens,
            )

        return memory_text, {
            "memory_tokens": tokens,
            "summary_preview": summary_preview,
            "recent_turns": recent_turns_brief,
            "memory_relevance_mode": relevance_mode,
            "memory_turns_injected": len(recent_turns),
        }

    async def _apply_relevance(
        self,
        collected: List[Dict],
        turns: int,
        current_question: str = "",
        relevance_min_score: float = 0.0,
        embed_fn=None,
    ) -> Tuple[List[Dict], str]:
        """对已去噪去重的轮次做相关性评分和筛选，返回 (selected_turns, mode)。"""
        if not current_question or not collected:
            if len(collected) > turns:
                collected = collected[-turns:]
            return collected, "none"

        # P1-1 优化：候选数 ≤ turns 且无阈值过滤，跳过评分直接返回
        if len(collected) <= turns and relevance_min_score == 0:
            self.logger.info("记忆相关性 | 跳过评分（候选=%d ≤ turns=%d，阈值=0）", len(collected), turns)
            return collected, "none"

        mode = "sequence"
        if embed_fn is not None:
            # P1-3：只用 Q 做相关性评分（历史问题语义 vs 当前问题语义更直接）
            texts = [current_question.strip()] + [
                (t.get("q") or "").strip()
                for t in collected
            ]
            try:
                embeddings = await embed_fn(texts)
                # P1-2：矩阵化余弦相似度，避免逐 turn 构造 ndarray
                import numpy as np
                mat = np.array(embeddings, dtype=float)           # (N+1, D)
                norms = np.linalg.norm(mat, axis=1, keepdims=True)
                norms = np.where(norms == 0, 1.0, norms)
                mat_normed = mat / norms
                q_normed = mat_normed[0]                          # (D,)
                scores = mat_normed[1:] @ q_normed                # (N,)
                for i, t in enumerate(collected):
                    t["_rel_score"] = float(scores[i])
                mode = "embedding"
                self.logger.info("记忆相关性 | 模式=embedding | 候选=%d", len(collected))
            except Exception as exc:
                self.logger.warning("embedding 相关性评分失败，回退 SequenceMatcher: %s", exc)
                embed_fn = None

        if embed_fn is None:
            q = current_question.strip()
            for t in collected:
                t["_rel_score"] = SequenceMatcher(
                    None, q, (t.get("q") or "").strip()
                ).quick_ratio()
            self.logger.info("记忆相关性 | 模式=sequence_matcher | 候选=%d", len(collected))

        if relevance_min_score > 0:
            before_filter = len(collected)
            discarded = [t for t in collected if t["_rel_score"] < relevance_min_score]
            collected = [t for t in collected if t["_rel_score"] >= relevance_min_score]
            if discarded:
                self.logger.info(
                    "记忆相关性过滤 | 低于阈值(%.2f)丢弃=%d条 | 保留=%d条 | 丢弃scores=%s",
                    relevance_min_score, before_filter - len(collected), len(collected),
                    [round(t["_rel_score"], 2) for t in discarded],
                )

        if len(collected) > turns:
            selected_idx = sorted(
                range(len(collected)),
                key=lambda i: (collected[i]["_rel_score"], i),
                reverse=True,
            )[:turns]
            not_selected = set(range(len(collected))) - set(selected_idx)
            selected_idx_sorted = sorted(selected_idx)
            self.logger.info(
                "记忆相关性选取 | 候选=%d → 选取=%d | 选中scores=%s | 丢弃scores=%s",
                len(collected), len(selected_idx_sorted),
                [round(collected[i]["_rel_score"], 2) for i in selected_idx_sorted],
                [round(collected[i]["_rel_score"], 2) for i in sorted(not_selected)],
            )
            collected = [collected[i] for i in selected_idx_sorted]
        else:
            self.logger.info("记忆相关性选取 | 候选=%d ≤ turns=%d，全量保留", len(collected), turns)

        for t in collected:
            t.pop("_rel_score", None)
        return collected, mode

    async def _load_recent_turns(
        self,
        session_id: int,
        turns: int,
        denoise: bool = True,
        dedup_threshold: float = 0.85,
        current_question: str = "",
        relevance_min_score: float = 0.0,
        embed_fn=None,
    ) -> Tuple[List[Dict[str, Optional[str]]], str]:
        """加载、去噪、去重后调用 _apply_relevance 做相关性筛选，返回 (turns, mode)。"""
        if turns <= 0:
            return [], "none"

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
            return [], "none"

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
        self.logger.info("记忆流水线 | 读入 %d 轮", len(collected))
        self.logger.debug(
            "记忆流水线 | 问题预览: %s", " / ".join(_q_preview(t) for t in collected[:3]) or "无",
        )

        # ── 去噪：过滤低价值轮次（先过滤，再去重）──
        if denoise:
            before_denoise = len(collected)
            removed_noise = [t for t in collected if self._is_low_value_turn(t["q"], t["a"])]
            collected = [t for t in collected if not self._is_low_value_turn(t["q"], t["a"])]
            filtered = before_denoise - len(collected)
            if filtered:
                self.logger.info("记忆去噪 | 过滤 %d 条，保留 %d 轮", filtered, len(collected))
                self.logger.debug(
                    "记忆去噪 | 被过滤问题预览: %s", " / ".join(_q_preview(t) for t in removed_noise),
                )
            else:
                self.logger.info("记忆去噪 | 无低价值轮次，保留 %d 轮", len(collected))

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
                self.logger.info("记忆去重 | 去除 %d 条，保留 %d 轮", dup_removed, len(collected))
                self.logger.debug(
                    "记忆去重 | 被去除问题预览: %s", " / ".join(_q_preview(t) for t in removed_dup),
                )
            else:
                self.logger.info("记忆去重 | 无重复轮次，保留 %d 轮", len(collected))

        return await self._apply_relevance(
            collected, turns,
            current_question=current_question,
            relevance_min_score=relevance_min_score,
            embed_fn=embed_fn,
        )

    @staticmethod
    def _is_low_value_turn(q: str, a: str) -> bool:
        q_s = (q or "").strip()
        a_s = (a or "").strip()

        if len(q_s) <= _LOW_VALUE_Q_MAX_LEN and q_s in _LOW_VALUE_EXACT:
            return True

        # 规则2：以客套短语开头，且去掉前缀后剩余部分无实质内容
        # 用 startswith 避免误杀"好的，谢谢，退款流程是什么？"这类前缀客套后跟实质问题的轮次
        for p in _LOW_VALUE_PATTERNS:
            if q_s.startswith(p):
                remainder = q_s[len(p):].strip().lstrip("，。！, .")
                if not remainder or (
                    not re.search(r'\d', remainder)
                    and not re.search(r'[^\s\W]{4,}', remainder)
                    and len(remainder) < _MIN_MEANINGFUL_LEN
                ):
                    return True
                break

        # 规则3：双短 + Q/A 整体均无实质内容
        # 用词字符总数而非连续长度，避免误删"退款吗？支持"等短但有意义的中文问答；
        # 2-3 个汉字的词语（如"退款"）不足以凑成 4 连续词字符，但总数可达 4。
        if len(q_s) < _MIN_MEANINGFUL_LEN and len(a_s) < _MIN_MEANINGFUL_LEN:
            combined = q_s + a_s
            if (not re.search(r'\d', combined)
                    and len(_WORD_CHAR_RE.findall(combined)) < _SUBSTANCE_MIN_WORD_CHARS):
                return True

        # 规则4：Q+A 总字数 ≤ 30 且无实质内容（数字 or 词字符总数 ≥ 4）
        combined_len = len(q_s) + len(a_s)
        if combined_len <= 30:
            combined = q_s + a_s
            if (not re.search(r'\d', combined)
                    and len(_WORD_CHAR_RE.findall(combined)) < _SUBSTANCE_MIN_WORD_CHARS):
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

