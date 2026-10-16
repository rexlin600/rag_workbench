"""pipeline 资源行为测试：加工记录（含 SSE）、切块预览、集合与向量。

阶段 2 · 目录表退役：/loaders 与 /chunk/strategies 目录 CRUD 端点已删除
（事实源改为 LoaderFactory / ChunkStrategyFactory 代码目录），仅保留
POST /chunk/strategies/previews 的行为测试。
"""

from __future__ import annotations

from typing import ClassVar

import pytest
from pydantic import BaseModel

from foundation.domains.pipeline.models.pipeline_artifact import PipelineArtifact
from foundation.domains.pipeline.schemas.resp.collection_resp import (
    CollectionInfo,
    CollectionListResponse,
)
from foundation.domains.pipeline.schemas.resp.pagination_resp import PaginationInfo
from tests.server.pipeline.conftest import write_artifact_file

pytestmark = pytest.mark.asyncio

# ─── 加工记录 ────────────────────────────────────────────────────────────────


@pytest.fixture
def seed_artifacts(sync_db, tmp_path):
    """load(doc-1) + chunk(art-chunk-1, doc-1) + embed(art-embed-1) 登记行与产物文件"""
    load_file = write_artifact_file(
        tmp_path, "load-doc-1",
        [{"id": "d1", "content": "hello"}, {"id": "d2", "content": "world"}],
        {"id": "art-load-1", "doc_id": "doc-1"},
    )
    chunk_file = write_artifact_file(
        tmp_path, "chunk-doc-1",
        [{"id": "c1", "content": "hello chunk"}],
        {"id": "art-chunk-1", "doc_id": "doc-1"},
    )
    sync_db.add(
        PipelineArtifact(
            stage="load", artifact_id="art-load-1", doc_id="doc-1",
            doc_name="doc.txt", doc_category="txt", doc_size=100,
            file_path=str(load_file), item_count=2, status="completed",
        )
    )
    sync_db.add(
        PipelineArtifact(
            stage="chunk", artifact_id="art-chunk-1", doc_id="doc-1",
            doc_name="doc.txt", doc_category="txt", doc_size=100,
            file_path=str(chunk_file), item_count=1, status="completed",
        )
    )
    sync_db.commit()
    return {"load_file": load_file, "chunk_file": chunk_file}


async def test_list_records_load_and_store(app, client, sync_db, seed_artifacts):
    resp = await client.get("/api/v1/pipeline/records/load")
    assert resp.status_code == 200
    body = resp.json()
    assert body["total"] == 1
    item = body["items"][0]
    assert item["id"] == "art-load-1"
    assert item["stage"] == "load"
    assert item["status"] == "completed"
    assert item["content_count"] == 2
    assert item["file_name"] == "doc.txt"

    # store 无登记行 → 空页
    resp = await client.get("/api/v1/pipeline/records/store")
    assert resp.status_code == 200
    assert resp.json() == {"items": [], "total": 0, "page": 1, "size": 20}

    # 未知阶段 → 404
    resp = await client.get("/api/v1/pipeline/records/bogus")
    assert resp.status_code == 404


async def test_get_record_detail_and_404(app, client, seed_artifacts):
    # load 阶段按 doc_id 定位（旧口径）
    resp = await client.get("/api/v1/pipeline/records/load/doc-1")
    assert resp.status_code == 200
    assert resp.json()["id"] == "art-load-1"

    # chunk 阶段按 artifact_id
    resp = await client.get("/api/v1/pipeline/records/chunk/art-chunk-1")
    assert resp.status_code == 200
    assert resp.json()["content_count"] == 1

    resp = await client.get("/api/v1/pipeline/records/chunk/nope")
    assert resp.status_code == 404


async def test_record_content_json_and_sse(app, client, seed_artifacts):
    resp = await client.get("/api/v1/pipeline/records/load/doc-1/content")
    assert resp.status_code == 200
    body = resp.json()
    assert body["total"] == 2
    assert {i["id"] for i in body["items"]} == {"d1", "d2"}

    resp = await client.get(
        "/api/v1/pipeline/records/load/doc-1/content",
        headers={"Accept": "text/event-stream"},
    )
    assert resp.status_code == 200
    assert resp.headers["content-type"].startswith("text/event-stream")
    text = resp.text
    assert "event: progress" in text
    assert "event: delta" in text
    assert "event: done" in text
    assert "d1" in text

    resp = await client.get("/api/v1/pipeline/records/load/ghost/content")
    assert resp.status_code == 404


async def test_delete_record_downstream_conflict_and_cascade(
    app, client, seed_artifacts
):
    # load 删除存在下游 chunk → 409
    resp = await client.delete("/api/v1/pipeline/records/load/doc-1")
    assert resp.status_code == 409
    # cascade → 204 且下游一并删除
    resp = await client.delete(
        "/api/v1/pipeline/records/load/doc-1", params={"cascade": "true"}
    )
    assert resp.status_code == 204
    resp = await client.get("/api/v1/pipeline/records/chunk/art-chunk-1")
    assert resp.status_code == 404
    resp = await client.get("/api/v1/pipeline/records/load/doc-1")
    assert resp.status_code == 404


async def test_delete_record_missing_404(app, client, seed_artifacts):
    resp = await client.delete("/api/v1/pipeline/records/embed/ghost")
    assert resp.status_code == 404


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
