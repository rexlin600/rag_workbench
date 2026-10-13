"""LLM 响应缓存：图谱抽取/摘要等幂等昂贵调用的 KV 缓存。

- 键：sha256(scene + model_identity + prompt)；
- 失效：文档删除时按 source_refs（doc_id）联动删除；不设 TTL（语料不变则永久有效）；
- 问答主链流式生成不缓存（计划既定非目标）；
- 并发安全：每个操作使用独立短会话（调用方注入 session_factory），
  可在并发抽取任务中直接共享本对象。
"""
from __future__ import annotations

import hashlib
import json
import logging
from collections.abc import Iterable
from typing import Any

from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError

from foundation.domains.graph.models.graph_llm_cache import GraphLlmCache

logger = logging.getLogger(__name__)


def build_cache_key(scene: str, model_identity: str, prompt: str) -> str:
    payload = json.dumps([scene, model_identity, prompt], ensure_ascii=False)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


class LlmResponseCache:
    """LLM 响应缓存访问器。

    Args:
        session_factory: 返回 AsyncSession 的工厂（sessionmaker）。
            每个操作内部独立开会话并自行提交，并发调用安全。
    """

    def __init__(self, session_factory):
        self.session_factory = session_factory

    async def get(self, scene: str, model_identity: str, prompt: str) -> dict[str, Any] | None:
        key = build_cache_key(scene, model_identity, prompt)
        async with self.session_factory() as session:
            row = (
                await session.execute(
                    select(GraphLlmCache.response).where(GraphLlmCache.cache_key == key)
                )
            ).scalar_one_or_none()
            return dict(row) if row else None

    async def put(
        self,
        scene: str,
        model_identity: str,
        prompt: str,
        response: dict[str, Any],
        source_refs: list[dict[str, Any]] | None = None,
        doc_id: str | None = None,
        chunk_id: str | None = None,
        content_hash: str | None = None,
    ) -> None:
        key = build_cache_key(scene, model_identity, prompt)
        refs = source_refs or []
        # 单块一窗：doc_id/chunk_id 默认取首条 source_ref
        eff_doc = doc_id or (str(refs[0].get("doc_id")) if refs and refs[0].get("doc_id") else None)
        eff_chunk = chunk_id or (str(refs[0].get("chunk_id")) if refs and refs[0].get("chunk_id") else None)
        async with self.session_factory() as session:
            session.add(
                GraphLlmCache(
                    cache_key=key,
                    scene=scene,
                    model_identity=model_identity,
                    response=response,
                    source_refs=refs,
                    doc_id=eff_doc,
                    chunk_id=eff_chunk,
                    content_hash=content_hash,
                )
            )
            try:
                await session.commit()
            except IntegrityError:
                # 并发同键写入：先到者胜，后到者忽略（幂等，替代 ON CONFLICT DO NOTHING）
                await session.rollback()

    async def invalidate_by_docs(self, doc_ids: Iterable[str]) -> int:
        """按来源文档 id 精确失效（走 (scene, doc_id) 索引）；返回删除行数。

        历史行 doc_id 为空时回退扫描 source_refs（仅扫空 doc_id 行，不再是全表）。
        """
        doc_id_set = {d for d in (doc_ids or []) if d}
        if not doc_id_set:
            return 0
        async with self.session_factory() as session:
            result = await session.execute(
                delete(GraphLlmCache).where(
                    GraphLlmCache.scene == "graph_extract",
                    GraphLlmCache.doc_id.in_(doc_id_set),
                )
            )
            deleted = int(result.rowcount or 0)
            if deleted <= 0:
                legacy = (
                    await session.execute(
                        select(GraphLlmCache).where(
                            GraphLlmCache.scene == "graph_extract",
                            GraphLlmCache.doc_id.is_(None),
                        )
                    )
                ).scalars().all()
                targets = [
                    row.id
                    for row in legacy
                    if any(ref.get("doc_id") in doc_id_set for ref in (row.source_refs or []))
                ]
                if targets:
                    res2 = await session.execute(
                        delete(GraphLlmCache).where(GraphLlmCache.id.in_(targets))
                    )
                    deleted = int(res2.rowcount or 0) or len(targets)
            await session.commit()
            return deleted
