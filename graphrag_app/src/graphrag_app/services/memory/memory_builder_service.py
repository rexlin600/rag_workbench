"""
记忆上下文构建器
"""
from __future__ import annotations

import asyncio
import re
from difflib import SequenceMatcher
from typing import Dict, List, Optional, Tuple

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from graphrag_app.models.chat_session import ChatSession
from graphrag_app.models.message import Message
from graphrag_app.schemas.configuration.dto.qa_config_sections_dto import MemoryConfig
from graphrag_app.services.base_service import BaseService
from graphrag_app.schemas.common.runtime_config import LLMRuntimeConfig
from graphrag_app.utils.memory_format_util import format_memory_context
from graphrag_app.engine.tokenizer import count_llm_tokens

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


class MemoryBuilderService(BaseService):
    """构建记忆上下文"""

    def __init__(self, session: AsyncSession):
        super().__init__(session)

    @staticmethod
    def _detect_coreference_need(question: str) -> bool:
        """检测问题是否含代词/指代词，需要历史上下文做消解。纯规则，无 LLM 调用。"""
        _COREFERENCE_PATTERNS = (
            r'[它这他她其该此][^，。！？\s]',   # 代词紧跟非标点内容
            r'这个|那个|这些|那些|其中|其他',
            r'上述|前面提到|之前说的|刚才|上一个|上面说',
            r'继续.{0,4}说|接着.{0,4}说|再说一下|还有.{0,6}呢|然后.{0,6}呢',
            r'^(是什么|怎么|为什么|如何|有哪些)[^，。！？]{0,15}$',  # 省略主语短问句
        )
        q = question.strip()
        for pattern in _COREFERENCE_PATTERNS:
            if re.search(pattern, q):
                return True
        return False

    async def load_context_for_rewrite(
        self,
        session_id: int,
        memory_config: MemoryConfig,
        current_question: str = "",
        embed_fn=None,
        collection_name: Optional[str] = None,
    ) -> Tuple[Optional[str], List[Dict], str]:
        """Phase 1（重写前）：三层门控后决定是否注入最近 1 轮历史作为重写上下文。

        Gate 1（代词检测）：问题无代词/指代词时直接跳过注入，走独立重写路径。
        Gate 2（相关性验证）：最近历史与当前问题相似度不足时跳过注入。
        两层门控均通过时才注入 1 轮历史，由重写 LLM 完成指代消解。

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
            scan_limit_turns=memory_config.scan_limit_turns,
            dedup_threshold=memory_config.dedup_threshold,
            current_question="",
            collection_name=collection_name,
        )

        if not denoised_turns:
            return summary, denoised_turns, ""

        # Gate 1：代词/指代消解检测——问题无指代词则无需历史，走独立重写
        if getattr(memory_config, "coreference_detection_enabled", True) and current_question:
            if not self._detect_coreference_need(current_question):
                self.logger.debug(
                    "[Phase 1] Gate 1 通过，问题无代词/指代，跳过重写上下文注入 问题=%r",
                    current_question[:40],
                )
                return summary, denoised_turns, ""

        # Gate 2：重写上下文相关性验证——历史与当前问题相似度不足则跳过注入
        recent_turns = denoised_turns[-1:]
        if recent_turns and embed_fn is not None and current_question:
            rewrite_context_min = getattr(memory_config, "rewrite_context_min_score", 0.3)
            try:
                recent_q = (recent_turns[0].get("q") or "").strip()
                if recent_q:
                    import numpy as np
                    embeddings = await embed_fn([current_question.strip(), recent_q])
                    mat = np.array(embeddings, dtype=float)
                    norms = np.linalg.norm(mat, axis=1, keepdims=True)
                    norms = np.where(norms == 0, 1.0, norms)
                    mat = mat / norms
                    score = float(mat[0] @ mat[1])
                    if score < rewrite_context_min:
                        self.logger.info(
                            "[Phase 1] Gate 2 最近历史与当前问题不相关 score=%.3f < %.2f，跳过重写上下文注入",
                            score, rewrite_context_min,
                        )
                        return summary, denoised_turns, ""
                    self.logger.debug(
                        "[Phase 1] Gate 2 通过 score=%.3f >= %.2f，注入重写上下文",
                        score, rewrite_context_min,
                    )
            except Exception as exc:
                self.logger.warning("[Phase 1] Gate 2 相关性检测失败，降级跳过注入: %s", exc)
                return summary, denoised_turns, ""

        # 两层门控通过：注入最近 1 轮 Q&A 供重写 LLM 做指代消解
        recent_pairs = [(t["q"], t["a"]) for t in recent_turns]
        memory_text_for_rewrite = format_memory_context(None, recent_pairs)
        self.logger.debug(
            "[Phase 1] 注入重写上下文 历史轮次=%d 问题=%r",
            len(recent_pairs), current_question[:40],
        )
        return summary, denoised_turns, memory_text_for_rewrite

    async def build(
        self,
        session_id: int,
        memory_config: MemoryConfig,
        answer_llm: LLMRuntimeConfig,
        current_question: str = "",
        embed_fn=None,
        preloaded: Optional[Tuple[Optional[str], List[Dict]]] = None,
        question_label: str = "当前问题",
        collection_name: Optional[str] = None,
    ) -> tuple[str, Dict[str, object]]:
        """构建最终注入 LLM 的记忆上下文。

        preloaded: 若提供 (summary, denoised_turns)，跳过 DB 加载和去噪去重阶段，
        直接对预加载轮次做相关性评分（用于"先重写后评分"的两阶段流程）。
        """
        if not memory_config.enabled:
            self.logger.info("记忆已关闭，跳过注入")
            return "", {"memory_tokens": 0}

        relevance_min_score = memory_config.relevance_min_score

        if preloaded is not None:
            # 两阶段流程：使用外部传入的已去噪数据，两次 embed 调用并行执行
            summary, preloaded_turns = preloaded
            candidate_count = len(preloaded_turns)
            self.logger.debug("[记忆摘要] 是否存在=%s 来源=预加载", "是" if summary and summary.strip() else "否")
            (related_top_n_data, relevance_mode, after_filter_count), (filtered_summary, summary_rel_score, summary_relevance_mode) = (
                await asyncio.gather(
                    self._apply_relevance(
                        preloaded_turns,
                        memory_config.related_top_n,
                        current_question=current_question,
                        relevance_min_score=relevance_min_score,
                        dedup_threshold=memory_config.dedup_threshold,
                        embed_fn=embed_fn,
                    ),
                    self._apply_summary_relevance(
                        summary=summary,
                        current_question=current_question,
                        relevance_min_score=relevance_min_score,
                        embed_fn=embed_fn,
                    ),
                )
            )
        else:
            # 单阶段流程：完整执行
            _preloaded_summary_result = None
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
                scan_limit_turns=memory_config.scan_limit_turns,
                dedup_threshold=memory_config.dedup_threshold,
                current_question=current_question,
                relevance_min_score=relevance_min_score,
                embed_fn=embed_fn,
                collection_name=collection_name,
            )

            # 单阶段路径：需要单独调用 _apply_summary_relevance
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

        # 答案上下文只注入近期相关 Q&A 轮次，不注入摘要
        # 摘要为压缩信息，存在失真风险（如之前错误回答被归纳进摘要）；
        # 检索内容是第一信源，摘要不应干预答案生成方向
        memory_text = format_memory_context(None, related_top_n)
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
                "[记忆] 输出，注入=0轮，原因=%s",
                not_used_reason,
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

        tokens = count_llm_tokens(
            memory_text,
            answer_llm.provider,
            answer_llm.model_name,
            answer_llm.tokenizer_path,
        )

        def _safe_count(text: str) -> int:
            if not text:
                return 0
            try:
                return count_llm_tokens(
                    text,
                    answer_llm.provider,
                    answer_llm.model_name,
                    answer_llm.tokenizer_path,
                )
            except Exception:
                return len(text) // 3

        summary_block = format_memory_context(filtered_summary, [])
        recent_block = format_memory_context(None, related_top_n)

        summary_tokens = _safe_count(summary_block)
        recent_tokens = _safe_count(recent_block)
        total_tokens = tokens or 0

        summary_preview_text = summary.strip().splitlines()[0][:10] if summary and summary.strip() else None
        injected_count = len(related_top_n)
        self.logger.info(
            "[记忆] 输出，注入=%d轮，tokens=%d，摘要=%s，相关性模式=%s",
            injected_count, total_tokens or 0, summary_status, relevance_mode_label,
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
                    self.logger.info(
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
                self.logger.warning("embedding 相关性评分失败，回退 SequenceMatcher: %s", exc, exc_info=True)
                embed_fn = None

        if embed_fn is None:
            q = current_question.strip()
            for t in collected:
                t["_rel_score"] = SequenceMatcher(
                    None, q, (t.get("q") or "").strip()
                ).quick_ratio()
            mode = "sequence"

        before_filter = len(collected)
        # 1. 语义过滤：丢弃不相关的
        if relevance_min_score > 0:
            collected = [t for t in collected if t["_rel_score"] >= relevance_min_score]

        after_relevance = len(collected)
        if not quiet:
            mode_label = {
                "embedding": "向量相似度",
                "word_overlap": "词重叠",
                "sequence": "字符序列"
            }.get(mode, mode)
            self.logger.info(
                "[记忆] 步骤=相关性过滤，模式=%s，策略=当前问题 vs 历史Q，阈值=%.2f，输入=%d轮，过滤后=%d轮",
                mode_label, relevance_min_score, before_filter, after_relevance
            )

        # 2. 语义去重：在相关结果中移除语义重复的（保留较新的）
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
                self.logger.info(
                    "[记忆] 步骤=语义去重，阈值=%.2f，输入=%d轮，去重后=%d轮，去除%d",
                    dedup_threshold, after_relevance, len(collected), removed_dup_count
                )

        after_filter = len(collected)
        # 3. 数量截取：按相关性排序，取 top N
        if len(collected) > turns:
            original_before_trunc = len(collected)
            selected_idx = sorted(
                range(len(collected)),
                key=lambda i: (collected[i]["_rel_score"], i),
                reverse=True,
            )[:turns]
            selected_idx_sorted = sorted(selected_idx)
            collected = [collected[i] for i in selected_idx_sorted]
            if not quiet:
                self.logger.info(
                    "[记忆] 步骤=数量截取，配置top_n=%d，输入=%d轮，保留=%d轮",
                    turns, original_before_trunc, len(collected)
                )

        for t in collected:
            t.pop("_rel_score", None)
            t.pop("_rel_vec", None)
        return collected, mode, after_filter

    async def _load_related_top_n(
        self,
        session_id: int,
        turns: int,
        scan_limit_turns: int = 5,
        dedup_threshold: float = 0.9,
        current_question: str = "",
        relevance_min_score: float = 0.0,
        embed_fn=None,
        collection_name: Optional[str] = None,
    ) -> Tuple[List[Dict[str, Optional[str]]], str, int, int]:
        """加载、去噪、去重后调用 _apply_relevance 做相关性筛选，返回 (turns, mode, after_filter_count, pre_relevance_count)。"""
        if turns <= 0:
            return [], "none", 0, 0

        limit = max(scan_limit_turns * 2, 4)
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
        pending_answer_collection: Optional[str] = None
        cross_collection_skipped = 0

        for msg in rows:
            role = (msg.role or "").lower()
            if role == "assistant" and pending_answer is None:
                pending_answer = msg.content
                pending_answer_id = msg.id
                # 从 statistics_data 提取当时回答关联的知识库
                stats = msg.statistics_data if isinstance(msg.statistics_data, dict) else {}
                pending_answer_collection = stats.get("collection_name")
                continue
            if role == "user":
                # 跳过最新一条未匹配到回答的用户问题（通常是当前问题）
                if pending_answer is None:
                    continue
                # 知识库隔离：跳过与当前知识库不匹配的历史轮次
                # 仅当双方都有 collection_name 时才做隔离（旧消息无此字段时兼容保留）
                if (collection_name
                        and pending_answer_collection
                        and pending_answer_collection != collection_name):
                    cross_collection_skipped += 1
                    pending_answer = None
                    pending_answer_id = None
                    pending_answer_collection = None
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
                pending_answer_collection = None

        collected.reverse()  # 恢复时间正序

        def _q_preview(turn: Dict) -> str:
            return (turn.get("q") or "")[:30].replace("\n", " ")

        after_read = len(collected)

        self.logger.info(
            "[记忆] 步骤=历史加载，扫描上限=%d轮，预读=%d条消息(每轮含1问+1答)，配对成功=%d轮，跨知识库过滤=%d轮",
            scan_limit_turns, limit, after_read, cross_collection_skipped,
        )

        # ── 去噪：过滤低价值轮次 ──
        removed_noise = [t for t in collected if self._is_low_value_turn(t["q"], t["a"])]
        collected = [t for t in collected if not self._is_low_value_turn(t["q"], t["a"])]
        if removed_noise:
            self.logger.debug(
                "[记忆] 去噪详情 | 被过滤问题: %s", " / ".join(_q_preview(t) for t in removed_noise),
            )

        after_denoise = len(collected)
        self.logger.info(
            "[记忆] 步骤=低价值过滤，规则=去除寒暄/确认/口头反馈，输入=%d轮，过滤后=%d轮，去除%d",
            after_read, after_denoise, after_read - after_denoise,
        )

        pre_relevance_count = len(collected)
        selected, mode, after_filter = await self._apply_relevance(
            collected, turns,
            current_question=current_question,
            relevance_min_score=relevance_min_score,
            dedup_threshold=dedup_threshold,
            embed_fn=embed_fn,
        )
        return selected, mode, after_filter, pre_relevance_count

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

        # 规则3：双短 + Q/A 整体均无实质内容
        if len(q_s) < _MIN_MEANINGFUL_LEN and len(a_s) < _MIN_MEANINGFUL_LEN:
            combined = q_s + a_s
            if (not re.search(r'\d', combined)
                    and len(_WORD_CHAR_RE.findall(combined)) < _SUBSTANCE_MIN_WORD_CHARS):
                return True

        # 规则4：Q+A 总字数 <= 30 且无实质内容（数字 or 词字符总数 >= 4）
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
