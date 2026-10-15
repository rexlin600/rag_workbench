"""pipeline 任务行为测试：提交/查询/取消 + 文件上传 + 文档统一视图。"""

from __future__ import annotations

import pytest

from foundation.domains.pipeline.models.pipeline_artifact import PipelineArtifact
from foundation.domains.pipeline.models.pipeline_job import PipelineJob as JobRow
from tests.server.pipeline.conftest import write_artifact_file

pytestmark = pytest.mark.asyncio


# ─── 任务提交与查询 ──────────────────────────────────────────────────────────


async def test_create_load_job_with_file_path(app, client, manager, tmp_path):
    file_path = tmp_path / "doc.txt"
    file_path.write_text("hello", encoding="utf-8")
    resp = await client.post(
        "/api/v1/pipeline/jobs",
        json={
            "job_type": "load",
            "params": {"file_path": str(file_path), "loader_id": "text_loader"},
        },
    )
    assert resp.status_code == 201, resp.text
    body = resp.json()
    assert body["job_type"] == "load"
    assert body["status"] in ("queued", "running", "done")
    assert body["label"] == "doc.txt"
    # 假 runner 异步发布，progress 允许尚未落库（None）
    assert body["progress"] is None or body["progress"].get("message")


async def test_create_load_job_missing_loader_id_422(app, client, manager):
    resp = await client.post(
        "/api/v1/pipeline/jobs",
        json={"job_type": "load", "params": {"file_path": "/tmp/x.txt"}},
    )
    assert resp.status_code == 422
    assert resp.json()["code"] == "invalid_request"


async def test_create_load_job_file_id_not_found_422(app, client, manager):
    resp = await client.post(
        "/api/v1/pipeline/jobs",
        json={
            "job_type": "load",
            "params": {"file_id": "nope.txt", "loader_id": "text_loader"},
        },
    )
    assert resp.status_code == 422


async def test_create_chunk_job_missing_params_422(app, client, manager):
    resp = await client.post(
        "/api/v1/pipeline/jobs",
        json={"job_type": "chunk", "params": {"file_id": "abc"}},
    )
    assert resp.status_code == 422


async def test_create_embed_job_invalid_source_type_422(app, client, manager):
    resp = await client.post(
        "/api/v1/pipeline/jobs",
        json={
            "job_type": "embed",
            "params": {
                "source_type": "bad",
                "source_id": "s1",
                "provider": "p",
                "model_name": "m",
            },
        },
    )
    assert resp.status_code == 422


async def test_create_store_job_bad_dimension_422(app, client, manager):
    resp = await client.post(
        "/api/v1/pipeline/jobs",
        json={
            "job_type": "store",
            "params": {
                "file_path": "/tmp/e.jsonl",
                "provider": "Milvus",
                "vector_db_name": "Milvus",
                "collection_name": "c1",
                "dimension": 0,
            },
        },
    )
    assert resp.status_code == 422


async def test_create_graph_extract_job_enqueued(
    app, client, manager, sync_db, tmp_path, bound_kb
):
    chunk_file = write_artifact_file(
        tmp_path, "chunk-1", [{"id": "ck1", "content": "c"}],
        {"id": "chunk-art-1", "doc_id": "doc-1"},
    )
    sync_db.add(
        PipelineArtifact(
            stage="chunk",
            artifact_id="chunk-art-1",
            doc_id="doc-1",
            file_path=str(chunk_file),
        )
    )
    sync_db.commit()
    resp = await client.post(
        "/api/v1/pipeline/jobs",
        json={
            "job_type": "graph_extract",
            "params": {
                "file_ids": ["chunk-art-1"],
                "collection_name": "lib1",
                "window_overlap": 5,
            },
        },
    )
    assert resp.status_code == 422  # window_overlap >= window_size

    resp = await client.post(
        "/api/v1/pipeline/jobs",
        json={
            "job_type": "graph_extract",
            "params": {
                "file_ids": ["chunk-art-1"],
                "collection_name": "lib1",
            },
        },
    )
    assert resp.status_code == 201, resp.text
    body = resp.json()
    assert body["job_type"] == "graph_extract"
    assert body["status"] == "queued"
    assert body["label"] == "lib1:graph"
    # 任务表存 manager 值 graph
    row = sync_db.get(JobRow, body["id"])
    assert row.job_type == "graph"


async def test_create_graph_index_job_enqueued(app, client, manager, bound_kb):
    resp = await client.post(
        "/api/v1/pipeline/jobs",
        json={
            "job_type": "graph_index",
            "params": {"collection_name": "lib1"},
        },
    )
    assert resp.status_code == 201
    assert resp.json()["job_type"] == "graph_index"


async def test_create_job_unknown_type_422(app, client, manager):
    resp = await client.post(
        "/api/v1/pipeline/jobs", json={"job_type": "magic", "params": {}}
    )
    assert resp.status_code == 422


async def test_list_jobs_filter_by_type(app, client, manager, bound_kb):
    await client.post(
        "/api/v1/pipeline/jobs",
        json={
            "job_type": "graph_extract",
            "params": {"file_path": "/tmp/a.jsonl", "collection_name": "lib1"},
        },
    )
    await client.post(
        "/api/v1/pipeline/jobs",
        json={"job_type": "load", "params": {"file_path": "/tmp/a.txt", "loader_id": "t"}},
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
    created = (
        await client.post(
            "/api/v1/pipeline/jobs",
            json={"job_type": "graph_extract", "params": {"file_path": "/tmp/a.jsonl", "collection_name": "lib1"}},
        )
    ).json()
    resp = await client.delete(f"/api/v1/pipeline/jobs/{created['id']}")
    assert resp.status_code == 204, resp.text
    detail = (await client.get(f"/api/v1/pipeline/jobs/{created['id']}")).json()
    assert detail["status"] == "canceled"
    # 重复取消幂等 204；终态 done/error 才冲突
    resp = await client.delete(f"/api/v1/pipeline/jobs/{created['id']}")
    assert resp.status_code == 204
    # 占位行联动置 failed
    from foundation.domains.pipeline.services.artifact_registry_service import (
        with_registry,
    )

    def _check(registry):
        return registry.find_by_artifact_id(f"pending:{created['id']}")

    row = with_registry(_check)
    assert row is not None and row.status == "failed"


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

    # file_id 可被 load 任务引用
    resp = await client.post(
        "/api/v1/pipeline/jobs",
        json={
            "job_type": "load",
            "params": {"file_id": body["file_id"], "loader_id": "text_loader"},
        },
    )
    assert resp.status_code == 201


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
