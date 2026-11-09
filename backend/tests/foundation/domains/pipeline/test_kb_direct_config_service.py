"""知识库直配服务测试（Weknora 直配模式 · 校验矩阵 + 结构锁定拦截）。

覆盖方案 §2/§5/§9 验收约束：资源 enabled/维度/度量收窄/能力门控/
角色与 kind 匹配/格式组解析器绑定/配置保存后结构性变更锁定。
"""

from __future__ import annotations

import pytest
from sqlalchemy import BigInteger, select
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.ext.compiler import compiles
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlmodel import SQLModel

from foundation.domains.ai_config.models.embedding_config import EmbeddingConfig
from foundation.domains.ai_config.models.file_storage import FileStorage
from foundation.domains.ai_config.models.graph_store import GraphStore
from foundation.domains.ai_config.models.llm_config import LLMConfig
from foundation.domains.ai_config.models.media_model import MediaModelConfig
from foundation.domains.ai_config.models.parsing_engine import ParsingEngine
from foundation.domains.ai_config.models.rerank_config import RerankConfig
from foundation.domains.ai_config.models.vector_database import VectorDatabase
from foundation.domains.pipeline.models.kb_config import KnowledgeBaseConfig
from foundation.domains.pipeline.models.kb_index import KnowledgeIndexRevision
from foundation.domains.pipeline.models.knowledge_base import KnowledgeBase
from foundation.domains.pipeline.models.knowledge_document import KnowledgeDocument
from foundation.domains.pipeline.schemas.req.kb_direct_config_req import (
    KBGraphConfigPayload,
    KBIndexConfigPayload,
    KBMediaConfigPayload,
    KBModelBindingPayload,
    KBParserBindingPayload,
    KBProcessingConfigPayload,
    KBDirectConfigPayload,
)
from foundation.domains.pipeline.services.kb_direct_config_service import (
    ConfigValidationError,
    IndexMigrationRequired,
    KBDirectConfigService,
)


pytestmark = pytest.mark.asyncio


@compiles(JSONB, "sqlite")
def _jsonb_sqlite(type_, compiler, **kw):
    return "JSON"


@compiles(BigInteger, "sqlite")
def _bigint_sqlite(type_, compiler, **kw):
    return "INTEGER"


@pytest.fixture()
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
                    RerankConfig.__table__,
                    VectorDatabase.__table__,
                    ParsingEngine.__table__,
                    GraphStore.__table__,
                    MediaModelConfig.__table__,
                    KnowledgeBase.__table__,
                    KnowledgeBaseConfig.__table__,
                    KnowledgeIndexRevision.__table__,
                    # save() 文档存在性锁定检查依赖
                    KnowledgeDocument.__table__,
                ],
            )
        )
    async with AsyncSession(engine, expire_on_commit=False) as sess:
        yield sess
    await engine.dispose()


async def _seed_resources(session) -> dict:
    storage = FileStorage(
        storage_type="local", storage_name="local-default", display_name="本地存储", is_builtin=True
    )
    embed = EmbeddingConfig(
        provider="Alibaba",
        provider_display_name="阿里云",
        model_name="text-embedding-v4",
        model_display_name="text-embedding-v4",
        is_local=False,
        dimensions=[2048, 1024, 768],
        model_key="Alibaba/text-embedding-v4",
        deleted_flag=False,
    )
    embed_alt = EmbeddingConfig(
        provider="BAAI",
        provider_display_name="智源",
        model_name="bge-large-zh",
        model_display_name="bge-large-zh",
        is_local=False,
        dimensions=[1024],
        model_key="BAAI/bge-large-zh",
        deleted_flag=False,
    )
    embed_disabled = EmbeddingConfig(
        provider="BAAI",
        provider_display_name="智源",
        model_name="bge-m3",
        model_display_name="bge-m3",
        is_local=False,
        dimensions=[1024],
        model_key="BAAI/bge-m3",
        is_enabled=False,
        deleted_flag=False,
    )
    llm = LLMConfig(
        provider="dashscope",
        provider_display_name="阿里云百炼",
        model_name="qwen-plus",
        model_display_name="qwen-plus",
        model_type="chat",
        auth_type="api_key",
        supports_reasoning=False,
        supports_streaming=True,
        supports_vision=False,
        supports_function=False,
        is_enabled=True,
        deleted_flag=False,
    )
    rerank = RerankConfig(
        provider="BAAI",
        provider_display_name="智源",
        model_name="bge-reranker-v2",
        model_display_name="bge-reranker-v2",
        is_local=False,
        auth_type="api_key",
        score_direction="desc",
        model_key="BAAI/bge-reranker-v2",
        deleted_flag=False,
    )
    def _vdb(provider: str, display: str, name: str, engine: str, hybrid: str) -> VectorDatabase:
        return VectorDatabase(
            provider=provider,
            provider_display_name=display,
            vector_db_name=name,
            vector_db_display_name=name,
            engine_type=engine,
            hybrid_support=hybrid,
            is_local=True,
            enable=True,
            enabled=True,
            parameters=[],
            deleted_flag=False,
        )

    milvus = _vdb("Zilliz", "Zilliz", "milvus-prod", "milvus", "native")
    dashvector = _vdb("Alibaba", "阿里云", "dashvector-prod", "dashvector", "none")
    pg_no_hybrid = _vdb("PostgreSQL", "PostgreSQL", "pg-plain", "pgvector", "none")
    es_unadapted = _vdb("Elastic", "Elastic", "es-logs", "elasticsearch", "none")
    engine_row = ParsingEngine(
        engine_type="builtin",
        engine_name="pymupdf_loader",
        display_name="PyMuPDF",
        supported_formats=["pdf"],
        is_builtin=True,
        deleted_flag=False,
    )
    graph_store = GraphStore(
        name="neo4j-prod",
        uri="bolt://localhost:7687",
        user="neo4j",
        database="neo4j",
        is_default=False,
        engine_type="neo4j",
        enabled=True,
        deleted_flag=False,
    )
    vision = MediaModelConfig(
        provider="dashscope",
        provider_display_name="阿里云百炼",
        model_name="qwen-vl-max",
        model_display_name="Qwen-VL-Max",
        model_kind="vision",
        deleted_flag=False,
    )
    asr = MediaModelConfig(
        provider="dashscope",
        provider_display_name="阿里云百炼",
        model_name="paraformer-v2",
        model_display_name="Paraformer",
        model_kind="asr",
        deleted_flag=False,
    )
    session.add_all(
        [storage, embed, embed_alt, embed_disabled, llm, rerank, milvus, dashvector, pg_no_hybrid,
         es_unadapted, engine_row, graph_store, vision, asr]
    )
    await session.flush()
    return {
        "storage": storage,
        "embed": embed,
        "embed_alt": embed_alt,
        "embed_disabled": embed_disabled,
        "llm": llm,
        "rerank": rerank,
        "milvus": milvus,
        "dashvector": dashvector,
        "pg_no_hybrid": pg_no_hybrid,
        "es_unadapted": es_unadapted,
        "engine": engine_row,
        "graph_store": graph_store,
        "vision": vision,
        "asr": asr,
    }


def _payload(r: dict, **over) -> KBDirectConfigPayload:
    base = dict(
        name="产品技术文档库",
        storage_instance_id=r["storage"].id,
        model_bindings=[KBModelBindingPayload(role="embedding", config_id=r["embed"].id)],
        parser_bindings=[],
        index=KBIndexConfigPayload(vector_database_id=r["milvus"].id),
        processing=KBProcessingConfigPayload(),
        media=KBMediaConfigPayload(),
        graph=KBGraphConfigPayload(),
    )
    base.update(over)
    return KBDirectConfigPayload(**base)


def _err_fields(exc: ConfigValidationError) -> dict[str, str]:
    return {e["field"]: e["message"] for e in exc.errors}


# ===================== 创建：校验矩阵 =====================


async def test_create_happy_path_writes_all_config_rows(session):
    r = await _seed_resources(session)
    svc = KBDirectConfigService(session)
    result = await svc.create(
        _payload(
            r,
            model_bindings=[
                KBModelBindingPayload(role="embedding", config_id=r["embed"].id),
                KBModelBindingPayload(role="reranker", config_id=r["rerank"].id),
                KBModelBindingPayload(role="summary", config_id=r["llm"].id),
            ],
            parser_bindings=[
                KBParserBindingPayload(format_group="pdf", parsing_engine_id=r["engine"].id)
            ],
            graph=KBGraphConfigPayload(
                enabled=True,
                graph_store_id=r["graph_store"].id,
                graph_extract_llm_config_id=r["llm"].id,
            ),
        )
    )
    assert result.knowledge_base_id > 0
    assert result.config_revision == 1

    kb = await session.get(KnowledgeBase, result.knowledge_base_id)
    assert kb.status == "draft"
    assert kb.storage_instance_id == r["storage"].id
    assert kb.kb_type == "rag" and kb.index_strategy == "rag_vector"

    config = await svc.get_config(result.knowledge_base_id)
    roles = {b["role"] for b in config["model_bindings"]}
    assert roles == {"embedding", "reranker", "summary"}
    assert config["graph"]["enabled"] is True
    assert config["graph"]["namespace"] == f"kb_{kb.id}"
    assert config["parser_bindings"][0]["format_group"] == "pdf"

    # 单表：全部配置收敛为 knowledge_base_configs 一行
    rows = (
        (await session.execute(
            select(KnowledgeBaseConfig).where(KnowledgeBaseConfig.knowledge_base_id == kb.id)
        ))
        .scalars().all()
    )
    assert len(rows) == 1
    row = rows[0]
    assert row.config_revision == 1
    assert row.embedding_config_id == r["embed"].id
    assert row.rerank_config_id == r["rerank"].id
    assert row.summary_llm_config_id == r["llm"].id
    assert row.model_binding_extras["embedding"] == {"required": False, "parameter_overrides": {}}
    assert row.parser_routes[0]["format_group"] == "pdf"
    assert row.parser_routes[0]["parsing_engine_id"] == r["engine"].id
    assert row.vector_database_id == r["milvus"].id
    assert row.graph_enabled is True
    assert row.graph_store_id == r["graph_store"].id
    assert row.graph_extract_llm_config_id == r["llm"].id
    assert row.graph_namespace == f"kb_{kb.id}"

    revs = (
        (await session.execute(
            select(KnowledgeIndexRevision).where(KnowledgeIndexRevision.knowledge_base_id == kb.id)
        ))
        .scalars().all()
    )
    assert len(revs) == 1 and revs[0].state == "provisioning" and revs[0].revision == 1
    assert len(revs[0].compatibility_fingerprint) == 64
    snap = revs[0].model_bindings_snapshot
    assert snap["embedding"]["config_id"] == r["embed"].id


async def test_create_requires_embedding_binding(session):
    r = await _seed_resources(session)
    svc = KBDirectConfigService(session)
    with pytest.raises(ConfigValidationError) as e:
        await svc.create(_payload(r, model_bindings=[]))
    assert "model_bindings.embedding" in _err_fields(e.value)


async def test_create_rejects_disabled_embedding(session):
    r = await _seed_resources(session)
    svc = KBDirectConfigService(session)
    with pytest.raises(ConfigValidationError) as e:
        await svc.create(
            _payload(
                r,
                model_bindings=[KBModelBindingPayload(role="embedding", config_id=r["embed_disabled"].id)],
            )
        )
    assert "model_bindings.embedding" in _err_fields(e.value)


async def test_embedding_dimension_selectable_and_validated(session):
    """嵌入维度可选：非法档位按字段拒绝；显式档位进入 extras/快照并回填合同。"""
    r = await _seed_resources(session)
    svc = KBDirectConfigService(session)

    # 非法维度（不在模型 dimensions 档位内）→ 字段级错误
    with pytest.raises(ConfigValidationError) as e:
        await svc.create(
            _payload(
                r,
                model_bindings=[
                    KBModelBindingPayload(role="embedding", config_id=r["embed"].id, dimension=999)
                ],
            )
        )
    assert "model_bindings.embedding.dimension" in _err_fields(e.value)

    # 显式维度 1024：写入 extras 并回填 GET config
    created = await svc.create(
        _payload(
            r,
            model_bindings=[
                KBModelBindingPayload(role="embedding", config_id=r["embed"].id, dimension=1024)
            ],
        )
    )
    config = await svc.get_config(created.knowledge_base_id)
    embed_binding = next(b for b in config["model_bindings"] if b["role"] == "embedding")
    assert embed_binding["dimension"] == 1024
    cfg_row = await KnowledgeBaseConfig.get_for_kb(session, created.knowledge_base_id)
    assert cfg_row.model_binding_extras["embedding"]["dimension"] == 1024

    # 修订快照记录显式维度（迁移 diff 与指纹共用）
    rev = (
        (await session.execute(
            select(KnowledgeIndexRevision).where(
                KnowledgeIndexRevision.knowledge_base_id == created.knowledge_base_id
            )
        ))
        .scalars().one()
    )
    assert rev.model_bindings_snapshot["embedding"]["dimension"] == 1024

    # 缺省维度 → 回落模型默认维度（model_config_extra.dimensions=1024，
    # 而非最大档位 2048）；快照不写 dimension 键（缺省口径）
    r["embed"].model_config_extra = {"dimensions": 1024}
    session.add(r["embed"])
    await session.flush()
    created_default = await svc.create(
        _payload(r, name="默认维度库",
                 model_bindings=[KBModelBindingPayload(role="embedding", config_id=r["embed"].id)])
    )
    rev_default = (
        (await session.execute(
            select(KnowledgeIndexRevision).where(
                KnowledgeIndexRevision.knowledge_base_id == created_default.knowledge_base_id
            )
        ))
        .scalars().one()
    )
    assert "dimension" not in (rev_default.model_bindings_snapshot["embedding"] or {})
    fingerprint_default = rev_default.compatibility_fingerprint
    # 缺省口径的指纹与显式选择默认维度一致（同一集合合同）
    created_explicit = await svc.create(
        _payload(r, name="显式默认维度库",
                 model_bindings=[KBModelBindingPayload(role="embedding", config_id=r["embed"].id, dimension=1024)])
    )
    rev_explicit = (
        (await session.execute(
            select(KnowledgeIndexRevision).where(
                KnowledgeIndexRevision.knowledge_base_id == created_explicit.knowledge_base_id
            )
        ))
        .scalars().one()
    )
    assert rev_explicit.compatibility_fingerprint == fingerprint_default


async def test_save_dimension_change_blocked_when_active(session):
    """维度是索引合同：嵌入不变仅维度变更也被拒绝原地更新。"""
    r = await _seed_resources(session)
    svc = KBDirectConfigService(session)
    created = await svc.create(
        _payload(
            r,
            model_bindings=[KBModelBindingPayload(role="embedding", config_id=r["embed"].id, dimension=2048)],
        )
    )
    kb = await session.get(KnowledgeBase, created.knowledge_base_id)
    rev = (
        (await session.execute(
            select(KnowledgeIndexRevision).where(KnowledgeIndexRevision.knowledge_base_id == kb.id)
        ))
        .scalars().one()
    )
    rev.state = "active"
    rev.activated_at = rev.created_at
    kb.active_index_revision_id = rev.id
    session.add(kb)
    await session.flush()

    with pytest.raises(IndexMigrationRequired) as e:
        await svc.save(
            created.knowledge_base_id,
            _payload(
                r,
                model_bindings=[KBModelBindingPayload(role="embedding", config_id=r["embed"].id, dimension=1024)],
            ),
        )
    assert "model_bindings.embedding.dimension" in e.value.changed_fields


async def test_create_rejects_wiki_type(session):
    r = await _seed_resources(session)
    svc = KBDirectConfigService(session)
    payload = _payload(r)
    payload.type = "wiki"
    with pytest.raises(ConfigValidationError) as e:
        await svc.create(payload)
    assert "type" in _err_fields(e.value)


async def test_create_dashvector_metric_mapping(session):
    """DashVector 三档度量齐备：IP=dotproduct（唯一稀疏检索度量）、L2=euclidean。"""
    r = await _seed_resources(session)
    svc = KBDirectConfigService(session)
    for metric in ("COSINE", "IP", "L2"):
        ok = await svc.create(
            _payload(
                r,
                name=f"dv-{metric}",
                index=KBIndexConfigPayload(vector_database_id=r["dashvector"].id, distance_metric=metric),
            )
        )
        assert ok.knowledge_base_id > 0


async def test_create_rejects_unadapted_engine(session):
    r = await _seed_resources(session)
    svc = KBDirectConfigService(session)
    with pytest.raises(ConfigValidationError) as e:
        await svc.create(_payload(r, index=KBIndexConfigPayload(vector_database_id=r["es_unadapted"].id)))
    assert "index.vector_database_id" in _err_fields(e.value)


async def test_create_hybrid_requires_native(session):
    r = await _seed_resources(session)
    svc = KBDirectConfigService(session)
    # milvus-prod 是 native → 混合检索应通过
    ok = await svc.create(
        _payload(
            r,
            index=KBIndexConfigPayload(vector_database_id=r["milvus"].id, hybrid_enabled=True),
        )
    )
    assert ok.knowledge_base_id > 0
    # DashVector 引擎适配层已实现原生混合检索（sparse_vector + dotproduct）→ 放行
    ok_dv = await svc.create(
        _payload(
            r,
            name="dashvector 混合库",
            index=KBIndexConfigPayload(vector_database_id=r["dashvector"].id, hybrid_enabled=True),
        )
    )
    assert ok_dv.knowledge_base_id > 0
    # pgvector 引擎无混合实现，实例列 hybrid_support=none → 拒绝
    with pytest.raises(ConfigValidationError) as e2:
        await svc.create(
            _payload(
                r,
                name="pg 无混合库",
                index=KBIndexConfigPayload(vector_database_id=r["pg_no_hybrid"].id, hybrid_enabled=True),
            )
        )
    assert "index.hybrid_enabled" in _err_fields(e2.value)


async def test_create_parent_child_engine_and_index_gate(session):
    r = await _seed_resources(session)
    svc = KBDirectConfigService(session)
    # dashvector schema-free（chunk_level/parent_id 自动扩展）→ 父子字段放行
    ok_dv = await svc.create(
        _payload(
            r,
            name="dashvector 父子库",
            index=KBIndexConfigPayload(
                vector_database_id=r["dashvector"].id, parent_child_enabled=True
            ),
            processing=KBProcessingConfigPayload(
                chunk_strategy_code="parent_child",
                chunk_params={"parent_chunk_size": 2048, "child_chunk_size": 640},
            ),
        )
    )
    assert ok_dv.knowledge_base_id > 0
    # milvus 支持父子字段，但索引未启用 parent_child → 策略校验拒绝
    with pytest.raises(ConfigValidationError) as e2:
        await svc.create(
            _payload(
                r,
                index=KBIndexConfigPayload(vector_database_id=r["milvus"].id, parent_child_enabled=False),
                processing=KBProcessingConfigPayload(
                    chunk_strategy_code="parent_child",
                    chunk_params={"parent_chunk_size": 2048, "child_chunk_size": 640},
                ),
            )
        )
    assert "processing.chunk_strategy_code" in _err_fields(e2.value)
    # index.parent_child_enabled=True 已开启 → 应通过
    result = await svc.create(
        _payload(
            r,
            name="milvus 父子库",
            index=KBIndexConfigPayload(vector_database_id=r["milvus"].id, parent_child_enabled=True),
            processing=KBProcessingConfigPayload(
                chunk_strategy_code="parent_child",
                chunk_params={"parent_chunk_size": 2048, "child_chunk_size": 640},
            ),
        )
    )
    assert result.knowledge_base_id > 0


async def test_create_parent_child_size_rules(session):
    r = await _seed_resources(session)
    svc = KBDirectConfigService(session)
    common = dict(
        index=KBIndexConfigPayload(vector_database_id=r["milvus"].id, parent_child_enabled=True),
    )
    with pytest.raises(ConfigValidationError) as e:
        await svc.create(
            _payload(
                r,
                processing=KBProcessingConfigPayload(
                    chunk_strategy_code="parent_child",
                    chunk_params={"parent_chunk_size": 512, "child_chunk_size": 640},
                ),
                **common,
            )
        )
    assert "processing.chunk_params.child_chunk_size" in _err_fields(e.value)
    with pytest.raises(ConfigValidationError) as e2:
        await svc.create(
            _payload(
                r,
                processing=KBProcessingConfigPayload(
                    chunk_strategy_code="parent_child",
                    chunk_params={
                        "parent_chunk_size": 512,
                        "child_chunk_size": 256,
                        "child_chunk_overlap": 512,
                    },
                ),
                **common,
            )
        )
    assert "processing.chunk_params.child_chunk_overlap" in _err_fields(e2.value)


async def test_create_parent_child_field_requires_parent_child_strategy(session):
    """反向一致性：索引启用父子分块字段而策略非 parent_child → 保存拦截。

    字段已建出而数据不产父子层级时，文档 chunk_level 为空，检索层按集合
    声明注入 chunk_level='child' 过滤会导致这些文档不可检索（静默丢失）。
    """
    r = await _seed_resources(session)
    svc = KBDirectConfigService(session)
    with pytest.raises(ConfigValidationError) as e:
        await svc.create(
            _payload(
                r,
                index=KBIndexConfigPayload(vector_database_id=r["milvus"].id, parent_child_enabled=True),
                processing=KBProcessingConfigPayload(chunk_strategy_code="simple"),
            )
        )
    assert "processing.chunk_strategy_code" in _err_fields(e.value)


async def test_create_rejects_unknown_chunk_strategy(session):
    r = await _seed_resources(session)
    svc = KBDirectConfigService(session)
    payload = _payload(r)
    payload.processing.chunk_strategy_code = "auto"
    with pytest.raises(Exception):
        await svc.create(payload)


async def test_create_duplicate_role_rejected(session):
    r = await _seed_resources(session)
    svc = KBDirectConfigService(session)
    with pytest.raises(ConfigValidationError) as e:
        await svc.create(
            _payload(
                r,
                model_bindings=[
                    KBModelBindingPayload(role="embedding", config_id=r["embed"].id),
                    KBModelBindingPayload(role="embedding", config_id=r["embed"].id),
                ],
            )
        )
    assert "model_bindings.embedding" in _err_fields(e.value)


async def test_create_duplicate_name_rejected(session):
    r = await _seed_resources(session)
    svc = KBDirectConfigService(session)
    await svc.create(_payload(r))
    with pytest.raises(ConfigValidationError) as e:
        await svc.create(_payload(r))
    assert "name" in _err_fields(e.value)


async def test_create_parser_binding_rules(session):
    r = await _seed_resources(session)
    svc = KBDirectConfigService(session)
    with pytest.raises(ConfigValidationError) as e:
        await svc.create(
            _payload(
                r,
                parser_bindings=[
                    KBParserBindingPayload(format_group="pdf", parsing_engine_id=99999)
                ],
            )
        )
    assert "parser_bindings.pdf" in _err_fields(e.value)
    with pytest.raises(ConfigValidationError) as e2:
        await svc.create(
            _payload(
                r,
                parser_bindings=[
                    KBParserBindingPayload(
                        format_group="pdf",
                        parsing_engine_id=r["engine"].id,
                        fallback_engine_id=r["engine"].id,
                    )
                ],
            )
        )
    assert "parser_bindings.pdf" in _err_fields(e2.value)


async def test_create_media_kind_mismatch_rejected(session):
    r = await _seed_resources(session)
    svc = KBDirectConfigService(session)
    with pytest.raises(ConfigValidationError) as e:
        await svc.create(
            _payload(
                r,
                media=KBMediaConfigPayload(image_enabled=True, vision_model_id=r["asr"].id),
            )
        )
    assert "media.vision_model_id" in _err_fields(e.value)
    with pytest.raises(ConfigValidationError) as e2:
        await svc.create(
            _payload(
                r,
                media=KBMediaConfigPayload(audio_enabled=True, asr_model_id=None),
            )
        )
    assert "media.asr_model_id" in _err_fields(e2.value)


async def test_create_graph_binding_rules(session):
    r = await _seed_resources(session)
    svc = KBDirectConfigService(session)
    with pytest.raises(ConfigValidationError) as e:
        await svc.create(_payload(r, graph=KBGraphConfigPayload(enabled=True)))
    fields = _err_fields(e.value)
    assert "graph.graph_store_id" in fields and "graph.graph_extract_llm_config_id" in fields


async def test_create_missing_storage_rejected(session):
    r = await _seed_resources(session)
    svc = KBDirectConfigService(session)
    with pytest.raises(ConfigValidationError) as e:
        await svc.create(_payload(r, storage_instance_id=424242))
    assert "storage_instance_id" in _err_fields(e.value)


# ===================== 保存：迁移拦截 =====================


async def test_save_non_structural_change_applies(session):
    r = await _seed_resources(session)
    svc = KBDirectConfigService(session)
    created = await svc.create(_payload(r))
    # 无 active 修订 → 直接生效
    result = await svc.save(
        created.knowledge_base_id,
        _payload(r, description="改描述", name="产品技术文档库"),
    )
    assert result.config_revision == 2
    # 单表行的 config_revision 同步递增
    cfg = await KnowledgeBaseConfig.get_for_kb(session, created.knowledge_base_id)
    assert cfg.config_revision == 2


async def test_save_structural_change_blocked_when_active(session):
    r = await _seed_resources(session)
    svc = KBDirectConfigService(session)
    created = await svc.create(_payload(r))
    kb = (await session.get(KnowledgeBase, created.knowledge_base_id))
    # 模拟修订激活（Wave C 构建链路负责真实激活）
    rev = (
        (await session.execute(
            select(KnowledgeIndexRevision).where(KnowledgeIndexRevision.knowledge_base_id == kb.id)
        ))
        .scalars().one()
    )
    rev.state = "active"
    rev.activated_at = rev.created_at
    kb.active_index_revision_id = rev.id
    session.add(kb)
    await session.flush()

    # 换嵌入模型 → 结构性变更 → 拒绝
    with pytest.raises(IndexMigrationRequired) as e:
        await svc.save(
            created.knowledge_base_id,
            _payload(
                r,
                model_bindings=[
                    KBModelBindingPayload(role="embedding", config_id=r["embed_alt"].id)
                ],
            ),
        )
    assert "model_bindings.embedding" in e.value.changed_fields

    # 改 chunk 参数 → 不属索引合同 → 放行（仅对新上传文档生效）
    ok_chunk = await svc.save(
        created.knowledge_base_id,
        _payload(
            r,
            processing=KBProcessingConfigPayload(
                chunk_strategy_code="simple", chunk_params={"chunk_size": 512}
            ),
        )
    )
    assert ok_chunk.config_revision >= 2

    # 非结构性（描述/图谱关）→ 放行
    ok = await svc.save(
        created.knowledge_base_id,
        _payload(
            r,
            description="非结构性编辑",
            graph=KBGraphConfigPayload(enabled=True, graph_store_id=r["graph_store"].id,
                                       graph_extract_llm_config_id=r["llm"].id),
        ),
    )
    assert ok.config_revision >= 2


async def test_structural_change_blocked_after_first_save(session):
    """配置首次保存后结构性配置即冻结（与是否已上传文档无关）：
    provisioning 修订不再跟随配置刷新，变更只能删除知识库后重建。
    分块不属索引合同：修改放行，仅对新上传文档生效。"""
    r = await _seed_resources(session)
    svc = KBDirectConfigService(session)
    created = await svc.create(_payload(r))
    kb_id = created.knowledge_base_id

    # 结构性变更（换嵌入模型）→ 直接拒绝；无文档同样锁定
    with pytest.raises(IndexMigrationRequired) as e:
        await svc.save(
            kb_id,
            _payload(
                r,
                model_bindings=[
                    KBModelBindingPayload(role="embedding", config_id=r["embed_alt"].id)
                ],
            ),
        )
    assert e.value.locked is True
    assert "model_bindings.embedding" in e.value.changed_fields

    # 分块变更放行，且不新建修订（索引合同保持 r1 冻结、快照不变）
    await svc.save(kb_id, _payload(r, processing=KBProcessingConfigPayload(chunk_params={"chunk_size": 600})))
    revs = (
        (await session.execute(
            select(KnowledgeIndexRevision).where(KnowledgeIndexRevision.knowledge_base_id == kb_id)
        ))
        .scalars().all()
    )
    assert len(revs) == 1
    assert revs[0].revision == 1
    assert revs[0].processing_config_snapshot["chunk_params"].get("chunk_size") != 600
