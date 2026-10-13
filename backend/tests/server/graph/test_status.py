"""图谱构建状态 / 聚合状态 / 清理动作行为测试。

- build-states：PG graph_build_state 台账投影（valid → built / 脏数据 → stale）+ 分页；
- status：图实数优先（fake 存储统计），Neo4j 不可用回退台账计数；
- cleanups：按 doc_id 扣减图内贡献（collection 缺省时 doc_presence 自动发现落库）。
"""

from __future__ import annotations

from types import SimpleNamespace

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlmodel import SQLModel

import server.routers.graph.status_router as graph_status
from foundation.domains.graph.models.graph_build_state import GraphBuildState
from foundation.domains.graph.services.state import build_state as build_state_service
from foundation.engine.provider.graph.domain_adapter import GraphDomainAdapter
from foundation.engine.provider.graph.models import Relation, Source
from server.routers.graph import router as graph_router
from server.bootstrap.errors import register_exception_handlers
from tests.foundation.engine.provider.graph.storage_fake import InMemoryGraphStorage

SRC = Source(doc_id="doc-1", chunk_id="c1", quote="依据")


def _adapter_with_data() -> GraphDomainAdapter:
    adapter = GraphDomainAdapter(InMemoryGraphStorage())
    adapter.upsert_entities("kb", [
        SimpleNamespace(id="e1", name="韩立", type="人物", aliases=[],
                        props={}, sources=[SRC]),
        SimpleNamespace(id="e2", name="墨大夫", type="人物", aliases=[],
                        props={}, sources=[Source(doc_id="doc-1", chunk_id="c2")]),
    ])
    adapter.upsert_relations("kb", [
        Relation(id="r1", type="击杀", from_entity_id="e1", to_entity_id="e2",
                 sources=[SRC], confidence=0.9),
    ])
    return adapter


@pytest.fixture
def sync_db(monkeypatch, tmp_path):
    engine = create_engine(
        f"sqlite:///{tmp_path / 'graph_status.db'}",
        connect_args={"check_same_thread": False},
    )
    SQLModel.metadata.create_all(engine, tables=[GraphBuildState.__table__])
    factory = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    monkeypatch.setattr("foundation.infra.database.get_sync_db", factory)
    session = factory()
    yield session
    session.close()
    engine.dispose()


@pytest.fixture
async def client(monkeypatch, sync_db):
    adapter = _adapter_with_data()
    storage = adapter.storage
    # fake 无 graph_stats → 挂实例级实现（对齐 Neo4j graph_stats 口径）
    storage.graph_stats = (
        lambda gid: {"entities": 2, "relations": 1, "chunks": 2, "docs": 1}
        if gid == "kb"
        else {"entities": 0, "relations": 0, "chunks": 0, "docs": 0}
    )
    monkeypatch.setattr(graph_status, "_ledger_scopes", lambda: ["kb"])
    # 状态聚合与清理动作都从工厂取存储/适配器 → 指向 fake
    monkeypatch.setattr(
        "foundation.engine.provider.graph.factory.GraphStorageFactory.get_adapter",
        classmethod(lambda cls, name, config=None: adapter),
    )
    monkeypatch.setattr(
        "foundation.engine.provider.graph.factory.GraphStorageFactory.get_storage",
        classmethod(lambda cls, name, config=None: storage),
    )
    # build_state 服务在模块顶层绑定了 get_sync_db → 需替换其绑定
    monkeypatch.setattr(
        "foundation.domains.graph.services.state.build_state.get_sync_db",
        lambda: sync_db,
    )
    app = FastAPI()
    app.include_router(graph_router, prefix="/api/v1")
    register_exception_handlers(app)
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac


def _seed_build_state(graph_id: str, doc_id: str, *, valid: bool = True):
    build_state_service.upsert_build_state(graph_id, doc_id, {
        "doc_key": doc_id,
        "artifact_id": "art-1",
        "content_hash": "a" * 32 if valid else "dirty",
        "schema_version": "v1",
        "entity_count": 2,
        "relation_count": 1,
        "built_at": "2026-10-01T10:00:00",
    })


async def test_build_states_projection_and_paging(client, sync_db):
    _seed_build_state("kb", "doc-1", valid=True)
    _seed_build_state("kb", "doc-2", valid=False)

    resp = await client.get("/api/v1/graph/build-states", params={"page": 1, "size": 1})
    assert resp.status_code == 200
    body = resp.json()
    assert body["total"] == 2 and body["page"] == 1 and body["size"] == 1
    assert len(body["items"]) == 1

    resp = await client.get("/api/v1/graph/build-states")
    assert resp.status_code == 200
    items = resp.json()["items"]
    by_doc = {it["doc_id"]: it for it in items}
    assert by_doc["doc-1"]["status"] == "built"
    assert by_doc["doc-2"]["status"] == "stale"
    assert by_doc["doc-1"]["entity_count"] == 2
    # D8：UTC ISO8601（pydantic 以 Z 后缀输出）
    assert by_doc["doc-1"]["updated_at"] in (
        "2026-10-01T10:00:00Z", "2026-10-01T10:00:00+00:00"
    )
    assert by_doc["doc-1"]["graph_id"] == "kb"  # extra 字段透传


async def test_graph_status_live_counts(client, sync_db):
    _seed_build_state("kb", "doc-1")
    resp = await client.get("/api/v1/graph/status", params={"collection": "kb"})
    assert resp.status_code == 200
    body = resp.json()
    assert body["collection"] == "kb"
    assert body["ready"] is True
    assert body["entity_count"] == 2 and body["relation_count"] == 1
    assert body["by_collection"]["kb"]["available"] is True


async def test_graph_status_ledger_fallback(client, sync_db, monkeypatch):
    """图实数不可达（存储抛错）→ 台账计数兜底，ready 仍可判 true。"""
    _seed_build_state("kb", "doc-1")

    def _boom(scope):
        raise RuntimeError("neo4j down")

    monkeypatch.setattr(
        "foundation.engine.provider.graph.factory.GraphStorageFactory.get_storage",
        classmethod(lambda cls, name, config=None: SimpleNamespace(graph_stats=_boom)),
    )
    resp = await client.get("/api/v1/graph/status", params={"collection": "kb"})
    assert resp.status_code == 200
    body = resp.json()
    assert body["ready"] is True  # 台账有效计数兜底
    assert body["entity_count"] == 2 and body["relation_count"] == 1
    assert body["document_count"] == 1
    assert body["by_collection"]["kb"]["available"] is False


async def test_cleanup_removes_doc_contributions(client, sync_db):
    resp = await client.post(
        "/api/v1/graph/cleanups", json={"doc_id": "doc-1", "collection": "kb"}
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["removed_entities"] == 2
    assert body["removed_relations"] == 1

    # 图内贡献已清（再清理为 0）
    resp = await client.post(
        "/api/v1/graph/cleanups", json={"doc_id": "doc-1", "collection": "kb"}
    )
    assert resp.status_code == 200
    assert resp.json() == {"removed_entities": 0, "removed_relations": 0}


async def test_cleanup_auto_discovers_collection(client, sync_db):
    """collection 缺省：doc_presence 反查落库后清理。"""
    resp = await client.post("/api/v1/graph/cleanups", json={"doc_id": "doc-1"})
    assert resp.status_code == 200
    body = resp.json()
    assert body["removed_entities"] == 2 and body["removed_relations"] == 1


async def test_cleanup_unknown_doc_is_noop(client, sync_db):
    resp = await client.post("/api/v1/graph/cleanups", json={"doc_id": "ghost"})
    assert resp.status_code == 200
    assert resp.json() == {"removed_entities": 0, "removed_relations": 0}
