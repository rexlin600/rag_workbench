"""
记忆上下文构建器（无 DB 版本）

原版依赖 AsyncSession 查询数据库，本版本接受已加载好的历史轮次数据。
调用方负责从 DB 查询并传入 turns。
"""
from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field
from difflib import SequenceMatcher
from typing import Any, Callable, Dict, List, Optional, Tuple

from .formatter import format_memory_context

logger = logging.getLogger(__name__)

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

_WORD_CHAR_RE = re.compile(r'[^\s\W]')
_SUBSTANCE_MIN_WORD_CHARS = 4


@dataclass
class MemoryTurn:
    """一轮对话（问答对）"""
    question: str
    answer: str
    timestamp: int = 0  # 用于时序排序，越大越新
    q_id: Optional[int] = None
    a_id: Optional[int] = None


@dataclass
class MemoryContext:
    """构建完成的记忆上下文"""
    memory_text: str = ""
    injected_turns: List[MemoryTurn] = field(default_factory=list)
    summary: Optional[str] = None
    memory_relevance_mode: str = "none"
    memory_turns_injected: int = 0
    memory_tokens: int = 0
    memory_used: bool = False
    memory_reason: str = ""
    memory_summary_preview: Optional[str] = None
    related_top_n_brief: List[Dict[str, Any]] = field(default_factory=list)
    summary_injected: bool = False
    summary_relevance_score: Optional[float] = None
    summary_relevance_mode: str = "none"


class MemoryBuilder:
    """构建记忆上下文（无 DB 版本）

    turns 由调用方从 DB 查询后以 MemoryTurn 列表形式传入。
    embed_fn 是可选的异步嵌入函数 async (texts: list[str]) -> list[list[float]]。
    config 是 MemoryConfig 实例（来自 lite_graph_rag.config.sections）。
    """

    def __init__(
        self,
        turns: List[MemoryTurn],
        config,  # MemoryConfig
        embed_fn: Optional[Callable] = None,
        summary: Optional[str] = None,
    ):
        self._turns = turns
        self._embed_fn = embed_fn
        self._config = config
        self._summary = summary

    async def build(
        self,
        current_question: str = "",
        question_label: str = "当前问题",
    ) -> MemoryContext:
        """构建最终注入 LLM 的记忆上下文。

        返回 MemoryContext 数据类，包含格式化后的文本及统计数据。
        """
        config = self._config
        if not config.enabled:
            logger.info("记忆已关闭，跳过注入")
            return MemoryContext()

        relevance_min_score = config.relevance_min_score

        # 将 MemoryTurn 转为 dict 格式（保持与原始逻辑兼容）
        collected: List[Dict] = [
            {
                "q": t.question,
                "a": t.answer,
                "q_id": t.q_id,
                "a_id": t.a_id,
                "_ts": t.timestamp,
            }
            for t in self._turns
        ]

        # 去噪
        if getattr(config, "denoise_enabled", True):
            removed_noise = [t for t in collected if self._is_low_value_turn(t["q"], t["a"])]
            collected = [t for t in collected if not self._is_low_value_turn(t["q"], t["a"])]
            if removed_noise:
                logger.debug(
                    "[记忆] 去噪详情 | 被过滤问题: %s",
                    " / ".join((t.get("q") or "")[:30].replace("\n", " ") for t in removed_noise),
                )

        logger.info(
            "[记忆] 步骤=低价值过滤，输入=%d轮，过滤后=%d轮",
            len(self._turns), len(collected),
        )

        pre_relevance_count = len(collected)

        # 相关性筛选 + 去重
        related_top_n_data, relevance_mode, after_filter_count = await self._apply_relevance(
            collected,
            config.related_top_n,
            current_question=current_question,
            relevance_min_score=relevance_min_score,
            dedup_threshold=config.dedup_threshold,
            embed_fn=self._embed_fn,
        )

        # 摘要相关性过滤
        filtered_summary, summary_rel_score, summary_relevance_mode = await self._apply_summary_relevance(
            summary=self._summary,
            current_question=current_question,
            relevance_min_score=relevance_min_score,
            embed_fn=self._embed_fn,
        )

        related_top_n = [(t["q"], t["a"]) for t in related_top_n_data]

        logger.debug("[记忆近期对话] 轮数=%d", len(related_top_n_data))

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
        logger.debug("完整 memory_context:\n%s", memory_text[:500] if memory_text else "（空）")

        # 统一相关性模式标签
        mode_labels = []
        if summary_relevance_mode == "embedding" or relevance_mode == "embedding":
            mode_labels.append("向量相似度")
        elif summary_relevance_mode == "sequence" or relevance_mode == "sequence":
            mode_labels.append("字符序列相似度")
        relevance_mode_label = f"{mode_labels[0]}(对比{question_label})" if mode_labels else "无"

        # 会话摘要状态
        if not self._summary or not self._summary.strip():
            summary_status = "无"
        elif filtered_summary:
            if summary_rel_score is not None:
                summary_status = f"保留(分数={summary_rel_score:.2f})"
            else:
                summary_status = "保留"
        else:
            summary_status = "过滤"

        candidate_count = pre_relevance_count

        if not memory_text:
            not_used_reason = "当前问题信息完整，未额外引用历史对话。"
            if candidate_count <= 0:
                not_used_reason = "当前会话暂无可用历史信息。"
            elif after_filter_count <= 0:
                not_used_reason = "历史对话与当前问题关联较弱，本次未引用。"
            logger.info(
                "[记忆] 输出，注入=0轮，原因=%s",
                not_used_reason,
            )
            return MemoryContext(
                memory_text="",
                injected_turns=[],
                summary=self._summary,
                memory_relevance_mode=relevance_mode,
                memory_turns_injected=0,
                memory_tokens=0,
                memory_used=False,
                memory_reason=not_used_reason,
                memory_summary_preview=None,
                related_top_n_brief=related_top_n_brief,
                summary_injected=False,
                summary_relevance_score=summary_rel_score,
                summary_relevance_mode=summary_relevance_mode,
            )

        # 简单 token 估算（不依赖 tokenizer）
        tokens = max(1, len(memory_text) // 3)

        summary_preview_text = self._summary.strip().splitlines()[0][:10] if self._summary and self._summary.strip() else None
        injected_count = len(related_top_n)
        logger.info(
            "[记忆] 输出，注入=%d轮，tokens=%d，摘要=%s，相关性模式=%s",
            injected_count, tokens, summary_status, relevance_mode_label,
        )

        injected_turns = [
            MemoryTurn(
                question=t["q"],
                answer=t["a"],
                q_id=t.get("q_id"),
                a_id=t.get("a_id"),
            )
            for t in related_top_n_data
        ]

        return MemoryContext(
            memory_text=memory_text,
            injected_turns=injected_turns,
            summary=self._summary,
            memory_relevance_mode=relevance_mode,
            memory_turns_injected=injected_count,
            memory_tokens=tokens,
            memory_used=True,
            memory_reason="已结合历史对话补充上下文。",
            memory_summary_preview=(filtered_summary or "").strip()[:120] or None,
            related_top_n_brief=related_top_n_brief,
            summary_injected=bool(filtered_summary),
            summary_relevance_score=summary_rel_score,
            summary_relevance_mode=summary_relevance_mode,
        )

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
                    logger.warning("[记忆摘要相关性] 向量评分失败 已降级为字符相似度 错误=%s", exc)

        if mode == "sequence":
            score = SequenceMatcher(None, current_question.strip(), cleaned_summary).ratio()

        mode_label = "向量相似度" if mode == "embedding" else "字符序列相似度"
        if not quiet:
            action = "过滤" if score < relevance_min_score else "保留"
            logger.debug(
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
        dedup_threshold: float = 1.0,
        embed_fn=None,
        *,
        quiet: bool = False,
    ) -> Tuple[List[Dict], str, int]:
        """对已去噪的轮次做相关性评分、语义过滤和语义去重，返回 (selected_turns, mode, after_filter_count)。"""
        if not current_question or not collected:
            original_count = len(collected)
            if len(collected) > turns:
                collected = collected[-turns:]
                if not quiet:
                    logger.info(
                        "[记忆] 步骤=窗口截取，配置top_n=%d，输入=%d轮，保留最近%d轮，丢弃%d",
                        turns, original_count, len(collected), original_count - len(collected),
                    )
            return collected, "none", len(collected)

        mode = "sequence"
        if embed_fn is not None:
            texts = [current_question.strip()] + [
                (t.get("q") or "").strip()
                for t in collected
            ]
            try:
                embeddings = await embed_fn(texts)
                import numpy as np
                mat = np.array(embeddings, dtype=float)
                norms = np.linalg.norm(mat, axis=1, keepdims=True)
                norms = np.where(norms == 0, 1.0, norms)
                mat_normed = mat / norms
                q_normed = mat_normed[0]
                scores = mat_normed[1:] @ q_normed

                q_text = current_question.strip()
                for i, t in enumerate(collected):
                    vec_sim = float(scores[i])
                    lexical_sim = SequenceMatcher(None, q_text, (t.get("q") or "").strip()).ratio()
                    t["_rel_score"] = vec_sim * 0.7 + lexical_sim * 0.3
                    t["_rel_vec"] = mat_normed[i+1]
                mode = "embedding"
            except Exception as exc:
                logger.warning("embedding 相关性评分失败，回退 SequenceMatcher: %s", exc, exc_info=True)
                embed_fn = None

        if embed_fn is None:
            q = current_question.strip()
            for t in collected:
                t["_rel_score"] = SequenceMatcher(
                    None, q, (t.get("q") or "").strip()
                ).quick_ratio()
            mode = "sequence"

        before_filter = len(collected)
        if relevance_min_score > 0:
            collected = [t for t in collected if t["_rel_score"] >= relevance_min_score]

        after_relevance = len(collected)
        if not quiet:
            mode_label = {
                "embedding": "向量相似度",
                "word_overlap": "词重叠",
                "sequence": "字符序列"
            }.get(mode, mode)
            logger.info(
                "[记忆] 步骤=相关性过滤，模式=%s，策略=当前问题 vs 历史Q，阈值=%.2f，输入=%d轮，过滤后=%d轮",
                mode_label, relevance_min_score, before_filter, after_relevance
            )

        # 语义去重：在相关结果中移除语义重复的（保留较新的）
        if dedup_threshold < 1.0 and len(collected) > 1:
            deduped: List[Dict] = []
            removed_dup_count = 0
            for t in reversed(collected):
                is_dup = False
                for kept in deduped:
                    if "_rel_vec" in t and "_rel_vec" in kept:
                        sim = float(t["_rel_vec"] @ kept["_rel_vec"])
                    else:
                        sim = self._turn_similarity(t, kept)

                    if sim >= dedup_threshold:
                        is_dup = True
                        break
                if not is_dup:
                    deduped.append(t)
                else:
                    removed_dup_count += 1
            collected = list(reversed(deduped))
            if not quiet:
                logger.info(
                    "[记忆] 步骤=语义去重，阈值=%.2f，输入=%d轮，去重后=%d轮，去除%d",
                    dedup_threshold, after_relevance, len(collected), removed_dup_count
                )

        after_filter = len(collected)
        # 数量截取：按相关性排序，取 top N
        if len(collected) > turns:
            original_before_trunc = len(collected)
            selected_idx = sorted(
                range(len(collected)),
                key=lambda i: (collected[i].get("_rel_score", 0), i),
                reverse=True,
            )[:turns]
            selected_idx_sorted = sorted(selected_idx)
            collected = [collected[i] for i in selected_idx_sorted]
            if not quiet:
                logger.info(
                    "[记忆] 步骤=数量截取，配置top_n=%d，输入=%d轮，保留=%d轮",
                    turns, original_before_trunc, len(collected)
                )

        for t in collected:
            t.pop("_rel_vec", None)
        return collected, mode, after_filter

    @staticmethod
    def _is_low_value_turn(q: str, a: str) -> bool:
        q_s = (q or "").strip()
        a_s = (a or "").strip()

        if len(q_s) <= _LOW_VALUE_Q_MAX_LEN and q_s in _LOW_VALUE_EXACT:
            return True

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

        if len(q_s) < _MIN_MEANINGFUL_LEN and len(a_s) < _MIN_MEANINGFUL_LEN:
            combined = q_s + a_s
            if (not re.search(r'\d', combined)
                    and len(_WORD_CHAR_RE.findall(combined)) < _SUBSTANCE_MIN_WORD_CHARS):
                return True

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
