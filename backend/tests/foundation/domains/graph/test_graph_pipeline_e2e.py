"""LlmResponseCache 读写失效、清理联动。（原 assemble_candidates 独立路径契约
随图路编排重构删除：该预留实现无生产调用方，与 retrieve_graph_evidence 高度相似）"""
import pytest
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.orm import sessionmaker
from sqlmodel import SQLModel
from sqlmodel.ext.asyncio.session import AsyncSession

from foundation.domains.graph.services.build.llm_cache import (
    LlmResponseCache,
    build_cache_key,
)


# ── LlmResponseCache（H10/H7 配套）────────────────────────────


@pytest.fixture
async def cache_session_factory():
    """只建 graph_llm_cache 表（公共夹具会被全库 JSONB 模型卡在 SQLite 编译）。

    返回 session_factory（LlmResponseCache 现按工厂注入，每操作独立短会话）。
    """
    from foundation.domains.graph.models.graph_llm_cache import GraphLlmCache

    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(SQLModel.metadata.create_all, tables=[GraphLlmCache.__table__])
    yield sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    await engine.dispose()


@pytest.mark.anyio
async def test_cache_put_get_roundtrip(cache_session_factory):
    cache = LlmResponseCache(cache_session_factory)
    prompt = "抽取窗口"
    assert await cache.get("graph_extract", "Alibaba/qwen", prompt) is None
    await cache.put(
        "graph_extract", "Alibaba/qwen", prompt,
        {"entities": [{"name": "韩立"}]},
        source_refs=[{"chunk_id": "artifact1_1"}],
    )
    hit = await cache.get("graph_extract", "Alibaba/qwen", prompt)
    assert hit == {"entities": [{"name": "韩立"}]}
    # 同键再 put 幂等，不产生第二行
    await cache.put("graph_extract", "Alibaba/qwen", prompt, {"entities": []}, [])
    hit2 = await cache.get("graph_extract", "Alibaba/qwen", prompt)
    assert hit2 == {"entities": [{"name": "韩立"}]}


@pytest.mark.anyio
async def test_cache_invalidate_by_docs(cache_session_factory):
    cache = LlmResponseCache(cache_session_factory)
    await cache.put("graph_extract", "m", "p1", {"x": 1}, source_refs=[{"doc_id": "d1"}])
    await cache.put("graph_extract", "m", "p2", {"x": 2}, source_refs=[{"doc_id": "d2"}])
    deleted = await cache.invalidate_by_docs(["d1"])
    assert deleted == 1
    assert await cache.get("graph_extract", "m", "p1") is None
    assert await cache.get("graph_extract", "m", "p2") == {"x": 2}


def test_build_cache_key_deterministic():
    assert build_cache_key("s", "m", "p") == build_cache_key("s", "m", "p")
    assert build_cache_key("s", "m", "p") != build_cache_key("s", "m", "p2")
