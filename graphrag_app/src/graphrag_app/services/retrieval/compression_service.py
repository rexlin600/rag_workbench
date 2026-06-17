"""上下文压缩服务 — 在检索结果喂给 LLM 前过滤无关段落，减少 token 消耗。

双模式：
- embedding：段落级余弦相似度过滤（使用会话的 embedding 模型，零额外配置）
- llm：LLM 抽取相关句子（高质量，需 llm_config_id）
"""
from __future__ import annotations

import asyncio
import logging
import time
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
from sqlalchemy.ext.asyncio import AsyncSession

logger = logging.getLogger(__name__)

_DEFAULT_LLM_COMPRESSION_PROMPT = (
    "# 角色\n"
    "你是专业的信息抽取助手，擅长从文档中提取与问题直接相关的内容。\n\n"
    "# 任务\n"
    "给定用户问题和文档片段，从文档片段中提取与问题直接相关的句子或段落。\n"
    "只保留真正有用的内容，去除无关的背景描述、泛泛介绍和离题段落。\n\n"
    "# 输出规则\n"
    "1. 直接输出抽取后的内容，不要解释、不要前缀\n"
    "2. 保持原文措辞，不要改写\n"
    "3. 如果整段内容都不相关，输出空字符串\n"
    "4. 多个相关段落用换行分隔\n\n"
    "# 强制保留规则（优先级最高）\n"
    "- 所有人名、称呼、绰号、外号必须随其所在句子一起保留，即使该句看起来是旁注或过渡语\n"
    "- 若问题中含有「谁」「哪位」「什么名字」「是谁」等询问身份的词，包含任何人名或称谓的句子必须保留\n"
    "- 地名、门派名、功法名、器物名等专有名词同等处理，不得单独删除"
)


class CompressionService:
    """上下文压缩服务"""

    def __init__(self, session: Optional[AsyncSession] = None):
        self._session = session

    async def compress_chunks(
        self,
        question: str,
        chunks: List[Any],
        query_vector: Optional[List[float]],
        compression_scene: Any,
        compression_llm: Optional[Any],
        embed_provider: Optional[str],
        embed_model: Optional[str],
        embed_dimension: Optional[int],
        session: Optional[AsyncSession] = None,
    ) -> Tuple[List[Any], Dict[str, Any]]:
        """压缩 chunk 列表，返回（压缩后 chunks，统计信息）。

        任何异常 fail-open（返回原始 chunks），不中断 QA 流程。
        """
        session = session or self._session
        mode = getattr(compression_scene, "mode", "embedding")

        try:
            if mode == "embedding":
                return await self._compress_by_embedding(
                    question=question,
                    chunks=chunks,
                    query_vector=query_vector,
                    threshold=getattr(compression_scene, "similarity_threshold", 0.3),
                    min_segments=getattr(compression_scene, "min_segments", 1),
                    embed_provider=embed_provider,
                    embed_model=embed_model,
                    embed_dimension=embed_dimension,
                    session=session,
                )
            else:
                return await self._compress_by_llm(
                    question=question,
                    chunks=chunks,
                    compression_scene=compression_scene,
                    compression_llm=compression_llm,
                    session=session,
                )
        except Exception as exc:
            logger.warning(
                "[上下文压缩] 压缩失败 fail-open mode=%s chunks=%d 错误=%s",
                mode, len(chunks), exc, exc_info=True,
            )
            return chunks, {"applied": False, "mode": mode, "error": str(exc)}

    # ── Embedding 模式 ────────────────────────────────────────────────────────

    async def _compress_by_embedding(
        self,
        question: str,
        chunks: List[Any],
        query_vector: Optional[List[float]],
        threshold: float,
        min_segments: int,
        embed_provider: Optional[str],
        embed_model: Optional[str],
        embed_dimension: Optional[int],
        session: Optional[AsyncSession],
    ) -> Tuple[List[Any], Dict[str, Any]]:
        t0 = time.perf_counter()

        # 收集所有段落及其 chunk 归属
        chunk_segments: List[Tuple[int, str]] = []  # (chunk_idx, segment_text)
        for chunk_idx, chunk in enumerate(chunks):
            content = (getattr(chunk, "content", None) or "").strip()
            segs = self._split_paragraphs(content)
            for seg in segs:
                chunk_segments.append((chunk_idx, seg))

        if not chunk_segments:
            logger.debug("[上下文压缩] embedding 模式跳过：所有 chunk 无可分段内容")
            return chunks, {"applied": False, "mode": "embedding", "reason": "no_segments"}

        all_segment_texts = [seg for _, seg in chunk_segments]

        # 获取 query_vector：优先使用已有的，否则重新 embed
        q_vec: Optional[np.ndarray] = None
        embed_fn = None

        if query_vector and len(query_vector) > 0:
            q_vec = np.array(query_vector, dtype=np.float32)
        elif embed_provider and embed_model:
            embed_fn = await _build_embed_fn(embed_provider, embed_model, embed_dimension, session)
            if embed_fn:
                try:
                    q_vecs = await embed_fn([question])
                    if q_vecs:
                        q_vec = np.array(q_vecs[0], dtype=np.float32)
                except Exception as exc:
                    logger.warning("[上下文压缩] 重新嵌入 query 失败 错误=%s", exc)

        if q_vec is None:
            logger.warning(
                "[上下文压缩] 无法获取 query_vector，embedding 模式降级为 no-op"
                "（embed_provider=%s embed_model=%s）",
                embed_provider, embed_model,
            )
            return chunks, {"applied": False, "mode": "embedding", "reason": "no_query_vector"}

        # 嵌入所有段落（批量）
        if embed_fn is None and embed_provider and embed_model:
            embed_fn = await _build_embed_fn(embed_provider, embed_model, embed_dimension, session)

        seg_vecs: Optional[List[List[float]]] = None
        if embed_fn:
            try:
                seg_vecs = await embed_fn(all_segment_texts)
            except Exception as exc:
                logger.warning("[上下文压缩] 段落嵌入失败 错误=%s", exc)

        if seg_vecs is None or len(seg_vecs) != len(all_segment_texts):
            logger.warning("[上下文压缩] 段落嵌入结果异常，embedding 模式降级为 no-op")
            return chunks, {"applied": False, "mode": "embedding", "reason": "embed_failed"}

        # 计算余弦相似度（两端均 L2 归一化，dot product = cosine）
        q_norm = np.linalg.norm(q_vec)
        if q_norm > 0:
            q_vec = q_vec / q_norm

        # 按 chunk 分组、过滤、重组
        # chunk_all_segs_scored: 每个 chunk 的全部段落按 (score, text) 存储，供 min_segments 回退使用
        chunk_kept_segments: Dict[int, List[str]] = {i: [] for i in range(len(chunks))}
        chunk_all_segs_scored: Dict[int, List[Tuple[float, str]]] = {i: [] for i in range(len(chunks))}

        for (chunk_idx, seg_text), seg_vec_raw in zip(chunk_segments, seg_vecs):
            seg_vec = np.array(seg_vec_raw, dtype=np.float32)
            seg_norm = np.linalg.norm(seg_vec)
            if seg_norm > 0:
                seg_vec = seg_vec / seg_norm
            cosine_sim = float(np.dot(q_vec, seg_vec))
            chunk_all_segs_scored[chunk_idx].append((cosine_sim, seg_text))
            if cosine_sim >= threshold:
                chunk_kept_segments[chunk_idx].append(seg_text)

        # 确保每个 chunk 至少保留 min_segments 个段落（按相似度降序取）
        for chunk_idx in range(len(chunks)):
            if len(chunk_kept_segments[chunk_idx]) < min_segments:
                scored = chunk_all_segs_scored[chunk_idx]
                if scored:
                    ranked = sorted(scored, key=lambda x: x[0], reverse=True)
                    chunk_kept_segments[chunk_idx] = [s for _, s in ranked[:min_segments]]

        # 重建压缩后的 chunks
        from graphrag_app.engine.tokenizer.tokenizer_util import count_tokens
        original_tokens = 0
        compressed_tokens = 0
        compressed_chunks = []

        for chunk_idx, chunk in enumerate(chunks):
            orig_content = (getattr(chunk, "content", None) or "").strip()
            kept = chunk_kept_segments[chunk_idx]
            compressed_content = "\n\n".join(kept) if kept else orig_content

            orig_tok = count_tokens(orig_content)
            comp_tok = count_tokens(compressed_content)
            original_tokens += orig_tok
            compressed_tokens += comp_tok

            new_chunk = chunk.model_copy(update={
                "content": compressed_content,
                "custom_fields": {
                    **(chunk.custom_fields or {}),
                    "compression_applied": True,
                    "original_tokens": orig_tok,
                    "compressed_tokens": comp_tok,
                    "compression_method": "embedding",
                },
            })
            compressed_chunks.append(new_chunk)

        latency_ms = (time.perf_counter() - t0) * 1000
        ratio = 1.0 - (compressed_tokens / original_tokens) if original_tokens > 0 else 0.0

        logger.info(
            "[上下文压缩] embedding模式 chunks=%d segments=%d 阈值=%.2f"
            " 原始tokens=%d 压缩后tokens=%d 压缩比=%.1f%% 耗时=%.1fms",
            len(chunks), len(all_segment_texts), threshold,
            original_tokens, compressed_tokens, ratio * 100, latency_ms,
        )

        stats = {
            "applied": True,
            "mode": "embedding",
            "original_tokens": original_tokens,
            "compressed_tokens": compressed_tokens,
            "compression_ratio": round(ratio, 3),
            "latency_ms": round(latency_ms, 1),
        }
        return compressed_chunks, stats

    # ── LLM 模式 ─────────────────────────────────────────────────────────────

    async def _compress_by_llm(
        self,
        question: str,
        chunks: List[Any],
        compression_scene: Any,
        compression_llm: Optional[Any],
        session: Optional[AsyncSession],
    ) -> Tuple[List[Any], Dict[str, Any]]:
        if not compression_llm:
            logger.warning(
                "[上下文压缩] LLM 模式但 compression_llm 未解析（可能 llm_config_id 未配置），降级为 no-op"
            )
            return chunks, {"applied": False, "mode": "llm", "reason": "no_llm"}

        t0 = time.perf_counter()
        system_prompt = await self._load_compression_prompt(
            getattr(compression_scene, "prompt_template_id", None), session
        )
        llm_params = {
            **(getattr(compression_scene, "llm_parameters", {}) or {}),
            "stream": False,
            "max_tokens": getattr(compression_scene, "max_extracted_tokens", 300),
            "temperature": 0.0,
        }

        from graphrag_app.engine.tokenizer.tokenizer_util import count_tokens

        async def _extract_one(chunk) -> Any:
            orig_content = (getattr(chunk, "content", None) or "").strip()
            user_prompt = f"用户问题：{question}\n\n文档片段：\n{orig_content}"
            try:
                from graphrag_app.engine.llm.runnable import LLMRunnable
                from graphrag_app.engine.llm.types import build_messages
                messages = build_messages(system_prompt, user_prompt)
                runnable = LLMRunnable(compression_llm, runtime_params=llm_params)
                response = await runnable.ainvoke(messages)
                extracted = (getattr(response, "content", None) or "").strip()
                if not extracted:
                    extracted = orig_content
            except Exception as exc:
                logger.warning("[上下文压缩] LLM 抽取失败 fail-open 错误=%s", exc)
                extracted = orig_content

            orig_tok = count_tokens(orig_content)
            comp_tok = count_tokens(extracted)
            return chunk.model_copy(update={
                "content": extracted,
                "custom_fields": {
                    **(chunk.custom_fields or {}),
                    "compression_applied": True,
                    "original_tokens": orig_tok,
                    "compressed_tokens": comp_tok,
                    "compression_method": "llm",
                },
            })

        compressed_chunks = list(await asyncio.gather(*[_extract_one(c) for c in chunks]))

        original_tokens = sum(
            (c.custom_fields or {}).get("original_tokens", 0) for c in compressed_chunks
        )
        compressed_tokens = sum(
            (c.custom_fields or {}).get("compressed_tokens", 0) for c in compressed_chunks
        )
        latency_ms = (time.perf_counter() - t0) * 1000
        ratio = 1.0 - (compressed_tokens / original_tokens) if original_tokens > 0 else 0.0

        logger.info(
            "[上下文压缩] LLM模式 chunks=%d max_extracted_tokens=%d"
            " 原始tokens=%d 压缩后tokens=%d 压缩比=%.1f%% 耗时=%.1fms",
            len(chunks), llm_params.get("max_tokens", 300),
            original_tokens, compressed_tokens, ratio * 100, latency_ms,
        )

        stats = {
            "applied": True,
            "mode": "llm",
            "original_tokens": original_tokens,
            "compressed_tokens": compressed_tokens,
            "compression_ratio": round(ratio, 3),
            "latency_ms": round(latency_ms, 1),
        }
        return compressed_chunks, stats

    # ── 工具方法 ──────────────────────────────────────────────────────────────

    def _split_paragraphs(self, content: str) -> List[str]:
        """按双换行或单换行分段，过滤过短片段（< 20 字符）。"""
        if not content:
            return []
        # 优先按双换行分段
        parts = [p.strip() for p in content.split("\n\n") if p.strip()]
        # 若分段数量 <= 1 则尝试单换行
        if len(parts) <= 1:
            parts = [p.strip() for p in content.split("\n") if p.strip()]
        # 过滤过短片段
        parts = [p for p in parts if len(p) >= 20]
        return parts if parts else [content.strip()]

    async def _load_compression_prompt(
        self, template_id: Optional[int], session: Optional[AsyncSession]
    ) -> str:
        """从 PromptTemplate 加载或返回默认压缩提示词。"""
        if template_id and session:
            try:
                from sqlalchemy import select
                from graphrag_app.models.prompt_template import PromptTemplate
                stmt = select(PromptTemplate).where(
                    PromptTemplate.id == template_id,
                    PromptTemplate.is_enabled,
                    PromptTemplate.deleted_flag.is_(False),
                )
                result = await session.execute(stmt)
                tpl = result.scalar_one_or_none()
                if tpl and getattr(tpl, "system_prompt", None):
                    return tpl.system_prompt
            except Exception as exc:
                logger.warning("[上下文压缩] 加载提示词模板失败 错误=%s", exc)
        return _DEFAULT_LLM_COMPRESSION_PROMPT


async def _build_embed_fn(
    provider: str,
    model_name: str,
    dimension: Optional[int],
    session: Optional[AsyncSession],
):
    """创建批量嵌入函数（复用 search_service.create_embed_fn 模式）。"""
    try:
        from graphrag_app.services.retrieval.search_service import create_embed_fn
        return await create_embed_fn(
            provider=provider,
            model_name=model_name,
            dimension=dimension,
            session=session,
        )
    except Exception as exc:
        logger.warning("[上下文压缩] 创建 embed_fn 失败 错误=%s", exc)
        return None
