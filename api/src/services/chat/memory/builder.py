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
from src.schemas.configuration.dto.qa_config_sections_dto import MemoryConfig
from src.services.common.base_service import BaseService
from src.services.chat.memory.formatter import format_memory_context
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

# ── word-overlap Dice 系数（全量扫描模式使用）────────────────────────
_STOPWORDS_CJK: frozenset = frozenset("的了是在有和与也都就对于从以到这那个呢吗啊吧哦")
_STOPWORDS_LATIN: frozenset = frozenset({"the", "a", "an", "is", "are", "of", "in", "to", "it"})


def _tokenize_for_overlap(text: str) -> frozenset:
    """CJK unigram+bigram + 拉丁词分词，过滤停用词，返回 frozenset。纯标准库，无新依赖。"""
    text_l = (text or "").lower()
    cjk = re.findall(r"[一-鿿㐀-䶿]", text_l)
    unigrams = [c for c in cjk if c not in _STOPWORDS_CJK]
    bigrams = [
        cjk[i] + cjk[i + 1] for i in range(len(cjk) - 1)
        if cjk[i] not in _STOPWORDS_CJK and cjk[i + 1] not in _STOPWORDS_CJK
    ]
    latin = [w for w in re.findall(r"[a-z0-9]+", text_l)
             if len(w) >= 2 and w not in _STOPWORDS_LATIN]
    return frozenset(unigrams + bigrams + latin)


def _word_overlap_dice(q_tokens: frozenset, cand_tokens: frozenset) -> float:
    """Dice 系数：2|A∩B| / (|A|+|B|)，范围 [0,1]。"""
    if not q_tokens or not cand_tokens:
        return 0.0
    inter = len(q_tokens & cand_tokens)
    return 2.0 * inter / (len(q_tokens) + len(cand_tokens))


class MemoryBuilder(BaseService):
    """构建记忆上下文"""

    def __init__(self, session: AsyncSession):
        super().__init__(session)

    async def load_context_for_rewrite(
        self,
        session_id: int,
        memory_config: MemoryConfig,
        current_question: str = "",
        embed_fn=None,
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
        denoised_turns, _, _, _ = await self._load_related_top_n(
            session_id,
            memory_config.related_top_n,
            denoise=memory_config.denoise_enabled,
            dedup_threshold=memory_config.dedup_threshold,
            current_question="",
        )

        filtered_summary, _summary_score, _summary_mode = await self._apply_summary_relevance(
            summary=summary,
            current_question=current_question,
            relevance_min_score=getattr(memory_config, "relevance_min_score", 0.0),
            embed_fn=embed_fn,
            quiet=True,
        )
        filtered_turns, _rewrite_relevance_mode, _ = await self._apply_relevance(
            denoised_turns,
            memory_config.related_top_n,
            current_question=current_question,
            relevance_min_score=getattr(memory_config, "relevance_min_score", 0.0),
            embed_fn=embed_fn,
            quiet=True,
        )
        recent_pairs = [(t["q"], t["a"]) for t in filtered_turns]
        memory_text_for_rewrite = format_memory_context(filtered_summary, recent_pairs)
        return summary, denoised_turns, memory_text_for_rewrite

    async def build(
        self,
        session_id: int,
        memory_config: MemoryConfig,
        answer_llm: LLMConfig,
        current_question: str = "",
        embed_fn=None,
        preloaded: Optional[Tuple[Optional[str], List[Dict]]] = None,
        question_label: str = "当前问题",
    ) -> tuple[str, Dict[str, object]]:
        """构建最终注入 LLM 的记忆上下文。

        preloaded: 若提供 (summary, denoised_turns)，跳过 DB 加载和去噪去重阶段，
        直接对预加载轮次做相关性评分（用于"先重写后评分"的两阶段流程）。
        """
        if not memory_config.enabled:
            self.logger.info("记忆已关闭，跳过注入")
            return "", {"memory_tokens": 0}

        full_scan = getattr(memory_config, 'session_history_scan_enabled', False)
        max_messages = getattr(memory_config, 'session_history_max_messages', 2000)
        relevance_min_score = getattr(memory_config, "relevance_min_score", 0.0)

        # 关键：full_scan 时忽略预加载数据（preloaded 来自窗口查询，范围不足）
        if full_scan and preloaded is not None:
            preloaded = None

        if preloaded is not None:
            # 两阶段流程：使用外部传入的已去噪数据，只做相关性评分
            summary, preloaded_turns = preloaded
            self.logger.debug("[记忆摘要] 是否存在=%s 来源=预加载", "是" if summary and summary.strip() else "否")
            related_top_n_data, relevance_mode, after_filter_count = await self._apply_relevance(
                preloaded_turns,
                memory_config.related_top_n,
                current_question=current_question,
                relevance_min_score=relevance_min_score,
                embed_fn=embed_fn,
                full_scan=full_scan,
            )
            candidate_count = len(preloaded_turns)
        else:
            # 单阶段流程：完整执行（向下兼容，full_scan 也走此路径）
            summary = None
            stmt = select(ChatSession).where(ChatSession.id == session_id)
            stmt = self.filter_not_deleted(stmt, ChatSession)
            session_row = (await self.session.execute(stmt)).scalar_one_or_none()
            if session_row:
                summary = session_row.summary
            self.logger.debug("[记忆摘要] 是否存在=%s 来源=会话", "是" if summary and summary.strip() else "否")

            related_top_n_data, relevance_mode, after_filter_count, candidate_count = await self._load_related_top_n(
                session_id,
                memory_config.related_top_n,
                denoise=memory_config.denoise_enabled,
                dedup_threshold=memory_config.dedup_threshold,
                current_question=current_question,
                relevance_min_score=relevance_min_score,
                embed_fn=embed_fn,
                full_scan=full_scan,
                max_messages=max_messages,
            )

        filtered_summary, summary_rel_score, summary_relevance_mode = await self._apply_summary_relevance(
            summary=summary,
            current_question=current_question,
            relevance_min_score=getattr(memory_config, "relevance_min_score", 0.0),
            embed_fn=embed_fn,
        )
        related_top_n = [(t["q"], t["a"]) for t in related_top_n_data]

        self.logger.debug("[记忆近期对话] 轮数=%d", len(related_top_n_data))

        def _first_line_preview(text: Optional[str]) -> str:
            if not text:
                return ""
            lines = text.strip().splitlines()
            if not lines:
                return ""
            return lines[0][:10]

        related_top_n_brief = [
            {
                "q_id": t.get("q_id"),
                "a_id": t.get("a_id"),
                "q_preview": _first_line_preview(t.get("q")),
                "a_preview": _first_line_preview(t.get("a")),
                "rel_score": round(t["_rel_score"], 2) if "_rel_score" in t else None,
            }
            for t in related_top_n_data
        ]

        memory_text = format_memory_context(filtered_summary, related_top_n)
        self.logger.debug("完整 memory_context:\n%s", memory_text[:500] if memory_text else "（空）")

        # ── 统一相关性模式标签 ──
        mode_labels = []
        if summary_relevance_mode == "embedding" or relevance_mode == "embedding":
            mode_labels.append("向量相似度")
        elif summary_relevance_mode == "sequence" or relevance_mode == "sequence":
            mode_labels.append("字符序列相似度")
        relevance_mode_label = f"{mode_labels[0]}(对比{question_label})" if mode_labels else "无"

        # ── 会话摘要状态 ──
        if not summary or not summary.strip():
            summary_status = "无"
        elif filtered_summary:
            if summary_rel_score is not None:
                summary_status = f"保留(分数={summary_rel_score:.2f})"
            else:
                summary_status = "保留"
        else:
            summary_status = "过滤"

        if not memory_text:
            not_used_reason = "当前问题信息完整，未额外引用历史对话。"
            if candidate_count <= 0:
                not_used_reason = "当前会话暂无可用历史信息。"
            elif after_filter_count <= 0:
                not_used_reason = "历史对话与当前问题关联较弱，本次未引用。"
            self.logger.info(
                "[记忆构建完成] 是否注入=否 相关性模式=%s 会话摘要=%s 候选轮次=%d 阈值(%.2f)过滤后=%d 最终注入=%d",
                relevance_mode_label, summary_status,
                candidate_count, relevance_min_score, after_filter_count, len(related_top_n),
            )
            return "", {
                "memory_tokens": 0,
                "summary_preview": None,
                "related_top_n": related_top_n_brief,
                "memory_relevance_mode": relevance_mode,
                "memory_related_injected": 0,
                "memory_used": False,
                "memory_reason": not_used_reason,
                "memory_summary_preview": None,
                "memory_recent_turns_preview": related_top_n_brief[:3],
                "summary_injected": False,
                "summary_relevance_score": summary_rel_score,
                "summary_relevance_mode": summary_relevance_mode,
            }

        tokens = count_llm_tokens(memory_text, answer_llm.provider, answer_llm.model_name)

        def _safe_count(text: str) -> int:
            if not text:
                return 0
            try:
                return count_llm_tokens(text, answer_llm.provider, answer_llm.model_name)
            except Exception:
                return len(text) // 3

        summary_block = format_memory_context(filtered_summary, [])
        recent_block = format_memory_context(None, related_top_n)

        summary_tokens = _safe_count(summary_block)
        recent_tokens = _safe_count(recent_block)
        total_tokens = tokens or 0

        summary_preview_text = summary.strip().splitlines()[0][:10] if summary and summary.strip() else None
        injected_count = len(related_top_n)
        if total_tokens > 0:
            summary_pct = summary_tokens / total_tokens * 100
            recent_pct = recent_tokens / total_tokens * 100
            self.logger.info(
                "[记忆构建完成] 是否注入=是 相关性模式=%s 会话摘要=%s 候选轮次=%d 阈值(%.2f)过滤后=%d 最终注入=%d 总tokens=%d 会话摘要占比=%.1f 对话占比=%.1f",
                relevance_mode_label, summary_status,
                candidate_count, relevance_min_score, after_filter_count, injected_count,
                total_tokens, summary_pct, recent_pct,
            )
        else:
            self.logger.info(
                "[记忆构建完成] 是否注入=是 相关性模式=%s 会话摘要=%s 候选轮次=%d 阈值(%.2f)过滤后=%d 最终注入=%d",
                relevance_mode_label, summary_status,
                candidate_count, relevance_min_score, after_filter_count, injected_count,
            )

        return memory_text, {
            "memory_tokens": tokens,
            "summary_preview": summary_preview_text if filtered_summary else None,
            "related_top_n": related_top_n_brief,
            "memory_relevance_mode": relevance_mode,
            "memory_related_injected": injected_count,
            "memory_used": True,
            "memory_reason": "已结合历史对话补充上下文。",
            "memory_summary_preview": (filtered_summary or "").strip()[:120] or None,
            "memory_recent_turns_preview": related_top_n_brief[:3],
            "summary_injected": bool(filtered_summary),
            "summary_relevance_score": summary_rel_score,
            "summary_relevance_mode": summary_relevance_mode,
        }

    async def _apply_summary_relevance(
        self,
        summary: Optional[str],
        current_question: str = "",
        relevance_min_score: float = 0.0,
        embed_fn=None,
        *,
        quiet: bool = False,
    ) -> Tuple[Optional[str], Optional[float], str]:
        """对会话摘要做相关性评分，返回 (filtered_summary, score, mode)。"""
        if not summary or not summary.strip():
            return None, None, "none"

        cleaned_summary = summary.strip()
        if not current_question:
            return cleaned_summary, None, "none"

        mode = "sequence"
        score = 0.0
        if embed_fn is not None:
            try:
                embeddings = await embed_fn([current_question.strip(), cleaned_summary])
                import numpy as np

                mat = np.array(embeddings, dtype=float)
                norms = np.linalg.norm(mat, axis=1, keepdims=True)
                norms = np.where(norms == 0, 1.0, norms)
                mat_normed = mat / norms
                score = float(mat_normed[0] @ mat_normed[1])
                mode = "embedding"
            except Exception as exc:
                if not quiet:
                    self.logger.warning("[记忆摘要相关性] 向量评分失败 已降级为字符相似度 错误=%s", exc)

        if mode == "sequence":
            score = SequenceMatcher(None, current_question.strip(), cleaned_summary).ratio()

        mode_label = "向量相似度" if mode == "embedding" else "字符序列相似度"
        if not quiet:
            action = "过滤" if score < relevance_min_score else "保留"
            self.logger.debug(
                "[记忆摘要相关性] 结果=%s 模式=%s 分数=%.2f 阈值=%.2f",
                action, mode_label, score, relevance_min_score,
            )

        if score < relevance_min_score:
            return None, score, mode

        return cleaned_summary, score, mode

    async def _apply_relevance(
        self,
        collected: List[Dict],
        turns: int,
        current_question: str = "",
        relevance_min_score: float = 0.0,
        embed_fn=None,
        *,
        quiet: bool = False,
        full_scan: bool = False,
    ) -> Tuple[List[Dict], str, int]:
        """对已去噪去重的轮次做相关性评分和筛选，返回 (selected_turns, mode, after_filter_count)。"""
        if not current_question or not collected:
            original_count = len(collected)
            if len(collected) > turns:
                collected = collected[-turns:]
                if not quiet:
                    self.logger.info(
                        "[记忆窗口] 去重后=%d 按时序保留最近%d轮(超出recent_turns配置则丢弃旧轮) 候选=%d",
                        original_count, turns, len(collected),
                    )
            return collected, "none", len(collected)

        # P1-1 优化：候选数 ≤ turns 且无阈值过滤，跳过评分直接返回（全量扫描时不跳过）
        if not full_scan and len(collected) <= turns and relevance_min_score == 0:
            if not quiet:
                self.logger.debug("[记忆相关性] 是否跳过=是 原因=候选未超上限且无阈值")
            return collected, "none", len(collected)

        mode = "sequence"
        # full_scan 固定使用 word-overlap Dice，跳过 embedding（避免对千条历史文本发起嵌入请求）
        if embed_fn is not None and not full_scan:
            # P1-3：只用 Q 做相关性评分（历史问题语义 vs 当前问题语义更直接，避免 A 端噪声）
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
            except Exception as exc:
                self.logger.warning("embedding 相关性评分失败，回退 SequenceMatcher: %s", exc, exc_info=True)
                embed_fn = None

        if embed_fn is None or full_scan:
            q = current_question.strip()
            if full_scan:
                # 全量扫描时用 word-overlap Dice（SequenceMatcher 对大候选集效率差）
                q_tokens = _tokenize_for_overlap(q)
                for t in collected:
                    q_score = _word_overlap_dice(q_tokens, _tokenize_for_overlap(t.get("q") or ""))
                    a_score = _word_overlap_dice(q_tokens, _tokenize_for_overlap((t.get("a") or "")[:300]))
                    t["_rel_score"] = q_score * 0.7 + a_score * 0.3
                mode = "word_overlap"
            else:
                for t in collected:
                    t["_rel_score"] = SequenceMatcher(
                        None, q, (t.get("q") or "").strip()
                    ).quick_ratio()
                mode = "sequence"

        before_filter = len(collected)
        if relevance_min_score > 0:
            collected = [t for t in collected if t["_rel_score"] >= relevance_min_score]
        after_filter = len(collected)

        if len(collected) > turns:
            selected_idx = sorted(
                range(len(collected)),
                key=lambda i: (collected[i]["_rel_score"], i),
                reverse=True,
            )[:turns]
            selected_idx_sorted = sorted(selected_idx)
            collected = [collected[i] for i in selected_idx_sorted]

        mode_label = {"embedding": "向量相似度", "word_overlap": "词重叠"}.get(mode, "字符序列相似度")
        if not quiet:
            self.logger.debug(
                "[记忆相关性] 模式=%s 候选轮数=%d 阈值(%.2f)过滤后=%d 最终轮数=%d",
                mode_label,
                before_filter,
                relevance_min_score,
                after_filter,
                len(collected),
            )

        for t in collected:
            t.pop("_rel_score", None)
        return collected, mode, after_filter

    async def _load_related_top_n(
        self,
        session_id: int,
        turns: int,
        denoise: bool = True,
        dedup_threshold: float = 0.85,
        current_question: str = "",
        relevance_min_score: float = 0.0,
        embed_fn=None,
        full_scan: bool = False,
        max_messages: int = 2000,
    ) -> Tuple[List[Dict[str, Optional[str]]], str, int, int]:
        """加载、去噪、去重后调用 _apply_relevance 做相关性筛选，返回 (turns, mode, after_filter_count, pre_relevance_count)。"""
        if turns <= 0:
            return [], "none", 0, 0

        # 全量扫描时突破窗口限制；否则多读一些以便去噪/去重后仍能凑够 turns 轮
        limit = max_messages if full_scan else max(turns * 6, 24)
        stmt = (
            select(Message)
            .where(Message.session_id == session_id, Message.deleted_flag == False)
            .order_by(Message.id.desc())
            .limit(limit)
        )
        result = await self.session.execute(stmt)
        rows = result.scalars().all()
        if not rows:
            return [], "none", 0, 0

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

        after_read = len(collected)
        self.logger.debug(
            "记忆流水线 | 问题预览: %s", " / ".join(_q_preview(t) for t in collected[:3]) or "无",
        )

        # ── 去噪：过滤低价值轮次（先过滤，再去重）──
        if denoise:
            removed_noise = [t for t in collected if self._is_low_value_turn(t["q"], t["a"])]
            collected = [t for t in collected if not self._is_low_value_turn(t["q"], t["a"])]
            self.logger.debug(
                "记忆去噪 | 被过滤问题预览: %s", " / ".join(_q_preview(t) for t in removed_noise),
            )

        after_denoise = len(collected)

        # ── 去重：Q+A 联合相似度，保留更新的轮次 ──
        # full_scan 时跳过去重：候选集可达数千轮，SequenceMatcher O(n²) 会严重阻塞请求
        if not full_scan and dedup_threshold < 1.0 and len(collected) > 1:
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
            self.logger.debug(
                "记忆去重 | 被去除问题预览: %s", " / ".join(_q_preview(t) for t in removed_dup),
            )

        limit_desc = f"全量扫描上限{limit}" if full_scan else f"轮数上限{turns}×6,最少24"
        self.logger.info(
            "[记忆预处理] 预读=%d条原始消息(问答各一条,%s) 配对=%d轮问答 去噪后=%d轮 去重后=%d轮",
            limit, limit_desc,
            after_read,
            after_denoise,
            len(collected),
        )

        pre_relevance_count = len(collected)
        selected, mode, after_filter = await self._apply_relevance(
            collected, turns,
            current_question=current_question,
            relevance_min_score=relevance_min_score,
            embed_fn=embed_fn,
            full_scan=full_scan,
        )
        return selected, mode, after_filter, pre_relevance_count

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
