"""G1b/c 收尾测试：LlmResponseCache 读写失效、assemble_candidates 独立路径契约、清理联动。"""
import pytest
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.orm import sessionmaker
from sqlmodel import SQLModel
from sqlmodel.ext.asyncio.session import AsyncSession

from rag_workbench.engine.graph.domain_adapter import GraphDomainAdapter
from rag_workbench.engine.graph.models import Source
from rag_workbench.rag.services.retrieval.graph_retrieve import assemble_candidates
from rag_workbench.tests.engine.graph.storage_fake import InMemoryGraphStorage

from rag_workbench.rag.services.graph.llm_response_cache import (
    LlmResponseCache,
    build_cache_key,
)


# ── LlmResponseCache（H10/H7 配套）────────────────────────────


@pytest.fixture
async def cache_session_factory():
    """只建 rag_llm_cache 表（公共夹具会被全库 JSONB 模型卡在 SQLite 编译）。

    返回 session_factory（LlmResponseCache 现按工厂注入，每操作独立短会话）。
    """
    from rag_workbench.rag.models.rag_llm_cache import RagLlmCache

    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(SQLModel.metadata.create_all, tables=[RagLlmCache.__table__])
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


# ── assemble_candidates（H1 独立路径契约）─────────────────────


@pytest.mark.anyio
async def test_assemble_candidates_returns_pool_and_trace():
    from rag_workbench.engine.graph.models import Entity as E, Relation as R

    adapter = GraphDomainAdapter(InMemoryGraphStorage())
    src = Source(doc_id="d1", chunk_id="c1", quote="原文")
    adapter.upsert_entities("kb", [E(id="a", name="张三丰", type="人物", sources=[src]),
                                  E(id="b", name="张翠山", type="人物", sources=[src])])
    adapter.upsert_relations("kb", [R(id="r1", type="师承", from_entity_id="a", to_entity_id="b", sources=[src])])

    items, trace = await assemble_candidates(
        "kb", "张三丰的徒弟是谁", adapter=adapter, hops=1, limit=20,
    )
    assert trace["status"] == "ok" and trace["block_count"] == 1
    assert items[0].id == "graph:r1"
    assert items[0].custom_fields["must_recall"] is True
    assert items[0].custom_fields["doc_id"] == "d1"


@pytest.mark.anyio
async def test_assemble_candidates_empty_scope_fails_open():
    items, trace = await assemble_candidates("", "任意问题", adapter=GraphDomainAdapter(InMemoryGraphStorage()))
    assert items == [] and trace["status"] == "no_link"
