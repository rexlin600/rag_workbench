"""知识库直配模式迁移行为测试（方案 §10 DDL 落地核对 · 直配配置单表化后）。

真实 PostgreSQL 的幂等迁移由 scripts/backup.sh 实库验证（本机
rag-postgres 双轮 init_db 零告警 + 存量回填核对）；此处用 sqlite
全链路覆盖声明式元数据建表与关键约束语义——直配六表 + 预设已收敛为
``knowledge_base_configs`` 单表，旧表不得再出现在元数据中。
"""

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine
from sqlmodel import SQLModel

import foundation.domains.ai_config.models  # noqa: F401 — 注册全部 ai_* 模型
import foundation.domains.pipeline.models  # noqa: F401 — 注册全部 knowledge_*/document_* 模型


@pytest.fixture
async def sqlite_engine():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(SQLModel.metadata.create_all)
    yield engine
    await engine.dispose()


NEW_TABLES = (
    "ai_media_model_configs",
    "knowledge_base_configs",
    "knowledge_index_revisions",
    "knowledge_documents",
    "document_versions",
    "document_processing_attempts",
    "knowledge_operations",
)

#: 数据模型精简后退出 schema 的直配旧表（六表 + 预设）
REMOVED_TABLES = (
    "knowledge_processing_presets",
    "knowledge_base_model_bindings",
    "knowledge_base_parser_bindings",
    "knowledge_base_processing_configs",
    "knowledge_base_media_configs",
    "knowledge_base_index_configs",
    "knowledge_base_graph_configs",
)


async def test_all_target_tables_created(sqlite_engine):
    async with sqlite_engine.connect() as conn:
        rows = await conn.execute(text("SELECT name FROM sqlite_master WHERE type='table'"))
        tables = {r[0] for r in rows}
    missing = [t for t in NEW_TABLES if t not in tables]
    assert not missing, f"缺表: {missing}"


async def test_old_direct_config_tables_removed(sqlite_engine):
    """直配旧六表 + 预设不得再出现在元数据中（收敛为单表）。"""
    async with sqlite_engine.connect() as conn:
        rows = await conn.execute(text("SELECT name FROM sqlite_master WHERE type='table'"))
        tables = {r[0] for r in rows}
    leftover = [t for t in REMOVED_TABLES if t in tables]
    assert not leftover, f"旧表仍在元数据中: {leftover}"


async def test_kb_config_graph_binding_constraint(sqlite_engine):
    """graph_enabled 必须同时绑定图库与抽取 LLM（ck_kb_config_graph_binding）。"""
    async with sqlite_engine.begin() as conn:
        await conn.execute(text(
            "INSERT INTO knowledge_bases (id, name, settings, deleted_flag) VALUES (1, 'kb', '{}', 0)"
        ))
        with pytest.raises(Exception, match="ck_kb_config_graph_binding|CHECK"):
            await conn.execute(text(
                "INSERT INTO knowledge_base_configs (knowledge_base_id, embedding_config_id,"
                " vector_database_id, graph_enabled) VALUES (1, 1, 1, 1)"
            ))


async def test_kb_config_graph_namespace_unique(sqlite_engine):
    """图谱命名空间全局唯一（uq_kb_config_graph_namespace）。"""
    async with sqlite_engine.begin() as conn:
        await conn.execute(text(
            "INSERT INTO knowledge_bases (id, name, settings, deleted_flag) VALUES (1, 'kb', '{}', 0)"
        ))
        await conn.execute(text(
            "INSERT INTO knowledge_bases (id, name, settings, deleted_flag) VALUES (2, 'kb2', '{}', 0)"
        ))
        await conn.execute(text(
            "INSERT INTO knowledge_base_configs (knowledge_base_id, embedding_config_id,"
            " vector_database_id, graph_namespace) VALUES (1, 1, 1, 'kb_1')"
        ))
        with pytest.raises(Exception, match="uq_kb_config_graph_namespace|UNIQUE"):
            await conn.execute(text(
                "INSERT INTO knowledge_base_configs (knowledge_base_id, embedding_config_id,"
                " vector_database_id, graph_namespace) VALUES (2, 2, 2, 'kb_1')"
            ))


async def test_one_active_index_revision_per_kb(sqlite_engine):
    """同 KB 两个 active revision 必须被部分唯一索引拒绝。"""
    async with sqlite_engine.begin() as conn:
        await conn.execute(text(
            "INSERT INTO knowledge_bases (id, name, settings, deleted_flag) VALUES (1, 'kb', '{}', 0)"
        ))
        await conn.execute(text(
            "INSERT INTO knowledge_index_revisions (knowledge_base_id, revision, state, config_revision,"
            " model_bindings_snapshot, processing_config_snapshot, index_config_snapshot,"
            " compatibility_fingerprint) VALUES (1, 1, 'active', 1, '{}', '{}', '{}', 'a')"
        ))
        with pytest.raises(Exception, match="ux_kb_one_active_index_revision|UNIQUE"):
            await conn.execute(text(
                "INSERT INTO knowledge_index_revisions (knowledge_base_id, revision, state, config_revision,"
                " model_bindings_snapshot, processing_config_snapshot, index_config_snapshot,"
                " compatibility_fingerprint) VALUES (1, 2, 'active', 1, '{}', '{}', '{}', 'b')"
            ))


async def test_media_kind_check_constraint(sqlite_engine):
    async with sqlite_engine.begin() as conn:
        with pytest.raises(Exception, match="ck_ai_media_model_kind|CHECK"):
            await conn.execute(text(
                "INSERT INTO ai_media_model_configs (provider, provider_display_name, model_name,"
                " model_display_name, model_kind, is_enabled, config_revision, deleted_flag)"
                " VALUES ('p', 'P', 'm', 'M', 'tts', 1, 1, 0)"
            ))


async def test_kb_config_chunk_strategy_check_constraint(sqlite_engine):
    """未注册的切块策略必须被 CHECK 约束拒绝（ck_kb_config_chunk_strategy）。"""
    async with sqlite_engine.begin() as conn:
        await conn.execute(text(
            "INSERT INTO knowledge_bases (id, name, settings, deleted_flag) VALUES (1, 'kb', '{}', 0)"
        ))
        with pytest.raises(Exception, match="ck_kb_config_chunk_strategy|CHECK"):
            await conn.execute(text(
                "INSERT INTO knowledge_base_configs (knowledge_base_id, embedding_config_id,"
                " vector_database_id, chunk_strategy_code) VALUES (1, 1, 1, 'auto')"
            ))


async def test_new_kb_columns_defaults(sqlite_engine):
    async with sqlite_engine.connect() as conn:
        row = (
            await conn.execute(text(
                "INSERT INTO knowledge_bases (name, settings, deleted_flag) VALUES ('kb2', '{}', 0)"
                " RETURNING tenant_id, type, index_strategy, config_revision, status"
            ))
        ).fetchone()
    assert row == (0, "rag", "rag_vector", 1, "ready")
