"""知识库直配路由行为测试（/knowledge-bases 直配 5 操作）。

自带 app + 全量元数据 sqlite；覆盖：config-options 目录（度量收窄/仅
启用资源）、direct 创建（422 字段级错误体）、config 读取回填、PUT 409
结构锁定拦截（config_locked + changed_fields）。
"""

from __future__ import annotations

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlmodel import SQLModel

import foundation.domains.ai_config.models
import foundation.domains.pipeline.models  # noqa: F401
from foundation.domains.ai_config.models.embedding_config import EmbeddingConfig
from foundation.domains.ai_config.models.file_storage import FileStorage
from foundation.domains.ai_config.models.vector_database import VectorDatabase
from foundation.infra.database import get_session
from server.bootstrap.errors import register_exception_handlers
from server.routers.pipeline import router as pipeline_router

pytestmark = pytest.mark.asyncio


@pytest.fixture
async def session():
    engine = create_async_engine("sqlite+aiosqlite://")
    async with engine.begin() as conn:
        await conn.run_sync(SQLModel.metadata.create_all)
    async with AsyncSession(engine, expire_on_commit=False) as sess:
        yield sess
    await engine.dispose()


@pytest.fixture
async def client(session):
    app = FastAPI()
    app.include_router(pipeline_router)
    register_exception_handlers(app)

    async def _override():
        yield session

    app.dependency_overrides[get_session] = _override
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as http:
        yield http


async def _seed(session) -> dict:
    storage = FileStorage(
        storage_type="local", storage_name="local-default", display_name="本地存储", is_builtin=True
    )
    embed = EmbeddingConfig(
        provider="Alibaba", provider_display_name="阿里云", model_name="text-embedding-v4",
        model_display_name="text-embedding-v4", is_local=False, dimensions=[1024],
        model_key="Alibaba/text-embedding-v4", deleted_flag=False,
    )
    embed_alt = EmbeddingConfig(
        provider="BAAI", provider_display_name="智源", model_name="bge-large-zh",
        model_display_name="bge-large-zh", is_local=False, dimensions=[1024],
        model_key="BAAI/bge-large-zh", deleted_flag=False,
    )
    milvus = VectorDatabase(
        provider="Zilliz", provider_display_name="Zilliz", vector_db_name="milvus-prod",
        vector_db_display_name="milvus-prod", engine_type="milvus", hybrid_support="native",
        is_local=True, enable=True, enabled=True, parameters=[], deleted_flag=False,
    )
    dashvector = VectorDatabase(
        provider="Alibaba", provider_display_name="阿里云", vector_db_name="dv",
        vector_db_display_name="dv", engine_type="dashvector", hybrid_support="none",
        is_local=True, enable=True, enabled=True, parameters=[], deleted_flag=False,
    )
    session.add_all([storage, embed, embed_alt, milvus, dashvector])
    await session.flush()
    return {"storage": storage, "embed": embed, "embed_alt": embed_alt,
            "milvus": milvus, "dashvector": dashvector}


def _payload(r: dict, **over) -> dict:
    base = dict(
        name="产品技术文档库",
        storage_instance_id=r["storage"].id,
        model_bindings=[{"role": "embedding", "config_id": r["embed"].id}],
        parser_bindings=[],
        index={"vector_database_id": r["milvus"].id, "distance_metric": "COSINE"},
        processing={"chunk_strategy_code": "simple", "chunk_params": {}},
        media={},
        graph={},
    )
    base.update(over)
    return base


async def test_config_options_lists_enabled_and_narrows_metrics(client, session):
    r = await _seed(session)
    # 模型默认参数（新增模型表单写入 model_config_extra.dimensions=1024）：
    # options 的 dimension 应取默认档位 1024 而非最大档位
    r["embed"].model_config_extra = {"dimensions": 1024}
    r["embed_alt"].model_config_extra = {"dimensions": 1024}
    session.add_all([r["embed"], r["embed_alt"]])
    await session.flush()

    resp = await client.get("/knowledge-bases/config-options")
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["default_storage_instance_id"] == r["storage"].id
    milvus_entry = next(v for v in body["vector_databases"] if v["id"] == r["milvus"].id)
    assert milvus_entry["allowed_metrics"] == ["COSINE", "IP", "L2"]
    dv_entry = next(v for v in body["vector_databases"] if v["id"] == r["dashvector"].id)
    # DashVector 三档齐备：COSINE=cosine、IP=dotproduct（唯一稀疏检索度量）、L2=euclidean
    assert dv_entry["allowed_metrics"] == ["COSINE", "IP", "L2"]
    # DashVector 引擎适配层已实现原生混合检索（sparse_vector + dotproduct）
    assert dv_entry["hybrid_native"] is True
    assert dv_entry["hybrid_metric"] == "IP"
    # schema-free：父子分块字段可写；展示名优先管理页填写
    assert dv_entry["parent_child"] is True
    assert dv_entry["vector_db_display_name"] == "dv"
    assert milvus_entry["hybrid_native"] is True
    # 嵌入模型下发可选维度档位（单档模型为空列表）；dimension = 默认参数档位
    embed_entry = next(e for e in body["embedding_models"] if e["id"] == r["embed"].id)
    assert embed_entry["dimensions"] == []
    assert embed_entry["dimension"] == 1024
    assert body["chunk_strategies"][0] == "simple" and "record" in body["chunk_strategies"]
    assert set(body["format_groups"]) >= {"pdf", "word", "spreadsheet"}


async def test_config_options_default_dimension_prefers_model_extra(client, session):
    """多档模型：默认维度取 model_config_extra.dimensions（表单默认参数），非最大档位。"""
    r = await _seed(session)
    r["embed"].dimensions = [2048, 1536, 1024, 768]
    r["embed"].model_config_extra = {"dimensions": 1024}
    session.add(r["embed"])
    await session.flush()

    body = (await client.get("/knowledge-bases/config-options")).json()
    embed_entry = next(e for e in body["embedding_models"] if e["id"] == r["embed"].id)
    assert embed_entry["dimension"] == 1024
    assert embed_entry["dimensions"] == [2048, 1536, 1024, 768]

    # 未配置默认参数的旧数据：回落最大档位
    r["embed_alt"].dimensions = [2048, 1024]
    session.add(r["embed_alt"])
    await session.flush()
    body = (await client.get("/knowledge-bases/config-options")).json()
    alt_entry = next(e for e in body["embedding_models"] if e["id"] == r["embed_alt"].id)
    assert alt_entry["dimension"] == 2048


async def test_embedding_dimension_selectable_and_validated(client, session):
    """嵌入维度：非法档位 422 字段级错误；合法档位进入配置合同回填。"""
    r = await _seed(session)
    resp = await client.post(
        "/knowledge-bases/direct",
        json=_payload(
            r,
            model_bindings=[{"role": "embedding", "config_id": r["embed"].id, "dimension": 999}],
        ),
    )
    assert resp.status_code == 422, resp.text
    fields = {e["field"] for e in (resp.json().get("detail") or {}).get("errors", [])}
    assert "model_bindings.embedding.dimension" in fields

    kb_id = (
        await client.post(
            "/knowledge-bases/direct",
            json=_payload(
                r,
                model_bindings=[{"role": "embedding", "config_id": r["embed"].id, "dimension": 1024}],
            ),
        )
    ).json()["knowledge_base_id"]
    cfg = (await client.get(f"/knowledge-bases/{kb_id}/config")).json()
    embed_binding = next(b for b in cfg["model_bindings"] if b["role"] == "embedding")
    assert embed_binding["dimension"] == 1024


async def test_create_direct_and_get_config_roundtrip(client, session):
    r = await _seed(session)
    created = await client.post("/knowledge-bases/direct", json=_payload(r))
    assert created.status_code == 200, created.text
    kb_id = created.json()["knowledge_base_id"]
    assert created.json()["config_revision"] == 1

    got = await client.get(f"/knowledge-bases/{kb_id}/config")
    assert got.status_code == 200
    cfg = got.json()
    assert cfg["model_bindings"][0]["role"] == "embedding"
    assert cfg["index"]["vector_database_id"] == r["milvus"].id
    assert cfg["status"] == "draft"


async def test_create_direct_validation_422_field_errors(client, session):
    r = await _seed(session)
    resp = await client.post(
        "/knowledge-bases/direct",
        json=_payload(
            r,
            model_bindings=[],
            index={"vector_database_id": r["dashvector"].id, "distance_metric": "L2"},
        ),
    )
    assert resp.status_code == 422, resp.text
    body = resp.json()
    detail = body.get("detail") or {}
    fields = {e["field"] for e in detail.get("errors", [])}
    assert "model_bindings.embedding" in fields
    # L2（euclidean）已对 DashVector 合法：不再产生度量字段错误
    assert "index.distance_metric" not in fields


async def test_update_config_409_locked_after_first_save(client, session):
    """配置已保存（direct 创建即首次保存）→ 结构性变更 409 config_locked，
    与修订是否激活、是否已上传文档无关。"""
    r = await _seed(session)
    kb_id = (await client.post("/knowledge-bases/direct", json=_payload(r))).json()["knowledge_base_id"]

    resp = await client.put(
        f"/knowledge-bases/{kb_id}/config",
        json=_payload(
            r,
            model_bindings=[{"role": "embedding", "config_id": r["embed_alt"].id}],
        ),
    )
    assert resp.status_code == 409, resp.text
    detail = resp.json()["detail"]
    assert detail["config_locked"] is True
    assert "requires_index_migration" not in detail
    assert "model_bindings.embedding" in detail["changed_fields"]


async def test_index_revisions_listing(client, session):
    r = await _seed(session)
    kb_id = (await client.post("/knowledge-bases/direct", json=_payload(r))).json()["knowledge_base_id"]
    resp = await client.get(f"/knowledge-bases/{kb_id}/index-revisions")
    assert resp.status_code == 200
    body = resp.json()
    assert len(body) == 1 and body[0]["state"] == "provisioning" and body[0]["revision"] == 1


async def test_upload_document_enqueues_kb_dag(client, session, monkeypatch):
    r = await _seed(session)
    kb_id = (await client.post("/knowledge-bases/direct", json=_payload(r))).json()["knowledge_base_id"]

    enqueued: list[tuple[str, dict]] = []

    class _FakeManager:
        def submit(self, job_type, params, label="", *, enqueue_only=False):
            enqueued.append((job_type, params))
            return type("J", (), {"id": "fake"})()

    monkeypatch.setattr(
        "foundation.domains.pipeline.services.pipeline_job_manager.get_pipeline_job_manager",
        lambda: _FakeManager(),
    )

    # 懒建引擎打桩（不接真实向量库）
    class _FakeStrategy:
        def create_collection(self, data, index_type=None):
            return data

    monkeypatch.setattr(
        "foundation.domains.pipeline.services.kb_collection_provisioning_service."
        "CollectionStrategyFactory.get_strategy",
        classmethod(lambda cls, name, config: _FakeStrategy()),
    )

    resp = await client.post(
        f"/knowledge-bases/{kb_id}/documents",
        files={"file": ("PRD.txt", b"hello kb dag", "text/plain")},
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["version_no"] == 1 and body["attempt_id"] > 0
    assert body["collection"] == f"kb_{kb_id}_r1_primary"
    assert len(enqueued) == 1
    job_type, params = enqueued[0]
    assert job_type == "kb_dag"
    assert params["attempt_id"] == body["attempt_id"]
    assert params["fencing_token"] == body["fencing_token"]


async def test_update_config_structural_locked_unconditional(client, session):
    """配置保存后结构性配置永久锁定（与文档无关）；非结构性变更原地生效。"""
    r = await _seed(session)
    kb_id = (await client.post("/knowledge-bases/direct", json=_payload(r))).json()["knowledge_base_id"]

    # 结构性变更（换向量库）→ 409 锁定，无需已上传文档
    locked = await client.put(
        f"/knowledge-bases/{kb_id}/config",
        json=_payload(r, index={"vector_database_id": r["dashvector"].id, "distance_metric": "COSINE"}),
    )
    assert locked.status_code == 409, locked.text
    detail = locked.json()["detail"]
    assert detail["config_locked"] is True
    assert "index.vector_database_id" in detail["changed_fields"]

    # 非结构性变更（仅改名称，index 与当前基线一致）仍可保存
    fine = await client.put(
        f"/knowledge-bases/{kb_id}/config",
        json=_payload(r, name="改名不影响结构"),
    )
    assert fine.status_code == 200, fine.text


async def test_update_config_chunk_change_applies(client, session):
    """配置保存后分块变更不锁定：200 保存生效（仅对新上传文档生效）。"""
    r = await _seed(session)
    kb_id = (await client.post("/knowledge-bases/direct", json=_payload(r))).json()["knowledge_base_id"]

    resp = await client.put(
        f"/knowledge-bases/{kb_id}/config",
        json=_payload(r, processing={"chunk_strategy_code": "layered", "chunk_params": {}}),
    )
    assert resp.status_code == 200, resp.text

    detail = (await client.get(f"/knowledge-bases/{kb_id}/config")).json()
    assert detail["processing"]["chunk_strategy_code"] == "layered"


async def test_update_config_not_found(client, session):
    resp = await client.put("/knowledge-bases/999/config", json={"name": "x"})
    assert resp.status_code == 422  # 载荷缺必填先被 pydantic 拦截
