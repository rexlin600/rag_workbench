"""pipeline 任务行为测试：提交/查询/取消 + 文件上传 + 文档统一视图。"""

from __future__ import annotations

import pytest

from foundation.domains.pipeline.models.pipeline_artifact import PipelineArtifact
from foundation.domains.pipeline.models.pipeline_job import PipelineJob as JobRow
from tests.server.pipeline.conftest import write_artifact_file

pytestmark = pytest.mark.asyncio


# ─── 任务提交与查询 ──────────────────────────────────────────────────────────



async def test_list_jobs_filter_by_type(app, client, manager, bound_kb):
    manager.enqueue(
        "graph",
        {"file_path": "/tmp/a.jsonl", "collection_name": "lib1", "knowledge_base_id": bound_kb},
        label="g1",
    )
    manager.submit(
        "load",
        {"file_path": "/tmp/a.txt", "loader_id": "t"},
        label="l1",
        enqueue_only=True,
    )
    resp = await client.get("/api/v1/pipeline/jobs", params={"job_type": "graph_extract"})
    assert resp.status_code == 200
    body = resp.json()
    assert body["total"] == 1
    assert body["items"][0]["job_type"] == "graph_extract"
    assert set(body.keys()) >= {"items", "total", "page", "size"}

    resp = await client.get("/api/v1/pipeline/jobs", params={"status": "queued"})
    assert resp.status_code == 200
    assert resp.json()["total"] >= 1


async def test_get_job_404(app, client, manager):
    resp = await client.get("/api/v1/pipeline/jobs/none")
    assert resp.status_code == 404


async def test_cancel_graph_job(app, client, manager, bound_kb):
    job = manager.enqueue(
        "graph",
        {"file_path": "/tmp/a.jsonl", "collection_name": "lib1", "knowledge_base_id": bound_kb},
        label="g-cancel",
    )
    resp = await client.delete(f"/api/v1/pipeline/jobs/{job.id}")
    assert resp.status_code == 204, resp.text
    detail = (await client.get(f"/api/v1/pipeline/jobs/{job.id}")).json()
    assert detail["status"] == "canceled"
    # 重复取消幂等 204；终态 done/error 才冲突
    resp = await client.delete(f"/api/v1/pipeline/jobs/{job.id}")
    assert resp.status_code == 204


async def test_cancel_missing_job_404(app, client, manager):
    resp = await client.delete("/api/v1/pipeline/jobs/none")
    assert resp.status_code == 404


# ─── 文件上传 ────────────────────────────────────────────────────────────────


async def test_upload_file_valid_and_invalid(app, client):
    resp = await client.post(
        "/api/v1/pipeline/files/uploads",
        files={"file": ("hello.txt", b"hello world", "text/plain")},
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["file_name"] == "hello.txt"
    assert body["file_type"] == "txt"
    assert body["valid"] is True
    assert body["size_bytes"] == len(b"hello world")

    resp = await client.post(
        "/api/v1/pipeline/files/uploads",
        files={"file": ("evil.xyz", b"data", "application/octet-stream")},
    )
    body = resp.json()
    assert body["valid"] is False
    assert body["reason"]



# ─── 文档统一视图 G3 ─────────────────────────────────────────────────────────


def _seed_doc(sync_db, doc_id: str, file_name: str, **kwargs):
    rows = []
    load_row = PipelineArtifact(
        stage="load",
        artifact_id=kwargs.get("load_artifact", f"load-{doc_id}"),
        doc_id=doc_id,
        doc_name=file_name,
        doc_category="txt",
        doc_size=100,
        status="completed",
        item_count=1,
    )
    sync_db.add(load_row)
    rows.append(load_row)
    if kwargs.get("chunk_failed"):
        sync_db.add(
            PipelineArtifact(
                stage="chunk",
                artifact_id=f"chunk-{doc_id}-f",
                doc_id=doc_id,
                doc_name=file_name,
                status="failed",
                error_message="切块失败原因",
                job_id=kwargs.get("job_id"),
            )
        )
    elif kwargs.get("chunk_done"):
        sync_db.add(
            PipelineArtifact(
                stage="chunk",
                artifact_id=f"chunk-{doc_id}",
                doc_id=doc_id,
                doc_name=file_name,
                status="completed",
                item_count=7,
            )
        )
    if kwargs.get("embed_done"):
        sync_db.add(
            PipelineArtifact(
                stage="embed",
                artifact_id=f"embed-{doc_id}",
                doc_id=doc_id,
                doc_name=file_name,
                status="completed",
                item_count=9,
            )
        )
    sync_db.commit()
    return rows


async def test_documents_empty(app, client, sync_db):
    resp = await client.get("/api/v1/pipeline/documents")
    assert resp.status_code == 200
    assert resp.json() == {"items": [], "total": 0, "page": 1, "size": 20}


async def test_documents_arrival_states(app, client, sync_db):
    _seed_doc(sync_db, "doc-a", "a.txt", chunk_done=True, embed_done=True)
    _seed_doc(sync_db, "doc-b", "b.txt", chunk_failed=True)
    _seed_doc(sync_db, "doc-c", "c.txt")

    resp = await client.get("/api/v1/pipeline/documents")
    assert resp.status_code == 200
    body = resp.json()
    assert body["total"] == 3
    by_name = {item["file_name"]: item for item in body["items"]}
    assert by_name["a.txt"]["status"] == "embedded"
    assert by_name["a.txt"]["chunk_count"] == 7
    assert by_name["a.txt"]["vector_count"] == 9
    assert by_name["b.txt"]["status"] == "failed"
    assert by_name["b.txt"]["fail_stage"] == "chunk"
    assert by_name["b.txt"]["fail_reason"] == "切块失败原因"
    assert by_name["c.txt"]["status"] == "parsed"
    assert by_name["c.txt"]["library"] == {"provider": "", "db": "", "collection": ""}

    resp = await client.get("/api/v1/pipeline/documents", params={"status": "failed"})
    assert resp.status_code == 200
    assert resp.json()["total"] == 1

    # provider/db/collection 组合过滤（决策 #4）：collection 未登记 → 空 provider/db
    resp = await client.get(
        "/api/v1/pipeline/documents", params={"provider": "milvus"}
    )
    assert resp.json()["total"] == 0
    resp = await client.get(
        "/api/v1/pipeline/documents", params={"collection": "no-such"}
    )
    assert resp.json()["total"] == 0


async def test_documents_active_job_progress(app, client, sync_db):
    job = JobRow(
        id="job-1",
        job_type="chunk",
        label="d.txt",
        status="running",
        progress={"value": 40, "message": "切块中"},
    )
    sync_db.add(job)
    _seed_doc(sync_db, "doc-d", "d.txt", chunk_failed=True, job_id="job-1")
    from sqlalchemy import select

    row = sync_db.execute(
        select(PipelineArtifact).where(PipelineArtifact.artifact_id == "chunk-doc-d-f")
    ).scalars().one()
    row.status = "processing"
    row.error_message = None
    sync_db.add(row)
    sync_db.commit()

    resp = await client.get("/api/v1/pipeline/documents")
    item = next(i for i in resp.json()["items"] if i["file_name"] == "d.txt")
    assert item["active_job_id"] == "job-1"
    assert item["active_stage"] == "chunk"
    assert item["progress"]["value"] == 40


async def test_documents_library_ref_and_filters(app, client, sync_db):
    """library 推导（决策 #4）：collection 命中配置表 → provider/db 带出；
    provider/db/collection 三 query 组合过滤。"""
    from foundation.domains.pipeline.models.collection_metadata import (
        CollectionMetadata,
    )

    sync_db.add(CollectionMetadata(
        provider="milvus", vector_db_name="default", collection_name="kb-books",
        dimension=1024,
    ))
    sync_db.commit()

    _seed_doc(sync_db, "doc-e", "e.txt", chunk_done=True, embed_done=True)
    # 给产物补 collection_name（graph 阶段产物 metadata）
    from sqlalchemy import select

    row = sync_db.execute(
        select(PipelineArtifact).where(PipelineArtifact.doc_id == "doc-e", PipelineArtifact.stage == "embed")
    ).scalars().one()
    row.metadata_json = {"collection_name": "kb-books"}
    sync_db.add(PipelineArtifact(
        stage="graph_index",
        artifact_id="gi-doc-e",
        doc_id="doc-e",
        doc_name="e.txt",
        status="completed",
        metadata_json={"collection_name": "kb-books"},
        item_count=3,
    ))
    sync_db.commit()

    resp = await client.get("/api/v1/pipeline/documents")
    item = next(i for i in resp.json()["items"] if i["file_name"] == "e.txt")
    assert item["library"] == {
        "provider": "milvus", "db": "default", "collection": "kb-books",
    }

    # 三 query 组合过滤
    resp = await client.get("/api/v1/pipeline/documents", params={"provider": "milvus"})
    assert resp.json()["total"] == 1
    resp = await client.get("/api/v1/pipeline/documents", params={"db": "default"})
    assert resp.json()["total"] == 1
    resp = await client.get(
        "/api/v1/pipeline/documents",
        params={"provider": "milvus", "db": "default", "collection": "kb-books"},
    )
    assert resp.json()["total"] == 1
    # 未登记 collection → provider/db 空串，只回 collection
    _seed_doc(sync_db, "doc-f", "f.txt")
    sync_db.add(PipelineArtifact(
        stage="graph", artifact_id="g-doc-f", doc_id="doc-f", doc_name="f.txt",
        status="completed", metadata_json={"collection_name": "unregistered"}, item_count=1,
    ))
    sync_db.commit()
    resp = await client.get("/api/v1/pipeline/documents")
    item = next(i for i in resp.json()["items"] if i["file_name"] == "f.txt")
    assert item["library"] == {"provider": "", "db": "", "collection": "unregistered"}
    resp = await client.get(
        "/api/v1/pipeline/documents", params={"provider": "milvus", "db": "default", "collection": "unregistered"}
    )
    assert resp.json()["total"] == 0
