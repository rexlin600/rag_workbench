"""LLM 富化执行器测试（LLMRunnable 打桩；结果写回与失败标注口径）。"""

from __future__ import annotations

import json
import uuid
from pathlib import Path

import pytest
from sqlalchemy import BigInteger, create_engine, select
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.ext.compiler import compiles
from sqlmodel import SQLModel, Session

from foundation.domains.ai_config.models.llm_config import LLMConfig
from foundation.domains.pipeline.models.document_processing import (
    DocumentProcessingAttempt,
    DocumentProcessingStageRun,
)
from foundation.domains.pipeline.models.kb_config import (
    KnowledgeBaseGraphConfig,
    KnowledgeBaseIndexConfig,
    KnowledgeBaseMediaConfig,
    KnowledgeBaseModelBinding,
    KnowledgeBaseParserBinding,
    KnowledgeBaseProcessingConfig,
    KnowledgeProcessingPreset,
)
from foundation.domains.pipeline.models.kb_index import KnowledgeIndexRevision
from foundation.domains.pipeline.models.knowledge_base import KnowledgeBase
from foundation.domains.pipeline.models.knowledge_document import (
    DocumentIndexState,
    DocumentVersion,
    KnowledgeDocument,
)
from foundation.domains.pipeline.services.kb_enrichment_service import (
    KBEnrichmentError,
    read_chunk_text,
    run_enrichment_stage,
)


@compiles(JSONB, "sqlite")
def _jsonb_sqlite(type_, compiler, **kw):
    return "JSON"


@compiles(BigInteger, "sqlite")
def _bigint_sqlite(type_, compiler, **kw):
    return "INTEGER"


@pytest.fixture
def session():
    engine = create_engine("sqlite://", echo=False)
    SQLModel.metadata.create_all(
        engine,
        tables=[
            LLMConfig.__table__,
            KnowledgeBase.__table__,
            KnowledgeBaseModelBinding.__table__,
            KnowledgeBaseParserBinding.__table__,
            KnowledgeBaseProcessingConfig.__table__,
            KnowledgeBaseMediaConfig.__table__,
            KnowledgeBaseIndexConfig.__table__,
            KnowledgeBaseGraphConfig.__table__,
            KnowledgeProcessingPreset.__table__,
            KnowledgeIndexRevision.__table__,
            KnowledgeDocument.__table__,
            DocumentVersion.__table__,
            DocumentIndexState.__table__,
            DocumentProcessingAttempt.__table__,
            DocumentProcessingStageRun.__table__,
        ],
    )
    with Session(engine) as sess:
        yield sess


def _seed_attempt(session: Session, *, with_summary_binding: bool) -> tuple[int, KnowledgeDocument]:
    llm = LLMConfig(
        provider="dashscope", provider_display_name="阿里云百炼", model_name="qwen-plus",
        model_display_name="qwen-plus", model_type="chat", auth_type="api_key",
        supports_reasoning=False, supports_streaming=True, supports_vision=False,
        supports_function=False, is_enabled=True, deleted_flag=False,
    )
    session.add(llm)
    session.flush()
    kb = KnowledgeBase(name="富化库", status="ready", settings={}, config_revision=1)
    session.add(kb)
    session.flush()
    if with_summary_binding:
        session.add(
            KnowledgeBaseModelBinding(
                knowledge_base_id=kb.id, role="summary", llm_config_id=llm.id
            )
        )
    document = KnowledgeDocument(knowledge_base_id=kb.id, title="doc.txt", custom_metadata={})
    session.add(document)
    session.flush()
    version = DocumentVersion(
        document_id=document.id, version_no=1, content_hash="h" * 64,
        mime_type="text/plain", bytes=10,
    )
    session.add(version)
    session.flush()
    revision = KnowledgeIndexRevision(
        knowledge_base_id=kb.id, revision=1, state="active", config_revision=1,
        model_bindings_snapshot={}, processing_config_snapshot={},
        index_config_snapshot={}, compatibility_fingerprint="f" * 64,
    )
    session.add(revision)
    session.flush()
    attempt = DocumentProcessingAttempt(
        document_version_id=version.id, index_revision_id=revision.id,
        status="queryable", effective_config_snapshot={}, resource_snapshot={},
        fencing_token=uuid.uuid4(),
    )
    session.add(attempt)
    session.flush()
    for stage in ("summary", "auto_tag", "questions"):
        session.add(
            DocumentProcessingStageRun(attempt_id=attempt.id, stage=stage, status="queued")
        )
    session.commit()
    return attempt.id, document


def _stage_status(session: Session, attempt_id: int, stage: str) -> str:
    run = (
        session.execute(
            select(DocumentProcessingStageRun).where(
                DocumentProcessingStageRun.attempt_id == attempt_id,
                DocumentProcessingStageRun.stage == stage,
            )
        )
    ).scalars().one()
    return run.status


def test_read_chunk_text_extracts_and_truncates(tmp_path):
    chunk_file = tmp_path / "chunks.jsonl"
    items = [{"text": f"段落{i}内容"} for i in range(500)]
    chunk_file.write_text("\n".join(json.dumps(i, ensure_ascii=False) for i in items), encoding="utf-8")
    text = read_chunk_text(str(chunk_file))
    assert "段落0内容" in text and "段落499内容" in text
    assert len(text) <= 12000


def test_read_chunk_text_missing_raises(tmp_path):
    with pytest.raises(KBEnrichmentError):
        read_chunk_text(str(tmp_path / "nope.jsonl"))


def test_enrichment_no_binding_marks_no_model(session):
    attempt_id, _ = _seed_attempt(session, with_summary_binding=False)
    result = run_enrichment_stage(session, attempt_id, "summary", "文本")
    assert result["status"] == "skipped"
    assert _stage_status(session, attempt_id, "summary") == "skipped"


def test_enrichment_summary_and_tags(session, monkeypatch):
    attempt_id, document = _seed_attempt(session, with_summary_binding=True)

    class _FakeResp:
        content = "这是文档摘要。"
        input_tokens = output_tokens = total_tokens = 1
        model = "qwen-plus"

    class _FakeRunnable:
        def __init__(self, cfg, runtime_params=None):
            pass

        async def ainvoke(self, messages):
            return _FakeResp()

    monkeypatch.setattr(
        "foundation.engine.provider.adapters.llm.runnable.LLMRunnable", _FakeRunnable
    )

    result = run_enrichment_stage(session, attempt_id, "summary", "文档内容")
    assert result["status"] == "succeeded" and result["result"] == "这是文档摘要。"
    assert _stage_status(session, attempt_id, "summary") == "succeeded"

    # auto_tag：LLM 输出 JSON 数组 → 解析为标签
    _FakeResp.content = '["RAG","向量检索"]'
    tags = run_enrichment_stage(session, attempt_id, "auto_tag", "文档内容")
    assert tags["result"] == ["RAG", "向量检索"]

    session.refresh(document)
    assert document.custom_metadata["summary"] == "这是文档摘要。"
    assert document.custom_metadata["auto_tags"] == ["RAG", "向量检索"]


def test_enrichment_llm_failure_marks_failed_not_raising(session, monkeypatch):
    attempt_id, _ = _seed_attempt(session, with_summary_binding=True)

    class _Boom:
        def __init__(self, cfg, runtime_params=None):
            pass

        async def ainvoke(self, messages):
            raise RuntimeError("provider down")

    monkeypatch.setattr(
        "foundation.engine.provider.adapters.llm.runnable.LLMRunnable", _Boom
    )
    result = run_enrichment_stage(session, attempt_id, "summary", "文本")
    assert result["status"] == "failed"
    assert _stage_status(session, attempt_id, "summary") == "failed"
