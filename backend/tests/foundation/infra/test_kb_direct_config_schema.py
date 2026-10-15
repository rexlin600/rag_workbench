"""知识库直配模式迁移行为测试（方案 §10 DDL 落地核对）。

真实 PostgreSQL 的幂等迁移由 scripts/backup.sh 实库验证（本机
rag-postgres 双轮 init_db 零告警 + 20 新表/6 索引/2 约束/存量回填核对）；
此处用 sqlite 全链路覆盖声明式元数据建表与关键约束语义。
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
    "knowledge_processing_presets",
    "knowledge_base_model_bindings",
    "knowledge_base_parser_bindings",
    "knowledge_base_processing_configs",
    "knowledge_base_media_configs",
    "knowledge_base_index_configs",
    "knowledge_base_graph_configs",
    "knowledge_index_revisions",
    "knowledge_documents",
    "document_versions",
    "document_storage_objects",
    "document_index_states",
    "document_processing_attempts",
    "document_processing_stage_runs",
    "document_processing_artifacts",
    "knowledge_graph_builds",
    "knowledge_graph_build_documents",
    "knowledge_storage_migrations",
    "knowledge_background_tasks",
)


async def test_all_target_tables_created(sqlite_engine):
    async with sqlite_engine.connect() as conn:
        rows = await conn.execute(text("SELECT name FROM sqlite_master WHERE type='table'"))
        tables = {r[0] for r in rows}
    missing = [t for t in NEW_TABLES if t not in tables]
    assert not missing, f"缺表: {missing}"


async def test_model_role_target_mismatch_rejected(sqlite_engine):
    """role 与 model kind 不匹配必须被 DB 约束拒绝（方案 §9）。"""
    from foundation.domains.pipeline.models.kb_config import KnowledgeBaseModelBinding

    async with sqlite_engine.begin() as conn:
        await conn.execute(text(
            "INSERT INTO knowledge_bases (id, name, settings, deleted_flag) VALUES (1, 'kb', '{}', 0)"
        ))
        await conn.execute(text(
            "INSERT INTO ai_llm_configs (id, provider, provider_display_name, model_name,"
            " model_display_name, model_type, auth_type, supports_reasoning, supports_streaming,"
            " supports_vision, supports_function, is_enabled, deleted_flag)"
            " VALUES (1, 'p', 'P', 'm', 'M', 'chat', 'api_key', 0, 0, 0, 0, 1, 0)"
        ))
        # summary 角色绑定 embedding 配置列 → 违反 ck_kb_model_role_target
        with pytest.raises(Exception, match="ck_kb_model_role_target|CHECK"):
            await conn.execute(text(
                "INSERT INTO knowledge_base_model_bindings "
                "(knowledge_base_id, role, embedding_config_id, resource_revision) "
                "VALUES (1, 'summary', 1, 1)"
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


async def test_storage_object_unique_location(sqlite_engine):
    """同实例同 object_key 唯一（迁移双副本按 key 区分）。"""
    async with sqlite_engine.begin() as conn:
        await conn.execute(text(
            "INSERT INTO ai_file_storages (id, storage_type, storage_name, deleted_flag)"
            " VALUES (1, 'local', 'local-default', 0)"
        ))
        await conn.execute(text(
            "INSERT INTO knowledge_bases (id, name, settings, deleted_flag) VALUES (1, 'kb', '{}', 0)"
        ))
        await conn.execute(text(
            "INSERT INTO knowledge_documents (id, knowledge_base_id, title, deleted_flag)"
            " VALUES (1, 1, 'doc', 0)"
        ))
        await conn.execute(text(
            "INSERT INTO document_versions (id, document_id, version_no, content_hash, mime_type, bytes)"
            " VALUES (1, 1, 1, 'h', 'application/pdf', 10)"
        ))
        await conn.execute(text(
            "INSERT INTO document_storage_objects (document_version_id, storage_instance_id, object_role,"
            " object_key, checksum, bytes) VALUES (1, 1, 'source', 'kb/1', 'c', 10)"
        ))
        with pytest.raises(Exception, match="uq_storage_object_location|UNIQUE"):
            await conn.execute(text(
                "INSERT INTO document_storage_objects (document_version_id, storage_instance_id, object_role,"
                " object_key, checksum, bytes) VALUES (1, 1, 'artifact', 'kb/1', 'c2', 10)"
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
