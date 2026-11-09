"""知识库文档接入服务测试（引擎策略与存储驱动打桩）。

JSONB 化口径：配置种子为 KnowledgeBaseConfig 单行；存储位置断言
version.storage_locations；阶段断言 attempt.trace；索引状态断言
version.index_states[str(revision_id)]。
"""

from __future__ import annotations

import sys
import types

import pytest
from sqlalchemy import BigInteger, select
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.ext.compiler import compiles
from sqlmodel import SQLModel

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
from foundation.domains.pipeline.services.kb_document_intake_service import (
    KBDocumentIntakeError,
    KBDocumentIntakeService,
)

pytestmark = pytest.mark.asyncio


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
                    KnowledgeBase.__table__,
                    KnowledgeBaseConfig.__table__,
                    KnowledgeIndexRevision.__table__,
                    KnowledgeDocument.__table__,
                    DocumentVersion.__table__,
                    DocumentProcessingAttempt.__table__,
                ],
            )
        )
    async with AsyncSession(engine, expire_on_commit=False) as sess:
        yield sess
    await engine.dispose()


@pytest.fixture(autouse=True)
def stub_deps(monkeypatch, tmp_path):
    """打桩：懒建 Collection 服务（provisioning 归并行改造面）+ 本地存储根。"""

    class _FakeProvisioningService:
        """最小合同实现：active/最新修订 + 伪 Collection 行。"""

        def __init__(self, session):
            self.session = session

        async def target_revision(self, kb):
            if kb.active_index_revision_id:
                rev = await self.session.get(
                    KnowledgeIndexRevision, kb.active_index_revision_id
                )
                if rev is not None:
                    return rev
            rows = (
                await self.session.execute(
                    select(KnowledgeIndexRevision)
                    .where(KnowledgeIndexRevision.knowledge_base_id == kb.id)
                    .order_by(KnowledgeIndexRevision.revision.desc())
                    .limit(1)
                )
            ).scalars().all()
            return rows[0]

        async def ensure_primary_collection(self, kb_id):
            """返回 manifest 条目（与真实 provisioning 合同一致）。"""
            kb = await self.session.get(KnowledgeBase, kb_id)
            revision = await self.target_revision(kb)
            return {
                "role": "primary",
                "name": f"kb_{kb_id}_r{revision.revision}_primary",
                "dimension": 1024,
                "metric": "COSINE",
                "state": "ready",
                "schema_fingerprint": revision.compatibility_fingerprint,
            }

    fake_module = types.ModuleType(
        "foundation.domains.pipeline.services.kb_collection_provisioning_service"
    )
    fake_module.KBCollectionProvisioningService = _FakeProvisioningService
    monkeypatch.setitem(
        sys.modules,
        "foundation.domains.pipeline.services.kb_collection_provisioning_service",
        fake_module,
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
    kb = KnowledgeBase(
        name="接入测试库", status="draft", settings={},
        storage_instance_id=storage.id, config_revision=1,
    )
    session.add(kb)
    await session.flush()
    session.add(
        KnowledgeBaseConfig(
            knowledge_base_id=kb.id,
            embedding_config_id=embed.id,
            vector_database_id=vdb.id,
            parser_routes=[],
            chunk_strategy_code="simple",
            chunk_config={},
            enrichment_config={"summary": True, "auto_tag": True, "questions": False},
            media_config={},
            graph_enabled=False,
        )
    )
    session.add(
        KnowledgeIndexRevision(
            knowledge_base_id=kb.id, revision=1, state="provisioning",
            config_revision=1, model_bindings_snapshot={}, processing_config_snapshot={},
            index_config_snapshot={}, compatibility_fingerprint="f" * 64,
        )
    )
    await session.commit()
    return {"kb_id": kb.id, "storage": storage, "vdb": vdb}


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

    # 版本 + 存储位置 + 索引状态
    version = await session.get(DocumentVersion, result["document_version_id"])
    assert version.bytes == len(b"fake pdf bytes" * 100)
    # 原始文件名/扩展名必须随版本冻结：object key 为纯哈希名，
    # 解析路由（loader/格式组）依赖此列而非临时文件后缀（V2 审计 §5）。
    assert version.original_filename == "PRD-v4.pdf"
    assert version.file_extension == "pdf"
    locations = version.storage_locations
    assert len(locations) == 1
    loc = locations[0]
    assert loc["object_role"] == "source" and loc["is_primary"] is True
    assert loc["state"] == "available"
    assert loc["object_key"] == result["object_key"]
    assert loc["checksum"] == result["checksum"]
    assert loc["bytes"] == result["bytes"]
    assert loc["storage_instance_id"] == storage_row.id
    revision = (
        await session.execute(select(KnowledgeIndexRevision))
    ).scalars().one()
    state = version.index_states[str(revision.id)]
    assert state["query_state"] == "pending"
    assert state["graph_state"] == "not_requested"
    assert state["active_attempt_id"] is None

    # 阶段预建：source_stored 完成、主链 queued、questions 跳过（配置 False）、图谱跳过
    attempt = await session.get(DocumentProcessingAttempt, result["attempt_id"])
    by_stage = {item["stage"]: item["status"] for item in attempt.trace}
    assert by_stage["source_stored"] == "succeeded"
    assert by_stage["parse"] == "queued" and by_stage["queryable"] == "queued"
    assert by_stage["questions"] == "skipped"  # KB 配置未启用
    assert by_stage["summary"] == "queued" and by_stage["auto_tag"] == "queued"
    assert by_stage["graph_extract"] == "skipped" and by_stage["graph_index"] == "skipped"
    source_item = next(i for i in attempt.trace if i["stage"] == "source_stored")
    assert source_item["progress"] == 100
    assert source_item["started_at"] and source_item["finished_at"]

    # 冻结快照：资源定位完整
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
    # 存储位置查重：主副本不重复追加
    version = await session.get(DocumentVersion, first["document_version_id"])
    assert len(version.storage_locations) == 1
    assert len(version.index_states) == 1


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
    summary = next(i for i in attempt.trace if i["stage"] == "summary")
    assert summary["status"] == "skipped"


async def test_snapshot_chunk_params_merge_catalog_defaults(kb, session):
    """直配未填切块参数时冻结快照并入策略目录默认值（Trace/概览可见生效参数）。

    口径与 worker 一致：目录默认 ⊕ KB 直配（覆写另存，worker 最后合并）。
    """
    cfg = await KnowledgeBaseConfig.get_for_kb(session, kb["kb_id"])
    cfg.chunk_config = {"chunk_size": 512}
    await session.commit()

    svc = KBDocumentIntakeService(session)
    result = await svc.ingest_document(
        kb["kb_id"], filename="cp.txt", content_stream=_stream(b"chunk params"), mime_type="text/plain"
    )
    attempt = await session.get(DocumentProcessingAttempt, result["attempt_id"])
    chunk = attempt.effective_config_snapshot["chunk"]
    assert chunk["chunk_params"]["chunk_size"] == 512  # 直配覆盖目录默认（simple 默认 1000）
    assert chunk["chunk_params"]["chunk_overlap"] == 200  # 未配置的键由目录默认补齐
    assert chunk["overrides"] == {}


async def test_cancel_and_retry(kb, session):
    svc = KBDocumentIntakeService(session)
    created = await svc.ingest_document(
        kb["kb_id"], filename="y.txt", content_stream=_stream(b"y content")
    )
    # 取消：attempt + 未完成阶段全部 cancelled
    assert await svc.cancel_attempt(created["attempt_id"]) is True
    attempt = await session.get(DocumentProcessingAttempt, created["attempt_id"])
    assert attempt.status == "cancelled"
    by_stage = {item["stage"]: item["status"] for item in attempt.trace}
    assert by_stage["parse"] == "cancelled" and by_stage["queryable"] == "cancelled"
    # 终态再取消 → False
    assert await svc.cancel_attempt(created["attempt_id"]) is False

    # 从 parse 阶段重跑：新 attempt、source_stored 完成、parse 起 queued
    retry = await svc.retry_from_stage(created["attempt_id"], "parse")
    assert retry["attempt_id"] != created["attempt_id"]
    new_attempt = await session.get(DocumentProcessingAttempt, retry["attempt_id"])
    by_stage = {item["stage"]: item["status"] for item in new_attempt.trace}
    assert by_stage["source_stored"] == "succeeded"
    assert by_stage["parse"] == "queued"
    # 新 attempt 沿用原快照（不换资源）
    assert new_attempt.resource_snapshot == attempt.resource_snapshot
    assert new_attempt.fencing_token != attempt.fencing_token
    # 索引状态回置 pending（等待新 attempt 重跑）
    version = await session.get(DocumentVersion, created["document_version_id"])
    revision = (
        await session.execute(select(KnowledgeIndexRevision))
    ).scalars().one()
    assert version.index_states[str(revision.id)]["query_state"] == "pending"


async def test_retry_trace_marks_disabled_enrichment_skipped(kb, session):
    """重跑重建 Trace：关闭的富化/图谱阶段直接标 skipped（与上传预建 Trace 同口径），
    不得以 queued 滞留——否则 Trace 面板会把「已跳过」显示成「排队中」。"""
    svc = KBDocumentIntakeService(session)
    created = await svc.ingest_document(
        kb["kb_id"], filename="skip.txt", content_stream=_stream(b"skip me")
    )
    assert await svc.cancel_attempt(created["attempt_id"]) is True
    retry = await svc.retry_from_stage(created["attempt_id"], "parse")
    attempt = await session.get(DocumentProcessingAttempt, retry["attempt_id"])
    by_stage = {item["stage"]: item["status"] for item in attempt.trace}
    # KB 配置：questions 关闭、图谱未开启 → 重跑 Trace 直接标 skipped
    assert by_stage["questions"] == "skipped"
    assert by_stage["graph_extract"] == "skipped" and by_stage["graph_index"] == "skipped"
    # 开启的富化阶段照常排队等待执行
    assert by_stage["summary"] == "queued" and by_stage["auto_tag"] == "queued"
    assert by_stage["parse"] == "queued"


async def test_provisioning_failure_writes_no_storage_object(session, kb, monkeypatch):
    """校验前置：修订/集合不就绪时接入失败 → 文件尚未落盘（无孤儿对象）、无版本行。"""
    import sys
    import types

    class _FailingProvisioning:
        def __init__(self, session):
            self.session = session

        async def target_revision(self, kb):
            raise RuntimeError(f"知识库 {kb.id} 没有可用的索引修订")

        async def ensure_primary_collection(self, kb_id):
            raise RuntimeError(f"知识库 {kb_id} 没有可用的索引修订")

    fake_module = types.ModuleType(
        "foundation.domains.pipeline.services.kb_collection_provisioning_service"
    )
    fake_module.KBCollectionProvisioningService = _FailingProvisioning
    monkeypatch.setitem(
        sys.modules,
        "foundation.domains.pipeline.services.kb_collection_provisioning_service",
        fake_module,
    )

    put_calls: list[str] = []
    import foundation.engine.provider.storage.local_driver as ld

    async def _spy_put_stream(self, key, stream, *, length=None):
        put_calls.append(key)
        raise AssertionError("provisioning 失败时不应写存储")

    monkeypatch.setattr(ld.LocalStorageDriver, "put_stream", _spy_put_stream)

    svc = KBDocumentIntakeService(session)
    with pytest.raises(RuntimeError, match="没有可用的索引修订"):
        await svc.ingest_document(
            kb["kb_id"], filename="a.txt", content_stream=_stream(b"hello")
        )

    assert put_calls == []
    # 回滚后以新事务视角校验：document/version 行未持久化
    await session.rollback()
    assert (await session.execute(select(KnowledgeDocument))).scalars().all() == []
    assert (await session.execute(select(DocumentVersion))).scalars().all() == []


async def _cancel_midchain_attempt(kb, session):
    """构造「解析/切块/embed 已完成、vector_index 取消」的 attempt，返回 (id, embed元素, chunk元素)。"""
    svc = KBDocumentIntakeService(session)
    result = await svc.ingest_document(
        kb["kb_id"], filename="resume.txt", content_stream=_stream(b"resume me"), mime_type="text/plain"
    )
    attempt = await session.get(DocumentProcessingAttempt, result["attempt_id"])
    trace = [dict(i) for i in attempt.trace]
    by_stage = {i["stage"]: i for i in trace}
    for stage, artifact in (
        ("parse", {
            "artifact_type": "parse_output", "storage_uri": "/cache/loaded.jsonl",
            "metadata": {"file_path": "/cache/loaded.jsonl", "loader": "text_loader"},
        }),
        ("chunk", {
            "artifact_type": "chunk_output", "storage_uri": "/cache/chunked.jsonl",
            "metadata": {"file_path": "/cache/chunked.jsonl", "item_count": 3, "strategy": "simple"},
        }),
    ):
        item = by_stage[stage]
        item["status"] = "succeeded"
        item["progress"] = 100
        item["artifacts"] = [artifact]
        item["started_at"] = item["finished_at"] = "2026-01-01T00:00:00"
    # embed 已产出（有产物文件），vector_index 取消 → 残留向量待清理场景
    by_stage["embed"]["status"] = "succeeded"
    by_stage["embed"]["progress"] = 100
    by_stage["embed"]["artifacts"] = [{
        "artifact_type": "embed_output", "storage_uri": "/cache/embedded.jsonl",
        "metadata": {"file_path": "/cache/embedded.jsonl"},
    }]
    by_stage["embed"]["started_at"] = by_stage["embed"]["finished_at"] = "2026-01-01T00:00:01"
    by_stage["vector_index"]["status"] = "cancelled"
    attempt.status = "cancelled"
    attempt.trace = trace
    await session.commit()
    return result["attempt_id"], by_stage["embed"], by_stage["chunk"]


async def test_retry_auto_resume_copies_completed_stages(kb, session):
    """取消后重跑：自动从 vector_index 续跑；已完成阶段沿用（succeeded+resumed+产物拷贝）。"""
    origin_id, origin_embed_item, origin_chunk_item = await _cancel_midchain_attempt(kb, session)
    svc = KBDocumentIntakeService(session)
    result = await svc.retry_from_stage(origin_id, None)  # None → 自动推断

    assert result["from_stage"] == "vector_index"
    attempt = await session.get(DocumentProcessingAttempt, result["attempt_id"])
    by_stage = {i["stage"]: i for i in attempt.trace}
    # 沿用：succeeded + resumed + 原 artifacts/时间戳
    for stage in ("parse", "chunk", "embed"):
        item = by_stage[stage]
        assert item["status"] == "succeeded" and item["resumed"] is True
        assert item["artifacts"]
        assert item["started_at"] and item["finished_at"]
    assert by_stage["chunk"]["artifacts"] == origin_chunk_item["artifacts"]
    # embed 沿用时不挂 stale_artifacts（清理直接用沿用的嵌入产物文件）
    assert by_stage["embed"].get("stale_artifacts") is None
    assert by_stage["vector_index"]["status"] == "queued"
    # 源 attempt 不受影响
    origin = await session.get(DocumentProcessingAttempt, origin_id)
    assert origin.status == "cancelled"


async def test_retry_explicit_stage_attaches_stale_embed_artifacts(kb, session):
    """显式从 chunk 重跑：embed 将重跑（产生新向量 ID），origin 嵌入产物挂为 stale_artifacts。"""
    origin_id, origin_embed_item, _ = await _cancel_midchain_attempt(kb, session)
    svc = KBDocumentIntakeService(session)
    result = await svc.retry_from_stage(origin_id, "chunk")

    assert result["from_stage"] == "chunk"
    attempt = await session.get(DocumentProcessingAttempt, result["attempt_id"])
    by_stage = {i["stage"]: i for i in attempt.trace}
    assert by_stage["parse"]["status"] == "succeeded" and by_stage["parse"]["resumed"] is True
    for stage in ("chunk", "embed", "vector_index"):
        assert by_stage[stage]["status"] == "queued"
        assert "resumed" not in by_stage[stage]
    assert by_stage["embed"]["stale_artifacts"] == origin_embed_item["artifacts"]


async def test_retry_rejects_running_attempt(kb, session):
    svc = KBDocumentIntakeService(session)
    created = await svc.ingest_document(
        kb["kb_id"], filename="run.txt", content_stream=_stream(b"x"), mime_type="text/plain"
    )
    attempt = await session.get(DocumentProcessingAttempt, created["attempt_id"])
    attempt.status = "running"
    await session.commit()
    with pytest.raises(KBDocumentIntakeError, match="执行"):
        await svc.retry_from_stage(created["attempt_id"], "parse")


async def test_retry_all_succeeded_falls_back_to_full_chain(kb, session):
    """trace 全部 succeeded（如激活失败）→ 自动推断回退 parse 全链重跑。"""
    svc = KBDocumentIntakeService(session)
    created = await svc.ingest_document(
        kb["kb_id"], filename="full.txt", content_stream=_stream(b"x"), mime_type="text/plain"
    )
    attempt = await session.get(DocumentProcessingAttempt, created["attempt_id"])
    attempt.status = "failed"
    trace = [dict(i) for i in attempt.trace]
    for item in trace:
        if item["stage"] != "source_stored":
            item["status"] = "succeeded"
    attempt.trace = trace
    await session.commit()
    result = await svc.retry_from_stage(created["attempt_id"], None)
    assert result["from_stage"] == "parse"
