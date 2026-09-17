"""
记忆上下文构建器
"""
from __future__ import annotations

import asyncio
from difflib import SequenceMatcher
from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from rag_workbench.engine.tokenizer import count_llm_tokens
from rag_workbench.rag.models.chat_session import ChatSession
from rag_workbench.rag.models.message import Message
from rag_workbench.schemas.common.runtime_config import LLMRuntimeConfig
from rag_workbench.schemas.configuration.dto.qa_config_sections_dto import MemoryConfig
from rag_workbench.services.base_service import BaseService
from rag_workbench.utils.memory_format_util import format_memory_context


class MemoryBuilderService(BaseService):
    """构建记忆上下文"""

    def __init__(self, session: AsyncSession):
        super().__init__(session)

    async def extract_short_term_memory_for_rewrite(
        self,
        session_id: int,
        memory_config: MemoryConfig,
        current_question: str = "",
        embed_fn=None,
        collection_name: Optional[str] = None,
    ) -> Tuple[Optional[str], List[Dict], str]:
        """Phase 1（重写前）：为重写器准备历史上下文。

        将最近 N 轮历史提供给检索规划 LLM，由其生成离开对话也能检索的查询。

        返回: (summary, configured_turns, memory_text_for_rewrite)
        """
        # 1. 读取会话摘要（长期记忆）
        summary = None
        stmt = select(ChatSession).where(ChatSession.id == session_id)
        stmt = self.filter_not_deleted(stmt, ChatSession)
        session_row = (await self.session.execute(stmt)).scalar_one_or_none()
        if session_row:
            summary = session_row.summary

        # 2. 严格按业务配置的轮数加载历史。
        from rag_workbench.rag.services.memory.stm_assembler import stm_tail_turns_of

        configured_turns = stm_tail_turns_of(memory_config)
        configured_history_turns, _, _, _ = await self._extract_short_term_memory(
            session_id,
            configured_turns,
            scan_limit_turns=configured_turns,
            dedup_threshold=memory_config.dedup_threshold,
            current_question="",
            collection_name=collection_name,
        )

        from rag_workbench.rag.services.memory.stm_assembler import (
            build_planner_rewrite_context,
            memory_token_budget_of,
        )

        memory_text_for_rewrite = build_planner_rewrite_context(
            configured_history_turns or [],
            summary,
            stm_tail_turns_of(memory_config),
            memory_token_budget_of(memory_config),
        )
        self.logger.debug(
            "[预加载记忆] 规划上下文 配置轮次=%d 问题=%r",
            len(configured_history_turns or []), current_question[:40],
        )
        return summary, configured_history_turns, memory_text_for_rewrite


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

        preloaded: 若提供 (summary, configured_turns)，跳过 DB 加载阶段，
        直接对预加载轮次做相关性评分（用于"先重写后评分"的两阶段流程）。
        """
        if not memory_config.enabled:
            self.logger.info("记忆已关闭，跳过注入")
            return "", {"memory_tokens": 0}

        relevance_min_score = memory_config.relevance_min_score

        if preloaded is not None:
            # 两阶段流程：使用外部传入的配置轮次，两次 embed 调用并行执行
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

            from rag_workbench.rag.services.memory.stm_assembler import stm_tail_turns_of

            configured_turns = stm_tail_turns_of(memory_config)
            related_top_n_data, relevance_mode, after_filter_count, candidate_count = await self._extract_short_term_memory(
                session_id,
                configured_turns,
                scan_limit_turns=configured_turns,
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

        def _first_line_preview(text: Optional[str], limit: int = 200) -> str:
            if not text:
                return ""
            stripped = text.strip()
            if not stripped:
                return ""
            first = stripped.splitlines()[0]
            return first if len(first) <= limit else first[:limit] + "…"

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

        _safe_count(summary_block)
        _safe_count(recent_block)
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
            "memory_summary_preview": (filtered_summary or "").strip()[:2000] or None,
            "memory_recent_turns_preview": related_top_n_brief,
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
        """对配置轮次做相关性评分和去重，返回 (selected_turns, mode, after_filter_count)。"""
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

    async def _extract_short_term_memory(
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
        """加载配置轮次后调用 _apply_relevance，返回 (turns, mode, after_filter_count, pre_relevance_count)。"""
        if turns <= 0:
            return [], "none", 0, 0

        limit = max(scan_limit_turns * 2, 4)
        stmt = (
            select(Message)
            .where(Message.session_id == session_id, Message.deleted_flag.is_(False))
            .order_by(Message.id.desc())
            .limit(limit)
        )
        result = await self.session.execute(stmt)
        rows = result.scalars().all()
        if not rows:
            return [], "none", 0, 0

        collected: List[Dict[str, Any]] = []
        identified: Dict[str, Dict[str, Message]] = {}
        legacy_rows: List[Message] = []
        cross_collection_skipped = 0

        def _identity_value(value: Any) -> Optional[str]:
            if value is None or "Mock" in type(value).__name__:
                return None
            text = str(value).strip()
            return text or None

        for msg in rows:
            turn_id = _identity_value(getattr(msg, "turn_id", None))
            if turn_id:
                role = (msg.role or "").lower()
                if role in {"user", "assistant"}:
                    identified.setdefault(turn_id, {})[role] = msg
            else:
                legacy_rows.append(msg)

        for turn_id, pair in identified.items():
            user_msg = pair.get("user")
            assistant_msg = pair.get("assistant")
            if not user_msg or not assistant_msg:
                continue
            reply_to = getattr(assistant_msg, "reply_to_message_id", None)
            if "Mock" in type(reply_to).__name__:
                reply_to = None
            if reply_to is not None and int(reply_to) != int(user_msg.id):
                self.logger.warning(
                    "[记忆] 跳过 reply_to 不匹配的 turn turn_id=%s q_id=%s a_id=%s",
                    turn_id,
                    user_msg.id,
                    assistant_msg.id,
                )
                continue
            rating = getattr(assistant_msg, "rating", None)
            if rating is False:
                continue
            stats = (
                assistant_msg.statistics_data
                if isinstance(assistant_msg.statistics_data, dict)
                else {}
            )
            answer_collection = stats.get("collection_name")
            if collection_name and answer_collection and answer_collection != collection_name:
                cross_collection_skipped += 1
                continue
            collected.append(
                {
                    "q": user_msg.content,
                    "a": assistant_msg.content,
                    "q_id": user_msg.id,
                    "a_id": assistant_msg.id,
                    "rating": rating if rating is True else None,
                    "turn_id": turn_id,
                }
            )

        collected.sort(key=lambda item: int(item.get("q_id") or 0))

        pending_answer: Optional[str] = None
        pending_answer_id: Optional[int] = None
        pending_answer_collection: Optional[str] = None
        pending_rating: Optional[bool] = None
        for msg in legacy_rows:
            role = (msg.role or "").lower()
            if role == "assistant" and pending_answer is None:
                pending_answer = msg.content
                pending_answer_id = msg.id
                rating = getattr(msg, "rating", None)
                pending_rating = rating if rating is True or rating is False else None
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
                    pending_rating = None
                    continue
                q = msg.content
                a = pending_answer or ""
                collected.append(
                    {
                        "q": q,
                        "a": a,
                        "q_id": msg.id,
                        "a_id": pending_answer_id,
                        "rating": pending_rating,
                    }
                )
                pending_answer = None
                pending_answer_id = None
                pending_answer_collection = None
                pending_rating = None

        # legacy_rows 按 id 倒序扫描，刚追加的兼容轮次需要单独恢复正序；
        # identified 轮次已经按 q_id 正序，因此最后统一排序即可。
        collected.sort(key=lambda item: int(item.get("q_id") or 0))

        after_read = len(collected)

        self.logger.info(
            "[记忆] 步骤=历史加载，扫描上限=%d轮，预读=%d条消息(每轮含1问+1答)，配对成功=%d轮，跨知识库过滤=%d轮",
            scan_limit_turns, limit, after_read, cross_collection_skipped,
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
