"""LLM 响应缓存（G1c）：图谱抽取/摘要等幂等昂贵调用的 KV 缓存。

- 键：sha256(scene + model_identity + prompt)；
- 失效：文档删除时按 source_refs（doc_id）联动删除；不设 TTL（语料不变则永久有效）；
- 问答主链流式生成不缓存（计划既定非目标）。
"""
from __future__ import annotations

import hashlib
import json
import logging
from typing import Any, Dict, Iterable, List, Optional

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from rag_workbench.rag.models.rag_llm_cache import RagLlmCache

logger = logging.getLogger(__name__)


def build_cache_key(scene: str, model_identity: str, prompt: str) -> str:
    payload = json.dumps([scene, model_identity, prompt], ensure_ascii=False)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


class LlmResponseCache:
    """异步 LLM 响应缓存访问器（每次操作独立 session，调用方传入）。"""

    def __init__(self, session: AsyncSession):
        self.session = session

    async def get(self, scene: str, model_identity: str, prompt: str) -> Optional[Dict[str, Any]]:
        key = build_cache_key(scene, model_identity, prompt)
        row = (
            await self.session.execute(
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
        exists = (
            await self.session.execute(
                select(RagLlmCache.id).where(RagLlmCache.cache_key == key)
            )
        ).scalar_one_or_none()
        if exists:
            return  # 幂等：同键已存在不覆盖（抽取语料不变则响应等价）
        self.session.add(
            RagLlmCache(
                cache_key=key,
                scene=scene,
                model_identity=model_identity,
                response=response,
                source_refs=source_refs or [],
            )
        )
        await self.session.commit()

    async def invalidate_by_docs(self, doc_ids: Iterable[str]) -> int:
        """按来源文档 id 联动失效；返回删除行数。"""
        doc_id_list = [d for d in (doc_ids or []) if d]
        if not doc_id_list:
            return 0
        rows = (
            await self.session.execute(
                select(RagLlmCache).where(RagLlmCache.scene == "graph_extract")
            )
        ).scalars().all()
        targets = [
            row.id
            for row in rows
            if any(ref.get("doc_id") in set(doc_id_list) for ref in (row.source_refs or []))
        ]
        if not targets:
            return 0
        await self.session.execute(delete(RagLlmCache).where(RagLlmCache.id.in_(targets)))
        await self.session.commit()
        return len(targets)
