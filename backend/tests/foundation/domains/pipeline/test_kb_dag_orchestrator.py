"""KB 直配 DAG 编排器测试（阶段服务打桩；同步会话贴近 worker 线程形态）。"""

from __future__ import annotations

import uuid
from datetime import datetime

import pytest
from sqlalchemy import BigInteger, create_engine, select
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.ext.compiler import compiles
from sqlmodel import SQLModel, Session

from foundation.domains.ai_config.models.embedding_config import EmbeddingConfig
from foundation.domains.ai_config.models.file_storage import FileStorage
from foundation.domains.ai_config.models.parsing_engine import ParsingEngine
from foundation.domains.ai_config.models.vector_database import VectorDatabase
from foundation.domains.pipeline.models.document_processing import (
    DocumentProcessingArtifact,
    DocumentProcessingAttempt,
    DocumentProcessingStageRun,
)
from foundation.domains.pipeline.models.kb_config import (
    KnowledgeBaseIndexConfig,
    KnowledgeBaseModelBinding,
    KnowledgeBaseParserBinding,
    KnowledgeBaseProcessingConfig,
    KnowledgeBaseMediaConfig,
    KnowledgeBaseGraphConfig,
    KnowledgeProcessingPreset,
)
from foundation.domains.pipeline.models.kb_index import KnowledgeIndexRevision
from foundation.domains.pipeline.models.collection_metadata import CollectionMetadata
from foundation.domains.pipeline.models.knowledge_base import (
    KnowledgeBase,
    KnowledgeBaseCollection,
)
from foundation.domains.pipeline.models.knowledge_document import (
    DocumentIndexState,
    DocumentVersion,
    KnowledgeDocument,
)
from foundation.domains.pipeline.services.kb_dag_orchestrator import (
    KBDagOrchestrator,
)


@compiles(JSONB, "sqlite")
def _jsonb_sqlite(type_, compiler, **kw):
    return "JSON"


@compiles(BigInteger, "sqlite")
def _bigint_sqlite(type_, compiler, **kw):
    return "INTEGER"


_TABLES = [
    CollectionMetadata.__table__,
    FileStorage.__table__,
    EmbeddingConfig.__table__,
    ParsingEngine.__table__,
    VectorDatabase.__table__,
    KnowledgeBase.__table__,
    KnowledgeBaseModelBinding.__table__,
    KnowledgeBaseParserBinding.__table__,
    KnowledgeBaseProcessingConfig.__table__,
    KnowledgeBaseMediaConfig.__table__,
    KnowledgeBaseIndexConfig.__table__,
    KnowledgeBaseGraphConfig.__table__,
    KnowledgeProcessingPreset.__table__,
    KnowledgeIndexRevision.__table__,
    KnowledgeBaseCollection.__table__,
    KnowledgeDocument.__table__,
    DocumentVersion.__table__,
    DocumentIndexState.__table__,
    DocumentProcessingAttempt.__table__,
    DocumentProcessingStageRun.__table__,
    DocumentProcessingArtifact.__table__,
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
    metadata = CollectionMetadata(
        provider="Zilliz", vector_db_name="milvus-prod", collection_name=f"kb_{kb.id}_r1_primary",
        dimension=1024,
    )
    session.add(metadata)
    session.flush()
    session.add_all([
        KnowledgeBaseModelBinding(knowledge_base_id=kb.id, role="embedding", embedding_config_id=embed.id),
        KnowledgeBaseIndexConfig(knowledge_base_id=kb.id, vector_database_id=vdb.id),
        KnowledgeBaseProcessingConfig(knowledge_base_id=kb.id, chunk_strategy_code="simple"),
    ])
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
    session.add(
        KnowledgeBaseCollection(
            knowledge_base_id=kb.id, collection_metadata_id=metadata.id,
            index_revision_id=revision.id, vector_store_id=vdb.id,
            physical_collection_name=f"kb_{kb.id}_r1_primary", dimension=1024,
            distance_metric="COSINE", schema_snapshot={}, schema_fingerprint="f" * 64,
            state="ready", role="primary", is_primary=True,
        )
    )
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
    )
    session.add(attempt)
    session.flush()
    # 阶段预建（与 intake 同构）
    stages = [("source_stored", "succeeded")]
    stages += [(s, "queued") for s in ("parse", "chunk", "embed", "vector_index", "queryable")]
    stages += [("summary", "queued"), ("auto_tag", "queued"), ("questions", "skipped"),
               ("graph_extract", "queued" if graph_enabled else "skipped"),
               ("graph_index", "queued" if graph_enabled else "skipped")]
    for stage, status in stages:
        session.add(DocumentProcessingStageRun(attempt_id=attempt.id, stage=stage, status=status))
    session.add(
        DocumentIndexState(
            document_version_id=version.id, index_revision_id=revision.id,
            query_state="pending", graph_state="pending" if graph_enabled else "not_requested",
        )
    )
    session.commit()
    return {"attempt": attempt, "kb": kb, "fencing": str(fencing), "manager": _FakeManager()}


def _stub_chain(monkeypatch, tmp_path, *, fail_stage: str | None = None):
    """打桩四段主链：parse/chunk/embed 返回伪路径，store 返回计数；fail_stage 可注入失败。"""
    orch_mod = "foundation.domains.pipeline.services.kb_dag_orchestrator.KBDagOrchestrator"
    source = tmp_path / "src.txt"
    source.write_bytes(b"data")

    def _materialize(self, attempt):
        return str(source)

    def _parse(self, local_path, loader_id, effective):
        if fail_stage == "parse":
            raise RuntimeError("parse boom")
        out = tmp_path / "loaded_abc.jsonl"
        out.write_text("{}")
        return str(out)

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
    runs = session.execute(
        select(DocumentProcessingStageRun).order_by(DocumentProcessingStageRun.id)
    ).scalars().all()
    return {r.stage: r.status for r in runs if r.attempt_id == attempt_id}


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
    state = session.execute(select(DocumentIndexState)).scalars().one()
    assert state.query_state == "queryable"
    assert state.active_attempt_id == attempt.id
    assert state.chunk_count == 7 and state.vector_count == 7
    # 修订激活 + 回填
    revision = session.get(KnowledgeIndexRevision, env["attempt"].index_revision_id)
    assert revision.state == "active"
    kb = session.get(KnowledgeBase, env["attempt"].kb_id if hasattr(env["attempt"], "kb_id") else revision.knowledge_base_id)
    assert kb.active_index_revision_id == revision.id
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
    state = session.execute(select(DocumentIndexState)).scalars().one()
    assert state.query_state == "failed"
    revision = session.get(KnowledgeIndexRevision, env["attempt"].index_revision_id)
    assert revision.state == "provisioning"  # 不激活


def test_fencing_rejects_cancelled_attempt(session, monkeypatch, tmp_path):
    env = _seed_full_attempt(session)
    env["attempt"].status = "cancelled"
    session.commit()
    _stub_chain(monkeypatch, tmp_path)
    KBDagOrchestrator(session, env["manager"]).run(env["attempt"].id, env["fencing"])

    stages = _stages(session, env["attempt"].id)
    assert stages["parse"] == "cancelled"
    state = session.execute(select(DocumentIndexState)).scalars().one()
    assert state.query_state == "pending"  # 迟到执行不触碰索引状态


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
