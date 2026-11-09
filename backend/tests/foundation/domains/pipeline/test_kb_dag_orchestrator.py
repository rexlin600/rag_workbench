"""KB 直配 DAG 编排器测试（阶段服务打桩；同步会话贴近 worker 线程形态）。

JSONB 化口径：阶段断言读 attempt.trace；索引状态断言读
version.index_states[str(revision_id)]；修订聚合断言 revision.coverage。
"""

from __future__ import annotations

import uuid

import pytest
from sqlalchemy import BigInteger, create_engine, select
from sqlalchemy.ext.compiler import compiles
from sqlmodel import SQLModel, Session

from foundation.domains.ai_config.models.embedding_config import EmbeddingConfig
from foundation.domains.ai_config.models.file_storage import FileStorage
from foundation.domains.ai_config.models.vector_database import VectorDatabase
from foundation.domains.pipeline.models.document_processing import (
    DocumentProcessingAttempt,
)
from foundation.domains.pipeline.models.kb_config import KnowledgeBaseConfig
from foundation.domains.pipeline.models.kb_index import KnowledgeIndexRevision
from foundation.domains.pipeline.models.knowledge_base import KnowledgeBase
from foundation.domains.pipeline.models.knowledge_document import (
    DocumentVersion,
    KnowledgeDocument,
)
from foundation.domains.pipeline.services.kb_dag_orchestrator import (
    KBDagOrchestrator,
)


@compiles(BigInteger, "sqlite")
def _bigint_sqlite(type_, compiler, **kw):
    return "INTEGER"


_TABLES = [
    FileStorage.__table__,
    EmbeddingConfig.__table__,
    VectorDatabase.__table__,
    KnowledgeBase.__table__,
    KnowledgeBaseConfig.__table__,
    KnowledgeIndexRevision.__table__,
    KnowledgeDocument.__table__,
    DocumentVersion.__table__,
    DocumentProcessingAttempt.__table__,
]


@pytest.fixture
def session():
    engine = create_engine("sqlite://", echo=False)
    SQLModel.metadata.create_all(engine, tables=_TABLES)
    with Session(engine) as sess:
        yield sess


class _FakeManager:
    def __init__(self):
        self.enqueued: list[tuple[str, dict]] = []

    def enqueue(self, job_type, params, label=""):
        self.enqueued.append((job_type, params))
        return type("J", (), {"id": "fake"})


def _init_trace(*, graph_enabled: bool, questions_enabled: bool = False) -> list[dict]:
    """与 intake 预建同构的 trace 初值。"""

    def element(stage: str, status: str) -> dict:
        return {
            "stage": stage, "status": status, "progress": 0.0, "retry_count": 0,
            "queue_task_id": None, "error_code": None, "error_detail": None,
            "started_at": None, "finished_at": None, "artifacts": [],
        }

    trace = [element("source_stored", "succeeded")]
    trace[0]["progress"] = 100
    for stage in ("parse", "chunk", "embed", "vector_index", "queryable"):
        trace.append(element(stage, "queued"))
    trace.append(element("summary", "queued"))
    trace.append(element("auto_tag", "queued"))
    trace.append(element("questions", "queued" if questions_enabled else "skipped"))
    for stage in ("graph_extract", "graph_index"):
        trace.append(element(stage, "queued" if graph_enabled else "skipped"))
    return trace


def _seed_full_attempt(session: Session, *, graph_enabled: bool = False) -> dict:
    storage = FileStorage(storage_type="local", storage_name="local-default", is_builtin=True)
    embed = EmbeddingConfig(
        provider="Alibaba", provider_display_name="阿里云", model_name="text-embedding-v4",
        model_display_name="t", is_local=False, dimensions=[1024],
        model_key="k", deleted_flag=False,
    )
    vdb = VectorDatabase(
        provider="Zilliz", provider_display_name="Z", vector_db_name="milvus-prod",
        vector_db_display_name="m", engine_type="milvus", hybrid_support="native",
        is_local=True, enable=True, enabled=True, parameters=[], deleted_flag=False,
    )
    session.add_all([storage, embed, vdb])
    session.flush()
    kb = KnowledgeBase(
        name="DAG 库", status="draft", settings={},
        storage_instance_id=storage.id, config_revision=1,
    )
    session.add(kb)
    session.flush()
    session.add(
        KnowledgeBaseConfig(
            knowledge_base_id=kb.id,
            embedding_config_id=embed.id,
            vector_database_id=vdb.id,
            parser_routes=[],
            chunk_strategy_code="simple",
            # CHECK 约束：graph_enabled 要求 graph_store_id + 抽取 LLM 同时非空
            #（sqlite 不强制 FK，占位 ID 即可满足）
            graph_enabled=graph_enabled,
            graph_store_id=1 if graph_enabled else None,
            graph_extract_llm_config_id=1 if graph_enabled else None,
        )
    )
    document = KnowledgeDocument(knowledge_base_id=kb.id, title="doc.txt")
    session.add(document)
    session.flush()
    version = DocumentVersion(
        document_id=document.id, version_no=1, content_hash="h" * 64,
        mime_type="text/plain", bytes=10,
    )
    session.add(version)
    session.flush()
    document.current_version_id = version.id
    revision = KnowledgeIndexRevision(
        knowledge_base_id=kb.id, revision=1, state="provisioning",
        config_revision=1, model_bindings_snapshot={}, processing_config_snapshot={},
        index_config_snapshot={}, compatibility_fingerprint="f" * 64,
    )
    session.add(revision)
    session.flush()
    version.index_states = {
        str(revision.id): {
            "query_state": "pending",
            "graph_state": "pending" if graph_enabled else "not_requested",
            "active_attempt_id": None,
            "chunk_count": 0,
            "vector_count": 0,
            "indexed_at": None,
        }
    }
    fencing = uuid.uuid4()
    attempt = DocumentProcessingAttempt(
        document_version_id=version.id, index_revision_id=revision.id,
        status="queued",
        effective_config_snapshot={
            "chunk": {"chunk_strategy_code": "simple", "chunk_params": {}, "overrides": {}},
            "parser": {},
            "enrichment": {"summary": True, "auto_tag": True, "questions": False,
                            "graph": graph_enabled},
        },
        resource_snapshot={
            "storage": {"instance_id": storage.id, "object_key": f"kb/{kb.id}/x.txt",
                         "checksum": "c" * 64, "bytes": 10},
            "collection": {"id": 1, "physical_name": f"kb_{kb.id}_r1_primary",
                            "dimension": 1024, "provider": "Zilliz", "vector_db_name": "milvus-prod"},
            "embedding": {"provider": "Alibaba", "model_name": "text-embedding-v4",
                           "dimension": 1024, "max_input_length": None},
            "graph": {"graph_store_id": 1 if graph_enabled else None, "namespace": f"kb_{kb.id}"},
        },
        fencing_token=fencing,
        trace=_init_trace(graph_enabled=graph_enabled),
    )
    session.add(attempt)
    session.commit()
    return {"attempt": attempt, "kb": kb, "fencing": str(fencing), "manager": _FakeManager()}


def _stub_chain(monkeypatch, tmp_path, *, fail_stage: str | None = None):
    """打桩四段主链：parse/chunk/embed 返回伪路径，store 返回计数；fail_stage 可注入失败。"""
    orch_mod = "foundation.domains.pipeline.services.kb_dag_orchestrator.KBDagOrchestrator"
    source = tmp_path / "src.txt"
    source.write_bytes(b"data")

    def _materialize(self, attempt, file_ext=""):
        return str(source)

    def _parse(self, attempt_id, local_path, loader_id, effective, file_ext=""):
        if fail_stage == "parse":
            raise RuntimeError("parse boom")
        out = tmp_path / "loaded_abc.jsonl"
        out.write_text("{}")
        return str(out), "doc42"

    def _chunk(self, attempt_id, file_id, strategy, params):
        if fail_stage == "chunk":
            raise RuntimeError("chunk boom")
        out = tmp_path / f"{file_id}_chunked.jsonl"
        out.write_text("{}")
        return {"success": True, "file_path": str(out),
                "metadata": {"chunk": {"total": 7}}}

    def _embed(self, attempt_id, chunk_id, binding, resources):
        if fail_stage == "embed":
            raise RuntimeError("embed boom")
        out = tmp_path / f"{chunk_id}_embedded.jsonl"
        out.write_text("{}")
        return str(out)

    def _store(self, attempt_id, embedded_path, collection, binding):
        if fail_stage == "vector_index":
            raise RuntimeError("store boom")
        return 7

    monkeypatch.setattr(orch_mod + "._materialize_source", _materialize)
    monkeypatch.setattr(orch_mod + "._run_parse", _parse)
    monkeypatch.setattr(orch_mod + "._run_chunk", _chunk)
    monkeypatch.setattr(orch_mod + "._run_embed", _embed)
    monkeypatch.setattr(orch_mod + "._run_vector_index", _store)


def _stages(session, attempt_id):
    attempt = session.get(DocumentProcessingAttempt, attempt_id)
    return {item["stage"]: item["status"] for item in (attempt.trace or [])}


def _index_state(session, attempt_id):
    attempt = session.get(DocumentProcessingAttempt, attempt_id)
    version = session.get(DocumentVersion, attempt.document_version_id)
    return version.index_states[str(attempt.index_revision_id)]


def test_main_chain_success_queryable_and_activate(session, monkeypatch, tmp_path):
    env = _seed_full_attempt(session)
    _stub_chain(monkeypatch, tmp_path)
    KBDagOrchestrator(session, env["manager"]).run(env["attempt"].id, env["fencing"])

    attempt = session.get(DocumentProcessingAttempt, env["attempt"].id)
    assert attempt.status == "queryable"
    stages = _stages(session, env["attempt"].id)
    for stage in ("parse", "chunk", "embed", "vector_index", "queryable"):
        assert stages[stage] == "succeeded", stage
    # LLM 富化三件套：queued → pending 标注（不阻塞已完成的 queryable）
    assert stages["summary"] == "skipped" and stages["auto_tag"] == "skipped"
    # 索引状态可查询 + 认领 + 计数
    state = _index_state(session, env["attempt"].id)
    assert state["query_state"] == "queryable"
    assert state["active_attempt_id"] == attempt.id
    assert state["chunk_count"] == 7 and state["vector_count"] == 7
    assert state["indexed_at"]
    # 主链阶段产物登记进 trace（parse 产物含 loader 与文件路径）
    parse_item = next(i for i in attempt.trace if i["stage"] == "parse")
    assert parse_item["artifacts"][0]["artifact_type"] == "parse_output"
    assert parse_item["artifacts"][0]["metadata"]["loader"]
    # 修订激活 + 回填 + 覆盖聚合
    revision = session.get(KnowledgeIndexRevision, env["attempt"].index_revision_id)
    assert revision.state == "active"
    kb = session.get(KnowledgeBase, revision.knowledge_base_id)
    assert kb.active_index_revision_id == revision.id
    assert revision.coverage == {
        "document_total": 1, "document_queryable": 1, "document_failed": 0,
    }
    # 图谱未启用：graph 段保持 skipped，不入队
    assert stages["graph_extract"] == "skipped"
    assert env["manager"].enqueued == []


def test_main_chain_failure_fails_attempt(session, monkeypatch, tmp_path):
    env = _seed_full_attempt(session)
    _stub_chain(monkeypatch, tmp_path, fail_stage="chunk")
    KBDagOrchestrator(session, env["manager"]).run(env["attempt"].id, env["fencing"])

    attempt = session.get(DocumentProcessingAttempt, env["attempt"].id)
    assert attempt.status == "failed"
    assert "chunk boom" in attempt.error["message"]
    stages = _stages(session, env["attempt"].id)
    assert stages["parse"] == "succeeded"
    assert stages["chunk"] == "failed"
    assert stages["embed"] == "skipped"  # 未执行的后续段不误标失败
    state = _index_state(session, env["attempt"].id)
    assert state["query_state"] == "failed"
    revision = session.get(KnowledgeIndexRevision, env["attempt"].index_revision_id)
    assert revision.state == "provisioning"  # 不激活
    assert revision.coverage == {
        "document_total": 1, "document_queryable": 0, "document_failed": 1,
    }

    # 失败原因冻结进 trace：失败阶段带具体异常消息，排队中阶段标注跳过原因
    trace_items = {item["stage"]: item for item in (attempt.trace or [])}
    assert "chunk boom" in trace_items["chunk"]["message"]
    assert trace_items["embed"]["message"] == "前置阶段失败，已跳过"
    assert "message" not in trace_items["parse"]


def test_fencing_rejects_cancelled_attempt(session, monkeypatch, tmp_path):
    env = _seed_full_attempt(session)
    env["attempt"].status = "cancelled"
    session.commit()
    _stub_chain(monkeypatch, tmp_path)
    KBDagOrchestrator(session, env["manager"]).run(env["attempt"].id, env["fencing"])

    stages = _stages(session, env["attempt"].id)
    assert stages["parse"] == "cancelled"
    state = _index_state(session, env["attempt"].id)
    assert state["query_state"] == "pending"  # 迟到执行不触碰索引状态


def test_fencing_rejects_wrong_token(session, monkeypatch, tmp_path):
    env = _seed_full_attempt(session)
    _stub_chain(monkeypatch, tmp_path)
    KBDagOrchestrator(session, env["manager"]).run(env["attempt"].id, str(uuid.uuid4()))

    attempt = session.get(DocumentProcessingAttempt, env["attempt"].id)
    assert attempt.status == "queued"  # 完全不执行


def test_graph_enabled_enqueues_graph_jobs(session, monkeypatch, tmp_path):
    env = _seed_full_attempt(session, graph_enabled=True)
    _stub_chain(monkeypatch, tmp_path)
    KBDagOrchestrator(session, env["manager"]).run(env["attempt"].id, env["fencing"])

    attempt = session.get(DocumentProcessingAttempt, env["attempt"].id)
    assert attempt.status == "queryable"  # 主链完成不阻塞富化/图谱
    assert len(env["manager"].enqueued) == 1
    job_type, params = env["manager"].enqueued[0]
    assert job_type == "graph"
    assert params["attempt_id"] == env["attempt"].id
    assert params["runtime_snapshot"]["resources"]["graph_store_id"] == 1
    assert params["file_ids"]  # 携带切块产物句柄


def test_record_stage_progress_updates_trace(session):
    from foundation.domains.pipeline.services.kb_dag_orchestrator import (
        record_stage_progress,
    )

    env = _seed_full_attempt(session)
    record_stage_progress(session, env["attempt"].id, "graph_extract", 150.0)
    attempt = session.get(DocumentProcessingAttempt, env["attempt"].id)
    item = next(i for i in attempt.trace if i["stage"] == "graph_extract")
    assert item["progress"] == 100.0  # 越界钳制


def _stage_progress(session: Session, attempt_id: int, stage: str):
    attempt = session.get(DocumentProcessingAttempt, attempt_id)
    return next(i for i in (attempt.trace or []) if i["stage"] == stage).get("progress")


def test_stage_progress_written_to_trace(session, monkeypatch):
    """主链三阶段把实时进度回写 trace（此前运行中恒为初值 0%，前端卡 0%）。"""
    import foundation.domains.pipeline.services.chunk_pipeline_service as chunk_mod
    import foundation.domains.pipeline.services.embed_pipeline_service as embed_mod
    import foundation.domains.pipeline.services.vector_store_pipeline_service as vs_mod

    def fake_chunk_document(self, **kwargs):
        cb = kwargs["progress_callback"]
        for v in (5, 40, 41, 100):
            cb(v, "")
        return {"success": True, "file_path": "c.jsonl", "metadata": {"chunk": {"total": 1}}}

    def fake_embed_stream(self, **kwargs):
        yield {"type": "started", "total": 4}
        yield {"type": "preprocessing", "current": 2, "total": 4}  # → 5%
        yield {"type": "batch", "current": 2, "total": 4}          # → 10 + 45 = 55%
        yield {"type": "batch", "current": 4, "total": 4}          # → 100%
        yield {"type": "done", "data": {"file_path": "e.jsonl"}}

    def fake_store_stream(self, **kwargs):
        yield {"type": "started", "current": 0, "total_count": 4}
        yield {"type": "batch", "batch_index": 1, "stored_count": 2, "total_count": 4}  # → 50%
        yield {"type": "batch", "batch_index": 2, "stored_count": 4, "total_count": 4}  # → 100%
        yield {"type": "done", "stored_count": 4}

    monkeypatch.setattr(chunk_mod.ChunkDocumentService, "chunk_document", fake_chunk_document)
    monkeypatch.setattr(embed_mod.EmbeddingDocumentService, "embed_document_stream", fake_embed_stream)
    monkeypatch.setattr(vs_mod.VectorStoreService, "store_vectors_stream", fake_store_stream)

    env = _seed_full_attempt(session)
    attempt_id = env["attempt"].id
    orch = KBDagOrchestrator(session, env["manager"])

    assert orch._run_chunk(attempt_id, "fid", "simple", {})["success"] is True
    assert _stage_progress(session, attempt_id, "chunk") == 100

    orch._run_embed(attempt_id, "cid", {"provider": "Alibaba", "model_name": "text-embedding-v4"}, {})
    assert _stage_progress(session, attempt_id, "embed") == 100

    assert orch._run_vector_index(
        attempt_id, "e.jsonl",
        {"provider": "Zilliz", "vector_db_name": "milvus-prod", "physical_name": "kb_1_r1_primary"},
        {"dimension": 1024},
    ) == 4
    assert _stage_progress(session, attempt_id, "vector_index") == 100


def test_report_progress_throttles_same_integer_percent(session):
    """整数百分位不变不重写 trace；终值 100 例外；越界钳制。"""
    env = _seed_full_attempt(session)
    attempt_id = env["attempt"].id
    orch = KBDagOrchestrator(session, env["manager"])

    orch._report_progress(attempt_id, "embed", 0.4)
    assert _stage_progress(session, attempt_id, "embed") == 0.4
    orch._report_progress(attempt_id, "embed", 0.9)  # 同整数位 → 去重不写
    assert _stage_progress(session, attempt_id, "embed") == 0.4
    orch._report_progress(attempt_id, "embed", 1.0)
    assert _stage_progress(session, attempt_id, "embed") == 1.0
    orch._report_progress(attempt_id, "embed", 150)
    assert _stage_progress(session, attempt_id, "embed") == 100.0


def test_parse_progress_written_to_trace(session, monkeypatch):
    """解析阶段进度透传 trace（load 服务 5→92% 阶梯经回调折返 yield）。"""
    import json as _json

    import foundation.domains.pipeline.services.load_pipeline_service as load_mod

    async def fake_load_stream(self, **kwargs):
        progress_callback = kwargs["progress_callback"]
        file_path = kwargs["file_path"]
        for v in (5, 50, 92):
            yield progress_callback(v, "")
        yield _json.dumps({"type": "done", "file_path": file_path, "metadata": {"doc_id": "doc42"}})

    monkeypatch.setattr(load_mod.LoadDocumentService, "load_document_stream", fake_load_stream)

    env = _seed_full_attempt(session)
    attempt_id = env["attempt"].id
    orch = KBDagOrchestrator(session, env["manager"])

    loaded_path, doc_id = orch._run_parse(attempt_id, "/tmp/x.txt", "simple", {})
    assert doc_id == "doc42"
    assert _stage_progress(session, attempt_id, "parse") == 92


def test_rate_limited_note_written_and_cleared(session, monkeypatch):
    """嵌入限流暂停写 trace note；恢复后下一批次事件清除（不残留过期提示）。"""
    import foundation.domains.pipeline.services.embed_pipeline_service as embed_mod

    def fake_embed_stream(self, **kwargs):
        yield {"type": "started", "total": 4}
        yield {"type": "preprocessing", "current": 4, "total": 4}
        yield {"type": "rate_limited", "wait_seconds": 61.5, "batch": 93, "reason": "tpm"}
        yield {"type": "batch", "current": 4, "total": 4}
        yield {"type": "done", "data": {"file_path": "e.jsonl"}}

    monkeypatch.setattr(embed_mod.EmbeddingDocumentService, "embed_document_stream", fake_embed_stream)

    env = _seed_full_attempt(session)
    attempt_id = env["attempt"].id
    orch = KBDagOrchestrator(session, env["manager"])

    def _note():
        attempt = session.get(DocumentProcessingAttempt, attempt_id)
        return next(i for i in (attempt.trace or []) if i["stage"] == "embed").get("note")

    orch._run_embed(attempt_id, "cid", {"provider": "Alibaba", "model_name": "text-embedding-v4"}, {})
    assert _note() is None  # 恢复后已清除

    def fake_embed_stream_limited(self, **kwargs):
        yield {"type": "started", "total": 4}
        yield {"type": "rate_limited", "wait_seconds": 61.5, "batch": 93, "reason": "tpm"}
        yield {"type": "done", "data": {"file_path": "e.jsonl"}}

    monkeypatch.setattr(
        embed_mod.EmbeddingDocumentService, "embed_document_stream", fake_embed_stream_limited
    )
    orch2 = KBDagOrchestrator(session, env["manager"])
    orch2._run_embed(attempt_id, "cid", {"provider": "Alibaba", "model_name": "text-embedding-v4"}, {})
    note = _note()
    assert note is not None and "62s" in note and "批次 93" in note and "tpm" in note


def test_run_kb_dag_publishes_done_on_success(session, monkeypatch):
    """kb_dag 正常结束必须 publish done，否则 _run_job 误记 error 终态。"""
    from types import SimpleNamespace

    from foundation.domains.pipeline.services import pipeline_job_runners as runners_mod

    published: list[dict] = []

    class _Mgr:
        def publish(self, job_id, event):
            published.append(event)

    monkeypatch.setattr(runners_mod, "get_sync_db", lambda: session)
    monkeypatch.setattr(
        "foundation.domains.pipeline.services.kb_dag_orchestrator.KBDagOrchestrator.run",
        lambda self, attempt_id, fencing_token="": None,
    )

    job = SimpleNamespace(
        id="job-1", job_type="kb_dag", params={"attempt_id": 1, "fencing_token": "t"}
    )
    runners_mod._run_kb_dag(_Mgr(), job)
    assert {"type": "done"} in published


def test_run_kb_task_publishes_done_on_success(monkeypatch):
    """kb_task（storage_migration）正常结束必须 publish done。"""
    from types import SimpleNamespace

    import foundation.infra.database as db_mod
    from foundation.domains.pipeline.services import pipeline_job_runners as runners_mod

    published: list[dict] = []

    class _Mgr:
        def publish(self, job_id, event):
            published.append(event)

    monkeypatch.setattr(db_mod, "run_with_isolated_engine", lambda fn, *a, **k: None)
    job = SimpleNamespace(
        id="job-2",
        job_type="kb_task",
        params={"task_type": "storage_migration", "migration_id": 1},
    )
    runners_mod._run_kb_task(_Mgr(), job)
    assert {"type": "done"} in published


def _write_jsonl(path, metadata, items):
    import json

    lines = [json.dumps({"type": "metadata", **metadata}, ensure_ascii=False)]
    lines += [json.dumps({"type": "document", **item}, ensure_ascii=False) for item in items]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def _mark_resumed(session, attempt, tmp_path):
    """把 trace 改成 retry_from_stage('embed') 之后的形态并落盘产物文件。

    parse/chunk succeeded+resumed（产物在 tmp_path）；embed 排队并携带
    stale_artifacts（旧嵌入产物，含已写入的残留向量 ID）。
    """
    loaded = tmp_path / "loaded.jsonl"
    _write_jsonl(loaded, {"doc_id": "doc42"}, [])
    chunked = tmp_path / "chunked.jsonl"
    _write_jsonl(chunked, {"id": "chunkmeta1", "chunk": {"total": 7}}, [])
    old_embedded = tmp_path / "old_embedded.jsonl"
    _write_jsonl(old_embedded, {"embedding": {"total": 2}}, [{"id": "old_1"}, {"id": "old_2"}])

    trace = [dict(i) for i in (attempt.trace or [])]
    by = {i["stage"]: i for i in trace}
    for stage, path, extra in (
        ("parse", str(loaded), {"loader": "text_loader"}),
        ("chunk", str(chunked), {"item_count": 7, "strategy": "simple"}),
    ):
        by[stage].update({
            "status": "succeeded", "progress": 100, "resumed": True,
            "artifacts": [{
                "artifact_type": f"{stage}_output", "storage_uri": path,
                "metadata": {"file_path": path, **extra},
            }],
        })
    by["embed"]["stale_artifacts"] = [{
        "artifact_type": "embed_output", "storage_uri": str(old_embedded),
        "metadata": {"file_path": str(old_embedded)},
    }]
    attempt.trace = trace
    session.commit()
    return old_embedded


def test_resume_from_embed_reuses_parse_and_chunk(session, monkeypatch, tmp_path):
    """retry-from-embed：parse/chunk 沿用产物不再执行；embed/vector_index 重跑；
    vector_index 前按旧嵌入产物 ID 清理残留向量；重跑后旧产物文件回收。"""
    import foundation.domains.pipeline.services.chunk_pipeline_service as chunk_mod
    import foundation.domains.pipeline.services.embed_pipeline_service as embed_mod
    import foundation.domains.pipeline.services.vector_store_pipeline_service as vs_mod

    env = _seed_full_attempt(session)
    attempt = env["attempt"]
    old_embedded = _mark_resumed(session, attempt, tmp_path)

    calls = {"chunk": 0, "embed": 0, "purge_ids": None}

    def _no_chunk(self, **kwargs):
        calls["chunk"] += 1
        raise AssertionError("parse/chunk 应沿用产物，不应重跑切块")

    def _fake_embed_stream(self, **kwargs):
        calls["embed"] += 1
        # source_id 必须来自沿用的切块产物 metadata.id
        assert kwargs["source_id"] == "chunkmeta1"
        out = tmp_path / "new_embedded.jsonl"
        _write_jsonl(out, {"embedding": {"total": 1}}, [{"id": "new_1"}])
        yield {"type": "started", "total": 1}
        yield {"type": "batch", "current": 1, "total": 1}
        yield {"type": "done", "data": {"file_path": str(out)}}

    def _fake_read_ids(self, file_path):
        if "old_embedded" in str(file_path):
            return ["old_1", "old_2"]
        return ["new_1"]

    def _fake_delete(self, provider, vector_db_name, collection_name, ids, db=None, batch_size=500):
        calls["purge_ids"] = list(ids)
        return len(ids)

    def _fake_store(self, attempt_id, embedded_path, collection, binding):
        return 7

    monkeypatch.setattr(chunk_mod.ChunkDocumentService, "chunk_document", _no_chunk)
    monkeypatch.setattr(embed_mod.EmbeddingDocumentService, "embed_document_stream", _fake_embed_stream)
    monkeypatch.setattr(vs_mod.VectorStoreService, "read_vector_ids", _fake_read_ids)
    monkeypatch.setattr(vs_mod.VectorStoreService, "delete_vectors_batch", _fake_delete)
    monkeypatch.setattr(KBDagOrchestrator, "_run_vector_index", _fake_store)

    KBDagOrchestrator(session, env["manager"]).run(attempt.id, env["fencing"])

    fresh = session.get(DocumentProcessingAttempt, attempt.id)
    assert fresh.status == "queryable"
    assert calls["chunk"] == 0 and calls["embed"] == 1
    assert calls["purge_ids"] == ["old_1", "old_2"]
    assert not old_embedded.exists()  # 重跑 embed 后旧产物回收
    stages = _stages(session, attempt.id)
    assert stages["parse"] == "succeeded" and stages["chunk"] == "succeeded"
    assert stages["embed"] == "succeeded" and stages["vector_index"] == "succeeded"
    state = _index_state(session, attempt.id)
    assert state["chunk_count"] == 7 and state["vector_count"] == 7


def test_resume_falls_back_to_full_chain_when_artifact_missing(session, monkeypatch, tmp_path):
    """沿用产物文件已不在盘（cache 失效）→ 从断档阶段起全量重跑，resumed 标记清除。"""
    env = _seed_full_attempt(session)
    attempt = env["attempt"]
    _mark_resumed(session, attempt, tmp_path)
    (tmp_path / "loaded.jsonl").unlink()  # parse 产物丢失 → 断档

    import foundation.domains.pipeline.services.vector_store_pipeline_service as vs_mod

    monkeypatch.setattr(
        vs_mod.VectorStoreService, "delete_vectors_batch",
        lambda self, provider, vector_db_name, collection_name, ids, db=None, batch_size=500: len(ids),
    )
    _stub_chain(monkeypatch, tmp_path)

    KBDagOrchestrator(session, env["manager"]).run(attempt.id, env["fencing"])

    fresh = session.get(DocumentProcessingAttempt, attempt.id)
    assert fresh.status == "queryable"
    stages = _stages(session, attempt.id)
    for stage in ("parse", "chunk", "embed", "vector_index", "queryable"):
        assert stages[stage] == "succeeded", stage
    assert not any(i.get("resumed") for i in fresh.trace)  # 沿用标记已随重跑清除
