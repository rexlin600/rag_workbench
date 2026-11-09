"""KB Collection 懒建与修订激活测试（manifest 口径，引擎策略打桩，不接真实向量库）。

种子直接落 knowledge_bases + knowledge_base_configs + 索引修订（含
collection_manifest）；懒建结果断言修订 manifest 的 role=primary 条目。
"""

from __future__ import annotations

from types import SimpleNamespace

import pytest
from sqlalchemy import BigInteger, select
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.ext.compiler import compiles
from sqlmodel import SQLModel

from foundation.domains.ai_config.models.embedding_config import EmbeddingConfig
from foundation.domains.ai_config.models.file_storage import FileStorage
from foundation.domains.ai_config.models.vector_database import VectorDatabase
from foundation.domains.pipeline.models.kb_config import KnowledgeBaseConfig
from foundation.domains.pipeline.models.kb_index import KnowledgeIndexRevision
from foundation.domains.pipeline.models.knowledge_base import KnowledgeBase
from foundation.domains.pipeline.schemas.resp.collection_resp import CollectionInfo
from foundation.domains.pipeline.services.kb_collection_provisioning_service import (
    KBCollectionProvisioningService,
    KBProvisioningError,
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
                    KnowledgeBase.__table__,
                    KnowledgeBaseConfig.__table__,
                    KnowledgeIndexRevision.__table__,
                ],
            )
        )
    async with AsyncSession(engine, expire_on_commit=False) as sess:
        yield sess
    await engine.dispose()


@pytest.fixture
async def created_kb(session) -> tuple[int, VectorDatabase]:
    """直接种 KB + 单表直配 + r1 修订（provisioning），并返回向量库行。"""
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
        name="懒建测试库", status="draft", settings={},
        storage_instance_id=storage.id, config_revision=1,
    )
    session.add(kb)
    await session.flush()
    session.add(
        KnowledgeBaseConfig(
            knowledge_base_id=kb.id, config_revision=1,
            embedding_config_id=embed.id, vector_database_id=vdb.id,
            distance_metric="IP",
        )
    )
    session.add(
        KnowledgeIndexRevision(
            knowledge_base_id=kb.id, revision=1, state="provisioning", config_revision=1,
            model_bindings_snapshot={}, processing_config_snapshot={},
            index_config_snapshot={}, collection_manifest=[],
            compatibility_fingerprint="f" * 64,
        )
    )
    await session.commit()
    return kb.id, vdb


@pytest.fixture
def engine_calls(monkeypatch):
    """打桩集合策略工厂：``live`` 模拟向量库实查状态（name→dimension），
    ``fail_create`` 注入创建异常、``concurrent_winner`` 模拟并发竞争方建成的
    already-exists 场景。不接真实向量库。"""
    calls: list[object] = []
    live: dict[str, int] = {}
    ctl = {"fail_create": None, "concurrent_winner": False}

    class _FakeStrategy:
        def create_collection(self, data, index_type=None):
            calls.append(data)
            if ctl["fail_create"] is not None:
                if ctl["concurrent_winner"]:
                    live[data.name] = data.dimension
                raise ctl["fail_create"]
            live[data.name] = data.dimension
            return data

        def get_collection(self, name):
            if name not in live:
                return None
            return CollectionInfo(name=name, dimension=live[name])

        def delete_collection(self, name):
            live.pop(name, None)
            return True

    monkeypatch.setattr(
        "foundation.domains.pipeline.services.kb_collection_provisioning_service."
        "CollectionStrategyFactory.get_strategy",
        classmethod(lambda cls, name, config: _FakeStrategy()),
    )
    return SimpleNamespace(calls=calls, live=live, ctl=ctl)


async def test_lazy_create_then_idempotent(session, created_kb, engine_calls):
    kb_id, _ = created_kb
    svc = KBCollectionProvisioningService(session)
    entry = await svc.ensure_primary_collection(kb_id)

    assert entry["role"] == "primary"
    assert entry["name"] == f"kb_{kb_id}_r1_primary"
    assert entry["dimension"] == 1024
    assert entry["metric"] == "IP"
    assert entry["state"] == "ready"
    assert entry["schema_fingerprint"] == "f" * 64
    assert len(engine_calls.calls) == 1
    req = engine_calls.calls[0]
    assert req.metric_type == "IP" and req.dimension == 1024

    # manifest 持久化在修订行上（JSONB 整体赋新值）
    rev = (
        await session.execute(
            select(KnowledgeIndexRevision).where(KnowledgeIndexRevision.knowledge_base_id == kb_id)
        )
    ).scalars().one()
    assert rev.collection_manifest == [entry]

    # 二次调用幂等：manifest ready + 向量库实查命中 → 不再触发引擎创建
    entry2 = await svc.ensure_primary_collection(kb_id)
    assert entry2 == entry
    assert len(engine_calls.calls) == 1

    # 直配物理名是派生 Collection：不按旧口径自动回填同名知识库（无孤儿 KB）
    kbs = (
        await session.execute(select(KnowledgeBase).where(KnowledgeBase.deleted_flag.is_(False)))
    ).scalars().all()
    assert len(kbs) == 1 and kbs[0].id == kb_id


async def test_manifest_ready_but_live_missing_rebuilds(session, created_kb, engine_calls):
    """manifest 标记 ready 但向量库缺失（外部删库/建后崩溃）→ 按修订合同原地重建。"""
    kb_id, _ = created_kb
    svc = KBCollectionProvisioningService(session)
    entry = await svc.ensure_primary_collection(kb_id)
    assert len(engine_calls.calls) == 1

    engine_calls.live.clear()  # 模拟向量库侧集合被删
    rebuilt = await svc.ensure_primary_collection(kb_id)

    assert rebuilt["name"] == entry["name"]  # 同一修订合同 → 同一物理名
    assert rebuilt["dimension"] == entry["dimension"]
    assert rebuilt["state"] == "ready"
    assert len(engine_calls.calls) == 2  # 重建触发第二次 create
    rev = (
        await session.execute(
            select(KnowledgeIndexRevision).where(KnowledgeIndexRevision.knowledge_base_id == kb_id)
        )
    ).scalars().one()
    assert rev.collection_manifest == [rebuilt]  # 仍是单条 primary（翻新而非追加）


async def test_pre_create_live_hit_reconciles_without_create(session, created_kb, engine_calls):
    """创建前实查已存在（半建状态/并发已建）→ 跳过创建直接回填 manifest。"""
    kb_id, _ = created_kb
    engine_calls.live[f"kb_{kb_id}_r1_primary"] = 1024
    svc = KBCollectionProvisioningService(session)

    entry = await svc.ensure_primary_collection(kb_id)

    assert entry["name"] == f"kb_{kb_id}_r1_primary"
    assert len(engine_calls.calls) == 0  # 未触发 create
    rev = (
        await session.execute(
            select(KnowledgeIndexRevision).where(KnowledgeIndexRevision.knowledge_base_id == kb_id)
        )
    ).scalars().one()
    assert rev.collection_manifest == [entry]


async def test_existing_collection_dimension_mismatch_raises(session, created_kb, engine_calls):
    """向量库已存在但维度与修订合同不符 → 大声失败，拒绝写入错误 schema。"""
    kb_id, _ = created_kb
    engine_calls.live[f"kb_{kb_id}_r1_primary"] = 768
    svc = KBCollectionProvisioningService(session)

    with pytest.raises(KBProvisioningError, match="维度不符"):
        await svc.ensure_primary_collection(kb_id)


async def test_create_race_already_exists_reconciles(session, created_kb, engine_calls):
    """create 抛 already-exists 但并发竞争方已建成 → 复查命中，回填 manifest 不抛错。"""
    kb_id, _ = created_kb
    engine_calls.ctl["fail_create"] = RuntimeError("创建集合失败: collection already exist")
    engine_calls.ctl["concurrent_winner"] = True
    svc = KBCollectionProvisioningService(session)

    entry = await svc.ensure_primary_collection(kb_id)

    assert entry["name"] == f"kb_{kb_id}_r1_primary"
    assert len(engine_calls.calls) == 1
    rev = (
        await session.execute(
            select(KnowledgeIndexRevision).where(KnowledgeIndexRevision.knowledge_base_id == kb_id)
        )
    ).scalars().one()
    assert rev.collection_manifest == [entry]


async def test_create_permanent_failure_raises(session, created_kb, engine_calls):
    """create 真实失败且复查仍缺失 → 包装为 KBProvisioningError 上抛。"""
    kb_id, _ = created_kb
    engine_calls.ctl["fail_create"] = RuntimeError("connection refused")
    engine_calls.ctl["concurrent_winner"] = False
    svc = KBCollectionProvisioningService(session)

    with pytest.raises(KBProvisioningError, match="创建 Collection 失败"):
        await svc.ensure_primary_collection(kb_id)
    rev = (
        await session.execute(
            select(KnowledgeIndexRevision).where(KnowledgeIndexRevision.knowledge_base_id == kb_id)
        )
    ).scalars().one()
    assert rev.collection_manifest == []  # 失败不落 manifest


async def test_lazy_create_requires_revision_and_config(session, created_kb):
    kb_id, _ = created_kb
    svc = KBCollectionProvisioningService(session)
    # 删掉直配配置行 → 明确报错而不是猜默认值
    cfg = await KnowledgeBaseConfig.get_for_kb(session, kb_id)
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
