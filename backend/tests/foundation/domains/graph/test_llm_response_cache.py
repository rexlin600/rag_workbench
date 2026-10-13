"""LLM 响应缓存（P0-7）：冲突安全写入 + 按 doc 索引失效 + 来源列。"""

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.orm import sessionmaker
from sqlmodel.ext.asyncio.session import AsyncSession

from foundation.domains.graph.models.graph_llm_cache import GraphLlmCache
from foundation.domains.graph.services.build.llm_cache import LlmResponseCache


async def _factory():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        # 只建本表，避免牵连其它含 PostgreSQL JSONB 的模型
        await conn.run_sync(GraphLlmCache.__table__.create)
    return engine, sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)


@pytest.mark.asyncio
async def test_put_conflict_safe_and_source_columns():
    engine, factory = await _factory()
    try:
        cache = LlmResponseCache(factory)
        # 两次写同键：不抛错、先到者胜（不覆盖）
        await cache.put("graph_extract", "m", "p1", {"v": 1},
                        source_refs=[{"doc_id": "d1", "chunk_id": "c1"}])
        await cache.put("graph_extract", "m", "p1", {"v": 2},
                        source_refs=[{"doc_id": "d1", "chunk_id": "c1"}])
        assert await cache.get("graph_extract", "m", "p1") == {"v": 1}

        # 显式来源列
        await cache.put("graph_extract", "m", "p2", {"v": 3},
                        doc_id="d2", chunk_id="c2", content_hash="h" * 32)
        async with factory() as s:
            row = (await s.execute(
                select(GraphLlmCache).where(GraphLlmCache.doc_id == "d2")
            )).scalars().one()
            assert row.chunk_id == "c2" and row.content_hash == "h" * 32
    finally:
        await engine.dispose()


@pytest.mark.asyncio
async def test_invalidate_by_docs_column_and_legacy_fallback():
    engine, factory = await _factory()
    try:
        cache = LlmResponseCache(factory)
        await cache.put("graph_extract", "m", "a", {"v": 1},
                        source_refs=[{"doc_id": "dA", "chunk_id": "c1"}])
        await cache.put("graph_extract", "m", "b", {"v": 2},
                        source_refs=[{"doc_id": "dB", "chunk_id": "c2"}])

        # 索引路径：只删 dA
        assert await cache.invalidate_by_docs(["dA"]) == 1
        assert await cache.get("graph_extract", "m", "a") is None
        assert await cache.get("graph_extract", "m", "b") == {"v": 2}

        # 历史行（doc_id 为空）回退 source_refs
        async with factory() as s:
            s.add(GraphLlmCache(
                cache_key="x" * 64, scene="graph_extract", model_identity="m",
                response={"v": 9},
                source_refs=[{"doc_id": "dC", "chunk_id": "c3"}],
            ))
            await s.commit()
        assert await cache.invalidate_by_docs(["dC"]) == 1
        async with factory() as s:
            left = (await s.execute(select(GraphLlmCache))).scalars().all()
            assert len(left) == 1 and left[0].doc_id == "dB"
    finally:
        await engine.dispose()
