"""KB Collection 懒建与修订激活测试（引擎策略打桩，不接真实向量库）。"""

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
from foundation.domains.pipeline.models.knowledge_base import (
    KnowledgeBase,
    KnowledgeBaseCollection,
)
from foundation.domains.pipeline.schemas.req.kb_direct_config_req import (
    KBIndexConfigPayload,
    KBModelBindingPayload,
    KBProcessingConfigPayload,
    KBDirectConfigPayload,
)
from foundation.domains.pipeline.services.kb_collection_provisioning_service import (
    KBProvisioningError,
    KBCollectionProvisioningService,
)
from foundation.domains.pipeline.services.kb_direct_config_service import (
    KBDirectConfigService,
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
                ],
            )
        )
    async with AsyncSession(engine, expire_on_commit=False) as sess:
        yield sess
    await engine.dispose()


@pytest.fixture
async def created_kb(session) -> tuple[int, VectorDatabase]:
    """经直配服务创建 KB（含 r1 修订），并返回向量库行。"""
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
            name="懒建测试库",
            storage_instance_id=storage.id,
            model_bindings=[KBModelBindingPayload(role="embedding", config_id=embed.id)],
            index=KBIndexConfigPayload(vector_database_id=vdb.id, distance_metric="IP"),
            processing=KBProcessingConfigPayload(),
        )
    )
    return result.knowledge_base_id, vdb


@pytest.fixture
def engine_calls(monkeypatch):
    """打桩集合策略工厂：记录 create_collection 请求，不接真实向量库。"""
    calls: list[object] = []

    class _FakeStrategy:
        def create_collection(self, data, index_type=None):
            calls.append(data)
            return data

        def delete_collection(self, name):
            return True

    monkeypatch.setattr(
        "foundation.domains.pipeline.services.kb_collection_provisioning_service."
        "CollectionStrategyFactory.get_strategy",
        classmethod(lambda cls, name, config: _FakeStrategy()),
    )
    return calls


async def test_lazy_create_then_idempotent(session, created_kb, engine_calls):
    kb_id, vdb = created_kb
    svc = KBCollectionProvisioningService(session)
    row = await svc.ensure_primary_collection(kb_id)

    assert row.physical_collection_name == f"kb_{kb_id}_r1_primary"
    assert row.dimension == 1024
    assert row.distance_metric == "IP"
    assert row.state == "ready"
    assert row.vector_store_id == vdb.id
    assert row.collection_metadata_id is not None, "过渡桥接：旧读路径依赖 metadata"
    assert len(engine_calls) == 1
    req = engine_calls[0]
    assert req.metric_type == "IP" and req.dimension == 1024

    # 二次调用幂等：不再触发引擎创建
    row2 = await svc.ensure_primary_collection(kb_id)
    assert row2.id == row.id
    assert len(engine_calls) == 1

    # 直配物理名是派生 Collection：不按旧口径自动回填同名知识库（无孤儿 KB）
    kbs = (
        await session.execute(select(KnowledgeBase).where(KnowledgeBase.deleted_flag.is_(False)))
    ).scalars().all()
    assert len(kbs) == 1 and kbs[0].id == kb_id


async def test_lazy_create_requires_revision_and_config(session, created_kb):
    kb_id, _ = created_kb
    svc = KBCollectionProvisioningService(session)
    # 删掉索引配置 → 明确报错而不是猜默认值
    cfg = (
        await session.execute(
            select(KnowledgeBaseIndexConfig).where(KnowledgeBaseIndexConfig.knowledge_base_id == kb_id)
        )
    ).scalar_one()
    await session.delete(cfg)
    await session.commit()
    with pytest.raises(KBProvisioningError, match="索引配置"):
        await svc.ensure_primary_collection(kb_id)


async def test_activate_revision_flow(session, created_kb, engine_calls):
    kb_id, _ = created_kb
    svc = KBCollectionProvisioningService(session)
    rev1 = (
        await session.execute(
            select(KnowledgeIndexRevision).where(KnowledgeIndexRevision.knowledge_base_id == kb_id)
        )
    ).scalars().one()
    assert rev1.state == "provisioning"

    activated = await svc.activate_revision(kb_id, rev1.id)
    assert activated.state == "active"
    kb = await session.get(KnowledgeBase, kb_id)
    assert kb.active_index_revision_id == rev1.id

    # 重复激活幂等
    again = await svc.activate_revision(kb_id, rev1.id)
    assert again.state == "active"


async def test_activate_rejects_foreign_revision(session, created_kb):
    kb_id, _ = created_kb
    svc = KBCollectionProvisioningService(session)
    with pytest.raises(KBProvisioningError, match="不属于"):
        await svc.activate_revision(kb_id, 99999)


async def test_target_revision_prefers_active(session, created_kb):
    kb_id, _ = created_kb
    svc = KBCollectionProvisioningService(session)
    kb = await session.get(KnowledgeBase, kb_id)
    rev = await svc.target_revision(kb)
    assert rev.revision == 1  # 无 active 时取最新
    await svc.activate_revision(kb_id, rev.id)
    kb = await session.get(KnowledgeBase, kb_id)
    assert (await svc.target_revision(kb)).id == rev.id
