"""LLM 响应缓存（G1c）：图谱抽取/摘要等幂等昂贵调用的 KV 缓存。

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
from typing import Any, Dict, Iterable, List, Optional

from sqlalchemy import delete, select

from rag_workbench.rag.models.rag_llm_cache import RagLlmCache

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

    async def get(self, scene: str, model_identity: str, prompt: str) -> Optional[Dict[str, Any]]:
        key = build_cache_key(scene, model_identity, prompt)
        async with self.session_factory() as session:
            row = (
                await session.execute(
                    select(RagLlmCache.response).where(RagLlmCache.cache_key == key)
                )
            ).scalar_one_or_none()
            return dict(row) if row else None

    async def put(
        self,
        scene: str,
        model_identity: str,
        prompt: str,
        response: Dict[str, Any],
        source_refs: Optional[List[Dict[str, Any]]] = None,
    ) -> None:
        key = build_cache_key(scene, model_identity, prompt)
        async with self.session_factory() as session:
            exists = (
                await session.execute(
                    select(RagLlmCache.id).where(RagLlmCache.cache_key == key)
                )
            ).scalar_one_or_none()
            if exists:
                return  # 幂等：同键已存在不覆盖
            session.add(
                RagLlmCache(
                    cache_key=key,
                    scene=scene,
                    model_identity=model_identity,
                    response=response,
                    source_refs=source_refs or [],
                )
            )
            await session.commit()

    async def invalidate_by_docs(self, doc_ids: Iterable[str]) -> int:
        """按来源文档 id 联动失效；返回删除行数。"""
        doc_id_set = {d for d in (doc_ids or []) if d}
        if not doc_id_set:
            return 0
        async with self.session_factory() as session:
            rows = (
                await session.execute(
                    select(RagLlmCache).where(RagLlmCache.scene == "graph_extract")
                )
            ).scalars().all()
            targets = [
                row.id
                for row in rows
                if any(ref.get("doc_id") in doc_id_set for ref in (row.source_refs or []))
            ]
            if not targets:
                return 0
            await session.execute(delete(RagLlmCache).where(RagLlmCache.id.in_(targets)))
            await session.commit()
            return len(targets)
