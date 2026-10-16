"""知识库文档接入服务测试（引擎策略与存储驱动打桩）。"""

from __future__ import annotations

import pytest
from sqlalchemy import BigInteger, select
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.ext.compiler import compiles
from sqlmodel import SQLModel

from foundation.domains.ai_config.models.embedding_config import EmbeddingConfig
from foundation.domains.ai_config.models.file_storage import FileStorage
from foundation.domains.ai_config.models.vector_database import VectorDatabase
from foundation.domains.pipeline.models.collection_metadata import CollectionMetadata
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
)
from foundation.domains.pipeline.models.kb_index import KnowledgeIndexRevision
from foundation.domains.pipeline.models.knowledge_base import (
    KnowledgeBase,
    KnowledgeBaseCollection,
)
from foundation.domains.pipeline.models.knowledge_document import (
    DocumentIndexState,
    DocumentStorageObject,
    DocumentVersion,
    KnowledgeDocument,
)
from foundation.domains.pipeline.schemas.req.kb_direct_config_req import (
    KBGraphConfigPayload,
    KBIndexConfigPayload,
    KBModelBindingPayload,
    KBProcessingConfigPayload,
    KBDirectConfigPayload,
)
from foundation.domains.pipeline.services.kb_direct_config_service import KBDirectConfigService
from foundation.domains.pipeline.services.kb_document_intake_service import (
    KBDocumentIntakeError,
    KBDocumentIntakeService,
)

pytestmark = pytest.mark.asyncio


@compiles(JSONB, "sqlite")
def _jsonb_sqlite(type_, compiler, **kw):
    return "JSON"


@compiles(BigInteger, "sqlite")
def _bigint_sqlite(type_, compiler, **kw):
    return "INTEGER"


@pytest.fixture
async def session(tmp_path):
    engine = create_async_engine("sqlite+aiosqlite://")
    async with engine.begin() as conn:
        await conn.run_sync(
            lambda sc: SQLModel.metadata.create_all(
                sc,
                tables=[
                    FileStorage.__table__,
                    EmbeddingConfig.__table__,
                    VectorDatabase.__table__,
                    CollectionMetadata.__table__,
                    KnowledgeBase.__table__,
                    KnowledgeBaseModelBinding.__table__,
                    KnowledgeBaseParserBinding.__table__,
                    KnowledgeBaseProcessingConfig.__table__,
                    KnowledgeBaseMediaConfig.__table__,
                    KnowledgeBaseIndexConfig.__table__,
                    KnowledgeBaseGraphConfig.__table__,
                    KnowledgeIndexRevision.__table__,
                    KnowledgeBaseCollection.__table__,
                    KnowledgeDocument.__table__,
                    DocumentVersion.__table__,
                    DocumentStorageObject.__table__,
                    DocumentIndexState.__table__,
                    DocumentProcessingAttempt.__table__,
                    DocumentProcessingStageRun.__table__,
                ],
            )
        )
    async with AsyncSession(engine, expire_on_commit=False) as sess:
        yield sess
    await engine.dispose()


@pytest.fixture(autouse=True)
def stub_deps(monkeypatch, tmp_path):
    """打桩：集合策略工厂（不接真实向量库）+ 本地存储根（tmp_path）。"""

    class _FakeStrategy:
        def create_collection(self, data, index_type=None):
            return data

    monkeypatch.setattr(
        "foundation.domains.pipeline.services.kb_collection_provisioning_service."
        "CollectionStrategyFactory.get_strategy",
        classmethod(lambda cls, name, config: _FakeStrategy()),
    )
    # local 驱动默认根指向测试目录（避免写用户数据目录）
    import foundation.engine.provider.storage.local_driver as ld

    monkeypatch.setattr(ld, "default_local_root", lambda: tmp_path / "storage")


@pytest.fixture
async def kb(session) -> dict:
    storage = FileStorage(storage_type="local", storage_name="local-default", is_builtin=True)
    embed = EmbeddingConfig(
        provider="Alibaba", provider_display_name="阿里云", model_name="text-embedding-v4",
        model_display_name="text-embedding-v4", is_local=False, dimensions=[1024],
        model_key="Alibaba/text-embedding-v4", deleted_flag=False,
    )
    vdb = VectorDatabase(
        provider="Zilliz", provider_display_name="Zilliz", vector_db_name="milvus-prod",
        vector_db_display_name="milvus-prod", engine_type="milvus", hybrid_support="native",
        is_local=True, enable=True, enabled=True, parameters=[], deleted_flag=False,
    )
    session.add_all([storage, embed, vdb])
    await session.flush()
    svc = KBDirectConfigService(session)
    result = await svc.create(
        KBDirectConfigPayload(
            name="接入测试库",
            storage_instance_id=storage.id,
            model_bindings=[KBModelBindingPayload(role="embedding", config_id=embed.id)],
            index=KBIndexConfigPayload(vector_database_id=vdb.id),
            processing=KBProcessingConfigPayload(
                enrichment_config={"summary": True, "auto_tag": True, "questions": False}
            ),
            graph=KBGraphConfigPayload(enabled=False),
        )
    )
    return {"kb_id": result.knowledge_base_id, "storage": storage, "vdb": vdb}


async def _stream(data: bytes):
    yield data


async def test_ingest_creates_full_document_chain(kb, session):
    svc = KBDocumentIntakeService(session)
    result = await svc.ingest_document(
        kb["kb_id"],
        filename="PRD-v4.pdf",
        content_stream=_stream(b"fake pdf bytes" * 100),
        mime_type="application/pdf",
        tags=["PRD"],
    )

    assert result["version_no"] == 1
    assert len(result["checksum"]) == 64
    assert result["object_key"].startswith(f"knowledge-bases/{kb['kb_id']}/documents/")
    assert "/source/" in result["object_key"]
    assert result["collection"] == f"kb_{kb['kb_id']}_r1_primary"

    # 对象真实落盘（local 驱动）
    storage_row = kb["storage"]
    from foundation.engine.provider.storage import build_storage_driver

    driver = build_storage_driver("local", storage_row.id, {"root_path": storage_row.connection_config.get("root_path")})
    assert await driver.exists(result["object_key"])

    # 版本 + 存储对象 + 索引状态
    version = await session.get(DocumentVersion, result["document_version_id"])
    assert version.bytes == len(b"fake pdf bytes" * 100)
    # 原始文件名/扩展名必须随版本冻结：object key 为纯哈希名，
    # 解析路由（loader/格式组）依赖此列而非临时文件后缀（V2 审计 §5）。
    assert version.original_filename == "PRD-v4.pdf"
    assert version.file_extension == "pdf"
    obj = (
        await session.execute(select(DocumentStorageObject))
    ).scalars().one()
    assert obj.is_primary and obj.state == "available" and obj.object_role == "source"
    state = (
        await session.execute(select(DocumentIndexState))
    ).scalars().one()
    assert state.query_state == "pending" and state.graph_state == "not_requested"

    # 阶段预建：source_stored 完成、主链 queued、questions 跳过（配置 False）、图谱跳过
    runs = (
        await session.execute(
            select(DocumentProcessingStageRun).order_by(DocumentProcessingStageRun.id)
        )
    ).scalars().all()
    by_stage = {r.stage: r.status for r in runs}
    assert by_stage["source_stored"] == "succeeded"
    assert by_stage["parse"] == "queued" and by_stage["queryable"] == "queued"
    assert by_stage["questions"] == "skipped"  # KB 配置未启用
    assert by_stage["summary"] == "queued" and by_stage["auto_tag"] == "queued"
    assert by_stage["graph_extract"] == "skipped" and by_stage["graph_index"] == "skipped"

    # 冻结快照：资源定位完整
    attempt = await session.get(DocumentProcessingAttempt, result["attempt_id"])
    assert attempt.status == "queued"
    assert attempt.resource_snapshot["collection"]["physical_name"] == result["collection"]
    assert attempt.effective_config_snapshot["enrichment"]["graph"] is False
    assert len(str(attempt.fencing_token)) == 36


async def test_ingest_dedupes_same_content(kb, session):
    svc = KBDocumentIntakeService(session)
    first = await svc.ingest_document(
        kb["kb_id"], filename="a.txt", content_stream=_stream(b"same content"), mime_type="text/plain"
    )
    second = await svc.ingest_document(
        kb["kb_id"], filename="a.txt", content_stream=_stream(b"same content"), mime_type="text/plain"
    )
    # 同名同内容重传：同文档同版本（内容 hash 去重），只新增 Attempt
    assert second["document_id"] == first["document_id"]
    assert second["document_version_id"] == first["document_version_id"]
    assert second["attempt_id"] != first["attempt_id"]
    docs = (await session.execute(select(KnowledgeDocument))).scalars().all()
    assert len(docs) == 1
    versions = (await session.execute(select(DocumentVersion))).scalars().all()
    assert len(versions) == 1
    attempts = (await session.execute(select(DocumentProcessingAttempt))).scalars().all()
    assert len(attempts) == 2


async def test_ingest_new_version_on_different_content(kb, session):
    svc = KBDocumentIntakeService(session)
    await svc.ingest_document(
        kb["kb_id"], filename="doc.md", content_stream=_stream(b"v1"), mime_type="text/markdown"
    )
    v2 = await svc.ingest_document(
        kb["kb_id"], filename="doc.md", content_stream=_stream(b"v2 content"), mime_type="text/markdown"
    )
    assert v2["version_no"] == 2
    versions = (
        await session.execute(
            select(DocumentVersion).order_by(DocumentVersion.version_no)
        )
    ).scalars().all()
    assert [v.version_no for v in versions] == [1, 2]


async def test_ingest_rejects_out_of_whitelist_overrides(kb, session):
    svc = KBDocumentIntakeService(session)
    with pytest.raises(KBDocumentIntakeError, match="白名单"):
        await svc.ingest_document(
            kb["kb_id"],
            filename="x.txt",
            content_stream=_stream(b"x"),
            overrides={"embedding_config_id": 42},
        )


async def test_ingest_disable_summary_override(kb, session):
    svc = KBDocumentIntakeService(session)
    result = await svc.ingest_document(
        kb["kb_id"],
        filename="x.txt",
        content_stream=_stream(b"content"),
        overrides={"disable_summary": True, "chunk": {"chunk_size": 512}},
    )
    attempt = await session.get(DocumentProcessingAttempt, result["attempt_id"])
    assert attempt.effective_config_snapshot["enrichment"]["summary"] is False
    assert attempt.effective_config_snapshot["chunk"]["overrides"] == {"chunk_size": 512}
    runs = (
        await session.execute(
            select(DocumentProcessingStageRun).where(
                DocumentProcessingStageRun.attempt_id == result["attempt_id"],
                DocumentProcessingStageRun.stage == "summary",
            )
        )
    ).scalars().one()
    assert runs.status == "skipped"


async def test_cancel_and_retry(kb, session):
    svc = KBDocumentIntakeService(session)
    created = await svc.ingest_document(
        kb["kb_id"], filename="y.txt", content_stream=_stream(b"y content")
    )
    # 取消：attempt + 未完成阶段全部 cancelled
    assert await svc.cancel_attempt(created["attempt_id"]) is True
    attempt = await session.get(DocumentProcessingAttempt, created["attempt_id"])
    assert attempt.status == "cancelled"
    # 终态再取消 → False
    assert await svc.cancel_attempt(created["attempt_id"]) is False

    # 从 parse 阶段重跑：新 attempt、source_stored 完成、parse 起 queued
    retry = await svc.retry_from_stage(created["attempt_id"], "parse")
    assert retry["attempt_id"] != created["attempt_id"]
    runs = (
        await session.execute(
            select(DocumentProcessingStageRun).where(
                DocumentProcessingStageRun.attempt_id == retry["attempt_id"]
            )
        )
    ).scalars().all()
    by_stage = {r.stage: r.status for r in runs}
    assert by_stage["source_stored"] == "succeeded"
    assert by_stage["parse"] == "queued"
    # 新 attempt 沿用原快照（不换资源）
    new_attempt = await session.get(DocumentProcessingAttempt, retry["attempt_id"])
    assert new_attempt.resource_snapshot == attempt.resource_snapshot
    assert new_attempt.fencing_token != attempt.fencing_token
