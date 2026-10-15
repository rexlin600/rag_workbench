"""图谱构建批次 + 存储迁移服务测试（引擎/驱动打桩）。"""

from __future__ import annotations

import pytest
from sqlalchemy import BigInteger, select
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.ext.compiler import compiles
from sqlmodel import SQLModel

from foundation.domains.ai_config.models.embedding_config import EmbeddingConfig
from foundation.domains.ai_config.models.file_storage import FileStorage
from foundation.domains.ai_config.models.graph_store import GraphStore
from foundation.domains.ai_config.models.llm_config import LLMConfig
from foundation.domains.ai_config.models.vector_database import VectorDatabase
from foundation.domains.pipeline.models.collection_metadata import CollectionMetadata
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
from foundation.domains.pipeline.models.kb_tasks import (
    KnowledgeGraphBuild,
    KnowledgeGraphBuildDocument,
    KnowledgeStorageMigration,
)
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
from foundation.domains.pipeline.services.kb_direct_config_service import (
    KBDirectConfigService,
)
from foundation.domains.pipeline.services.kb_graph_build_service import (
    KBGraphBuildError,
    KBGraphBuildService,
)
from foundation.domains.pipeline.services.kb_storage_migration_service import (
    KBStorageMigrationError,
    KBStorageMigrationService,
)

pytestmark = pytest.mark.asyncio


@compiles(JSONB, "sqlite")
def _jsonb_sqlite(type_, compiler, **kw):
    return "JSON"


@compiles(BigInteger, "sqlite")
def _bigint_sqlite(type_, compiler, **kw):
    return "INTEGER"


@pytest.fixture
async def session():
    engine = create_async_engine("sqlite+aiosqlite://")
    async with engine.begin() as conn:
        await conn.run_sync(
            lambda sc: SQLModel.metadata.create_all(
                sc,
                tables=[
                    FileStorage.__table__,
                    EmbeddingConfig.__table__,
                    LLMConfig.__table__,
                    GraphStore.__table__,
                    VectorDatabase.__table__,
                    CollectionMetadata.__table__,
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
                    DocumentStorageObject.__table__,
                    DocumentIndexState.__table__,
                    KnowledgeGraphBuild.__table__,
                    KnowledgeGraphBuildDocument.__table__,
                    KnowledgeStorageMigration.__table__,
                ],
            )
        )
    async with AsyncSession(engine, expire_on_commit=False) as sess:
        yield sess
    await engine.dispose()


@pytest.fixture(autouse=True)
def stub_engine(monkeypatch, tmp_path):
    class _FakeStrategy:
        def create_collection(self, data, index_type=None):
            return data

    monkeypatch.setattr(
        "foundation.domains.pipeline.services.kb_collection_provisioning_service."
        "CollectionStrategyFactory.get_strategy",
        classmethod(lambda cls, name, config: _FakeStrategy()),
    )
    import foundation.engine.provider.storage.local_driver as ld

    monkeypatch.setattr(ld, "default_local_root", lambda: tmp_path / "storage")


class _FakeManager:
    def __init__(self):
        self.enqueued: list[tuple[str, dict]] = []

    def enqueue(self, job_type, params, label=""):
        self.enqueued.append((job_type, params))
        return type("J", (), {"id": "fake"})()


async def _kb_with_graph(session, *, graph_enabled: bool) -> tuple[int, _FakeManager]:
    from foundation.domains.ai_config.models.llm_config import LLMConfig

    storage = FileStorage(storage_type="local", storage_name="local-default", is_builtin=True)
    embed = EmbeddingConfig(
        provider="Alibaba", provider_display_name="阿里云", model_name="te-v4",
        model_display_name="t", is_local=False, dimensions=[1024],
        model_key="k", deleted_flag=False,
    )
    llm = LLMConfig(
        provider="dashscope", provider_display_name="阿里云百炼", model_name="qwen-plus",
        model_display_name="qwen-plus", model_type="chat", auth_type="api_key",
        supports_reasoning=False, supports_streaming=True, supports_vision=False,
        supports_function=False, is_enabled=True, deleted_flag=False,
    )
    vdb = VectorDatabase(
        provider="Zilliz", provider_display_name="Z", vector_db_name="milvus-prod",
        vector_db_display_name="m", engine_type="milvus", hybrid_support="native",
        is_local=True, enable=True, enabled=True, parameters=[], deleted_flag=False,
    )
    graph_store = GraphStore(
        name="neo4j-prod", uri="bolt://localhost:7687", user="neo4j",
        is_default=False, engine_type="neo4j", enabled=True, deleted_flag=False,
    )
    session.add_all([storage, embed, llm, vdb, graph_store])
    await session.flush()
    direct = KBDirectConfigService(session)
    result = await direct.create(
        KBDirectConfigPayload(
            name="图谱测试库" if graph_enabled else "迁移测试库",
            storage_instance_id=storage.id,
            model_bindings=[
                KBModelBindingPayload(role="embedding", config_id=embed.id),
                KBModelBindingPayload(role="graph_extract", config_id=llm.id),
            ],
            index=KBIndexConfigPayload(vector_database_id=vdb.id),
            processing=KBProcessingConfigPayload(),
            graph=KBGraphConfigPayload(
                enabled=graph_enabled,
                graph_store_id=graph_store.id if graph_enabled else None,
                graph_extract_llm_config_id=llm.id if graph_enabled else None,
            ),
        )
    )
    return result.knowledge_base_id, storage


# ===================== 图谱构建批次 =====================


async def test_graph_build_requires_enabled_config(session):
    kb_id, _ = await _kb_with_graph(session, graph_enabled=False)
    manager = _FakeManager()
    with pytest.raises(KBGraphBuildError, match="未启用图谱"):
        await KBGraphBuildService(session, manager).start_build(kb_id, "all_queryable")


async def test_graph_build_requires_active_revision(session):
    kb_id, _ = await _kb_with_graph(session, graph_enabled=True)
    manager = _FakeManager()
    with pytest.raises(KBGraphBuildError, match="激活的索引修订"):
        await KBGraphBuildService(session, manager).start_build(kb_id, "all_queryable")


async def _activate_with_one_queryable_doc(session, kb_id: int) -> int:
    """激活修订并造一个 queryable 文档版本。"""
    kb = await session.get(KnowledgeBase, kb_id)
    revision = (
        await session.execute(
            select(KnowledgeIndexRevision).where(KnowledgeIndexRevision.knowledge_base_id == kb_id)
        )
    ).scalars().one()
    revision.state = "active"
    kb.active_index_revision_id = revision.id
    document = KnowledgeDocument(knowledge_base_id=kb_id, title="doc.txt")
    session.add(document)
    await session.flush()
    version = DocumentVersion(
        document_id=document.id, version_no=1, content_hash="h" * 64,
        mime_type="text/plain", bytes=10,
    )
    session.add(version)
    await session.flush()
    session.add(
        DocumentIndexState(
            document_version_id=version.id, index_revision_id=revision.id,
            query_state="queryable", graph_state="not_requested",
        )
    )
    await session.commit()
    return version.id


async def test_graph_build_batch_lifecycle(session):
    kb_id, _ = await _kb_with_graph(session, graph_enabled=True)
    version_id = await _activate_with_one_queryable_doc(session, kb_id)
    manager = _FakeManager()
    svc = KBGraphBuildService(session, manager)

    build = await svc.start_build(kb_id, "all_queryable")
    assert build["status"] == "queued"
    assert build["document_count"] == 1
    # 图谱任务已入队并携带批次上下文
    assert len(manager.enqueued) == 1
    job_type, params = manager.enqueued[0]
    assert job_type == "graph" and params["build_id"] == build["id"]
    assert params["runtime_snapshot"]["resources"]["graph_store_id"] is not None
    # 文档图谱状态置 building
    state = (
        await session.execute(select(DocumentIndexState))
    ).scalars().one()
    assert state.graph_state == "building"

    # 运行/完成回填
    await svc.mark_running(build["id"])
    await svc.mark_finished(build["id"], succeeded=True)
    builds = await svc.list_builds(kb_id)
    assert builds[0]["status"] == "succeeded"
    assert builds[0]["document_stats"]["succeeded"] == 1
    state = (
        await session.execute(select(DocumentIndexState))
    ).scalars().one()
    assert state.graph_state == "ready"

    # 重复入队拦截：同库并发批次……（本用例直接验证终态保护）
    with pytest.raises(KBGraphBuildError):
        await svc.cancel_build(build["id"])


async def test_graph_build_pause_resume(session):
    kb_id, _ = await _kb_with_graph(session, graph_enabled=True)
    await _activate_with_one_queryable_doc(session, kb_id)
    manager = _FakeManager()
    svc = KBGraphBuildService(session, manager)
    build = await svc.start_build(kb_id, "all_queryable")

    paused = await svc.pause_build(build["id"])
    assert paused["status"] == "paused"
    resumed = await svc.resume_build(build["id"])
    assert resumed["status"] == "queued"
    cancelled = await svc.cancel_build(build["id"])
    assert cancelled["status"] == "cancelled"
    # 取消后未执行文档置 skipped
    docs = (
        await session.execute(select(KnowledgeGraphBuildDocument))
    ).scalars().all()
    assert all(d.status == "skipped" for d in docs)


# ===================== 存储迁移 =====================


async def _seed_two_storages_with_objects(session, kb_id: int) -> int:
    """补第二个存储实例与两个 KB 对象，返回目标实例 id。"""
    target = FileStorage(storage_type="local", storage_name="backup-disk", is_builtin=False)
    session.add(target)
    await session.flush()
    document = KnowledgeDocument(knowledge_base_id=kb_id, title="m.txt")
    session.add(document)
    await session.flush()
    # 两个版本各一个 source 主副本（部分唯一索引：每版本×角色恰一个主副本）
    versions = []
    for no in (1, 2):
        version = DocumentVersion(
            document_id=document.id, version_no=no, content_hash=f"m{no}" * 32,
            mime_type="text/plain", bytes=8,
        )
        session.add(version)
        await session.flush()
        versions.append(version)

    from foundation.engine.provider.storage import build_storage_driver

    kb = await session.get(KnowledgeBase, kb_id)
    driver = build_storage_driver("local", kb.storage_instance_id, {})
    for version in versions:
        key = f"knowledge-bases/{kb_id}/documents/{version.id}/source/obj"

        async def _stream(data: bytes = b"payload!"):
            yield data

        await driver.put_stream(key, _stream())
        session.add(
            DocumentStorageObject(
                document_version_id=version.id,
                storage_instance_id=kb.storage_instance_id,
                object_role="source",
                object_key=key,
                checksum="c" * 64,
                bytes=8,
                state="available",
                is_primary=True,
            )
        )
    await session.commit()
    return target.id


async def test_storage_migration_full_flow(session):
    kb_id, _ = await _kb_with_graph(session, graph_enabled=False)
    target_id = await _seed_two_storages_with_objects(session, kb_id)
    svc = KBStorageMigrationService(session)

    migration = await svc.create_migration(kb_id, target_id)
    assert migration["status"] == "queued"
    assert migration["retention_until"] is not None

    result = await svc.run_migration(migration["id"])
    assert result["status"] == "succeeded", result
    progress = result["progress"]
    assert progress["copied"] == 2 and progress["switched"] == 2

    # 对象已双副本：目标为主、旧副本失主保留（保留窗口）
    objects = (
        await session.execute(select(DocumentStorageObject).order_by(DocumentStorageObject.id))
    ).scalars().all()
    assert len(objects) == 4
    primary = [o for o in objects if o.is_primary]
    assert len(primary) == 2
    assert all(o.storage_instance_id == target_id for o in primary)
    replicas = [o for o in objects if not o.is_primary]
    assert all(o.state == "available" for o in replicas)

    # KB 新对象写入位置已切到目标实例
    kb = await session.get(KnowledgeBase, kb_id)
    assert kb.storage_instance_id == target_id

    # 重复迁移同目标 → 拒绝
    with pytest.raises(KBStorageMigrationError, match="相同"):
        await svc.create_migration(kb_id, target_id)


async def test_storage_migration_rejects_same_target_and_active(session):
    kb_id, storage = await _kb_with_graph(session, graph_enabled=False)
    svc = KBStorageMigrationService(session)
    with pytest.raises(KBStorageMigrationError, match="相同"):
        await svc.create_migration(kb_id, storage.id)

    target = FileStorage(storage_type="local", storage_name="t2", is_builtin=False)
    session.add(target)
    await session.flush()
    m1 = await svc.create_migration(kb_id, target.id)
    with pytest.raises(KBStorageMigrationError, match="进行中"):
        await svc.create_migration(kb_id, target.id)
    cancelled = await svc.cancel_migration(m1["id"])
    assert cancelled["status"] == "cancelled"
