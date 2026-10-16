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

    def _parse(self, local_path, loader_id, effective, file_ext=""):
        if fail_stage == "parse":
            raise RuntimeError("parse boom")
        out = tmp_path / "loaded_abc.jsonl"
        out.write_text("{}")
        return str(out), "doc42"

    def _chunk(self, file_id, strategy, params):
        if fail_stage == "chunk":
            raise RuntimeError("chunk boom")
        out = tmp_path / f"{file_id}_chunked.jsonl"
        out.write_text("{}")
        return {"success": True, "file_path": str(out),
                "metadata": {"chunk": {"total": 7}}}

    def _embed(self, chunk_id, binding, resources):
        if fail_stage == "embed":
            raise RuntimeError("embed boom")
        out = tmp_path / f"{chunk_id}_embedded.jsonl"
        out.write_text("{}")
        return str(out)

    def _store(self, embedded_path, collection, binding):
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
