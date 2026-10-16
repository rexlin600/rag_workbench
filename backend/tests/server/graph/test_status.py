"""图谱聚合状态 / 清理动作行为测试。

阶段 5：graph_build_state 表退役——GET /graph/build-states 端点删除；
增量簿记事实源改为 knowledge_operations(graph_build) 的
progress.document_ledger：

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
from foundation.domains.pipeline.models.kb_index import KnowledgeIndexRevision
from foundation.domains.pipeline.models.kb_tasks import KnowledgeOperation
from foundation.domains.pipeline.models.knowledge_base import KnowledgeBase
from foundation.engine.provider.graph.domain_adapter import GraphDomainAdapter
from foundation.engine.provider.graph.models import Relation, Source
from server.bootstrap.errors import register_exception_handlers
from server.routers.graph import router as graph_router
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
    SQLModel.metadata.create_all(
        engine,
        tables=[
            KnowledgeBase.__table__,
            KnowledgeIndexRevision.__table__,
            KnowledgeOperation.__table__,
        ],
    )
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
    # 作用域反查打桩为 None——真实实现走全局 AsyncSessionLocal（asyncpg），
    # 跨函数级事件循环复用连接会毒化全局池（下游 system 监控测试报
    # "attached to a different loop"，与生产路由行为无关）
    async def _no_resolve(graph_id):
        return None

    monkeypatch.setattr(
        "foundation.domains.graph.services.graph_route_resolver."
        "resolve_graph_adapter_for_scope_async",
        _no_resolve,
    )
    # 状态聚合与清理动作都从工厂取存储/适配器 → 指向 fake
    monkeypatch.setattr(
        "foundation.engine.provider.graph.factory.GraphStorageFactory.get_adapter",
        classmethod(lambda cls, name, config=None: adapter),
    )
    monkeypatch.setattr(
        "foundation.engine.provider.graph.factory.GraphStorageFactory.get_storage",
        classmethod(lambda cls, name, config=None: storage),
    )
    app = FastAPI()
    app.include_router(graph_router, prefix="/api/v1")
    register_exception_handlers(app)
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac


def _seed_kb_with_ledger(sync_db, scope: str = "kb") -> int:
    """KB + 激活修订（manifest primary=scope）→ 返回 kb_id（台账批次挂其上）。"""
    kb = KnowledgeBase(name=scope)
    sync_db.add(kb)
    sync_db.flush()
    revision = KnowledgeIndexRevision(
        knowledge_base_id=kb.id,
        revision=1,
        state="active",
        config_revision=1,
        model_bindings_snapshot={},
        processing_config_snapshot={},
        index_config_snapshot={},
        compatibility_fingerprint="f" * 64,
        collection_manifest=[{"name": scope, "role": "primary"}],
    )
    sync_db.add(revision)
    sync_db.flush()
    kb.active_index_revision_id = revision.id
    sync_db.commit()
    return int(kb.id)


def _seed_ledger(sync_db, kb_id: int, doc_id: str, *, valid: bool = True) -> None:
    """给该 KB 追加一条 succeeded graph_build 批次，document_ledger 携带该文档。"""
    sync_db.add(KnowledgeOperation(
        knowledge_base_id=kb_id,
        operation_type="graph_build",
        status="succeeded",
        input_snapshot={},
        progress={"selected": [], "document_ledger": {
            doc_id: {
                "content_hash": "a" * 32 if valid else "dirty",
                "schema_version": "v1",
                "node_count": 2,
                "relation_count": 1,
                "doc_key": doc_id,
                "artifact_id": "art-1",
                "file_path": f"/tmp/{doc_id}.jsonl",
                "built_at": "2026-10-01T10:00:00",
            }
        }},
    ))
    sync_db.commit()


async def test_build_states_endpoint_removed(client):
    """GET /graph/build-states 已随 graph_build_state 表退役删除（前端零消费）。"""
    resp = await client.get("/api/v1/graph/build-states")
    assert resp.status_code == 404


async def test_graph_status_live_counts(client, sync_db):
    kb_id = _seed_kb_with_ledger(sync_db)
    _seed_ledger(sync_db, kb_id, "doc-1")
    resp = await client.get("/api/v1/graph/status", params={"collection": "kb"})
    assert resp.status_code == 200
    body = resp.json()
    assert body["collection"] == "kb"
    assert body["ready"] is True
    assert body["entity_count"] == 2 and body["relation_count"] == 1
    assert body["by_collection"]["kb"]["available"] is True


async def test_graph_status_ledger_fallback(client, sync_db, monkeypatch):
    """图实数不可达（存储抛错）→ 台账计数兜底，ready 仍可判 true。"""
    kb_id = _seed_kb_with_ledger(sync_db)
    _seed_ledger(sync_db, kb_id, "doc-1")

    def _boom(scope):
        raise RuntimeError("neo4j down")

    monkeypatch.setattr(
        "foundation.engine.provider.graph.factory.GraphStorageFactory.get_storage",
        classmethod(lambda cls, name, config=None: SimpleNamespace(graph_stats=_boom)),
    )
    resp = await client.get("/api/v1/graph/status", params={"collection": "kb"})
    assert resp.status_code == 200
    body = resp.json()
    assert body["ready"] is True  # 台账 node_count 快照兜底
    assert body["entity_count"] == 2 and body["relation_count"] == 1
    assert body["document_count"] == 1
    assert body["by_collection"]["kb"]["available"] is False


async def test_graph_status_scope_discovery_from_operations(client, sync_db, monkeypatch):
    """collection 缺省：作用域发现走 knowledge_operations(graph_build) 的 kb 域。"""
    from foundation.domains.graph.services.build.ledger import ledger_scopes

    kb_id = _seed_kb_with_ledger(sync_db)
    _seed_ledger(sync_db, kb_id, "doc-1")
    # 真实发现实现：KB 域反查（fixture 打桩的 get_sync_db 指向同库）
    monkeypatch.setattr(graph_status, "_ledger_scopes", lambda: ledger_scopes(sync_db))
    resp = await client.get("/api/v1/graph/status")
    assert resp.status_code == 200
    body = resp.json()
    assert body["collection"] == ""
    assert "kb" in body["by_collection"]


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
