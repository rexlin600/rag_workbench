"""pipeline 资源行为测试：切块预览、集合与向量。

阶段 2 · 目录表退役：/loaders 与 /chunk/strategies 目录 CRUD 端点已删除
（事实源改为 LoaderFactory / ChunkStrategyFactory 代码目录），仅保留
POST /chunk/strategies/previews 的行为测试。
阶段 3 · 产物登记退役：/pipeline/records 加工记录端点已删除。
"""

from __future__ import annotations

from typing import ClassVar

import pytest
from pydantic import BaseModel

from foundation.domains.pipeline.schemas.resp.collection_resp import (
    CollectionInfo,
    CollectionListResponse,
)
from foundation.domains.pipeline.schemas.resp.pagination_resp import PaginationInfo

pytestmark = pytest.mark.asyncio


# ─── 切块预览（POST /chunk/strategies/previews；目录 CRUD 已随目录表退役）────


async def test_chunk_preview_missing_doc_404(app, client):
    resp = await client.post(
        "/api/v1/chunk/strategies/previews",
        json={"file_id": "ghost", "chunk_strategy_params": {}},
    )
    assert resp.status_code == 404


async def test_chunk_preview_success(app, client, sync_db, monkeypatch):
    class FakeChunkService:
        def _load_document_by_id(self, file_id):
            return {"documents": [{"content": "第一段。第二段。"}]}

        def preview_separator_chunks(self, file_id, params, max_examples, sample_chars, content_limit):
            return {
                "source_item_count": 1,
                "sample_item_count": 1,
                "sample_chunk_count": 2,
                "sample_truncated": False,
                "examples": [
                    {"index": 1, "content": "第一段。"},
                    {"index": 2, "content": "第二段。"},
                ],
            }


    monkeypatch.setattr(
        "foundation.domains.pipeline.services.chunk_pipeline_service.ChunkDocumentService",
        FakeChunkService,
    )
    resp = await client.post(
        "/api/v1/chunk/strategies/previews",
        json={"file_id": "doc-1", "chunk_strategy_params": {}, "max_examples": 2},
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["chunks"] == ["第一段。", "第二段。"]
    assert body["total"] == 2
    assert body["warnings"] == []

    # 父层分隔符非法正则 → warning
    resp = await client.post(
        "/api/v1/chunk/strategies/previews",
        json={
            "file_id": "doc-1",
            "parent_separator": "([unclosed",
            "is_separator_regex": True,
        },
    )
    assert resp.status_code == 200
    assert resp.json()["warnings"]


# ─── 集合与向量 ──────────────────────────────────────────────────────────────


class _FakeVector:
    def __init__(self, id, content="text"):
        self.id = id
        self.content = content
        self.vector = [0.1, 0.2]
        self.metadata = {"doc": "d1"}
        self.custom_fields = {"extra": 1}


@pytest.fixture
def fake_vector_services(monkeypatch):
    """替身集合/向量服务：避免真实连接向量库"""
    import sys

    vector_module = sys.modules["server.routers.pipeline.vector_collection_router"]

    created: list[CollectionCreateStub] = []

    class CollectionCreateStub(BaseModel):
        name: str
        dimension: int

    class FakeCollectionService:
        def __init__(self, session):
            self.session = session

        async def list_collections(self, provider, db, page, page_size, **kwargs):
            items = [
                CollectionInfo(
                    name=c.name, dimension=c.dimension, metric_type="COSINE",
                    fields_schema={"content": "str"},
                )
                for c in created
            ]
            return CollectionListResponse(
                items=items,
                pagination=PaginationInfo(
                    page=page, page_size=page_size, total=len(items),
                    total_pages=1,
                ),
            )

        async def get_collection(self, provider, db, name):
            for c in created:
                if c.name == name:
                    return CollectionInfo(name=c.name, dimension=c.dimension)
            return None

        async def create_collection(self, provider, db, data):
            stub = CollectionCreateStub(name=data.name, dimension=data.dimension)
            created.append(stub)
            return CollectionInfo(name=data.name, dimension=data.dimension)

        async def delete_collection(self, provider, db, name):
            before = len(created)
            created[:] = [c for c in created if c.name != name]
            return len(created) != before

    class FakeVectorDataManageService:
        vectors: ClassVar[list[_FakeVector]] = [_FakeVector("v1"), _FakeVector("v2")]

        def __init__(self, session):
            self.session = session

        async def query_vectors(self, provider, db, collection, page, page_size, expr=None):
            from foundation.engine.provider.vector.base import VectorDataListResponse

            return VectorDataListResponse(
                items=list(self.vectors), total=len(self.vectors),
                page=page, page_size=page_size, total_pages=1,
            )

        async def get_vector_by_id(self, provider, db, collection, vector_id):
            return next((v for v in self.vectors if v.id == vector_id), None)

        async def delete_vectors(self, provider, db, collection, ids):
            FakeVectorDataManageService.vectors = [
                v for v in self.vectors if v.id not in ids
            ]
            return len(ids)

    monkeypatch.setattr(vector_module, "CollectionService", FakeCollectionService)
    monkeypatch.setattr(
        vector_module, "VectorDataManageService", FakeVectorDataManageService
    )
    return {"created": created, "vector_service": FakeVectorDataManageService}


async def test_vector_collections_crud(app, client, fake_vector_services):
    resp = await client.get("/api/v1/vector/stores/Milvus/prod/collections")
    assert resp.status_code == 200
    assert resp.json()["total"] == 0

    resp = await client.post(
        "/api/v1/vector/stores/Milvus/prod/collections",
        json={"name": "my_coll", "dimension": 8},
    )
    assert resp.status_code == 201, resp.text
    view = resp.json()
    assert view["name"] == "my_coll"
    assert view["dimension"] == 8
    assert view["provider"] == "Milvus"
    assert view["db"] == "prod"

    resp = await client.get("/api/v1/vector/stores/Milvus/prod/collections")
    body = resp.json()
    assert body["total"] == 1
    assert body["items"][0]["schema_fields"] == [{"name": "content", "type": "str"}]

    resp = await client.get("/api/v1/vector/stores/Milvus/prod/collections/my_coll")
    assert resp.status_code == 200
    resp = await client.get("/api/v1/vector/stores/Milvus/prod/collections/ghost")
    assert resp.status_code == 404

    resp = await client.delete("/api/v1/vector/stores/Milvus/prod/collections/my_coll")
    assert resp.status_code == 204
    resp = await client.delete("/api/v1/vector/stores/Milvus/prod/collections/my_coll")
    assert resp.status_code == 404


async def test_vector_items(app, client, fake_vector_services):
    resp = await client.get(
        "/api/v1/vector/stores/Milvus/prod/collections/any/vectors"
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["total"] == 2
    assert body["items"][0]["id"] == "v1"
    assert body["items"][0]["vector"] == [0.1, 0.2]
    assert body["items"][0]["custom_fields"] == {"extra": 1}

    resp = await client.get(
        "/api/v1/vector/stores/Milvus/prod/collections/any/vectors/v1"
    )
    assert resp.status_code == 200
    assert resp.json()["content"] == "text"
    resp = await client.get(
        "/api/v1/vector/stores/Milvus/prod/collections/any/vectors/ghost"
    )
    assert resp.status_code == 404

    # 批量删除（请求体 ids）→ 204 无响应体
    resp = await client.request(
        "DELETE",
        "/api/v1/vector/stores/Milvus/prod/collections/any/vectors",
        json={"ids": ["v1", "v2"]},
    )
    assert resp.status_code == 204
    assert resp.content == b""
    resp = await client.get(
        "/api/v1/vector/stores/Milvus/prod/collections/any/vectors"
    )
    assert resp.json()["total"] == 0
