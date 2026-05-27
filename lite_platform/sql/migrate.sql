-- =============================================================================
-- migrate.sql
-- RAG Workbench — Schema 隔离基础设施准备
--
-- 作用：创建 schema / 角色 / 权限，不触碰任何现有表。
-- 幂等：是（IF NOT EXISTS / DO $$ 保护，可重复执行）。
--
-- Schema 命名与包对应：
--   lite_core      ← 认证 + RAG 业务层（users / chat / prompt / qa_config）
--   lite_knowledge ← lite_knowledge_layer（document loaders / chunking / vector）
--   lite_model     ← lite_model_layer（LLM / embedding / rerank configs）
--
-- 执行方式：psql -d rag_workbench -f docs/sql/migrate.sql
-- 回滚方式：psql -d rag_workbench -f docs/sql/migrate_down.sql
--
-- ⚠️  表迁移（ALTER TABLE ... SET SCHEMA）和 FK 删除必须与以下代码变更同步执行，
--    不在本文件内：
--      1. 为 SQLModel 模型添加 __table_args__ = {"schema": "lite_core|lite_knowledge|lite_model"}
--      2. 更新 core/database.py 连接配置加入 search_path = lite_core,lite_knowledge,lite_model,public
--    上述代码就绪后，在同一次部署窗口内执行表迁移，见迁移计划 3.4 节。
-- =============================================================================

BEGIN;

-- =============================================================================
-- 1. 创建 Schema
--    lite_core      ← 认证 + RAG 业务层
--    lite_knowledge ← lite_knowledge_layer（数据管线）
--    lite_model     ← lite_model_layer（模型配置）
-- =============================================================================

CREATE SCHEMA IF NOT EXISTS lite_core;
CREATE SCHEMA IF NOT EXISTS lite_knowledge;
CREATE SCHEMA IF NOT EXISTS lite_model;

COMMENT ON SCHEMA lite_core      IS 'shared auth + RAG business layer: users, chat_sessions, messages, prompt_template, qa_config_defaults';
COMMENT ON SCHEMA lite_knowledge IS 'lite_knowledge_layer: data pipeline (document_loaders, chunking_strategies, collection_metadata, vector_database)';
COMMENT ON SCHEMA lite_model     IS 'lite_model_layer: model configs (llm_config, embedding_models, rerank_config)';

-- =============================================================================
-- 2. 创建访问角色（幂等）
-- =============================================================================

DO $$
BEGIN
    IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'lite_core_role') THEN
        CREATE ROLE lite_core_role;
        COMMENT ON ROLE lite_core_role IS 'lite_core auth + RAG business service role';
    END IF;
    IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'lite_knowledge_role') THEN
        CREATE ROLE lite_knowledge_role;
        COMMENT ON ROLE lite_knowledge_role IS 'lite_knowledge_layer data pipeline role';
    END IF;
    IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'lite_model_role') THEN
        CREATE ROLE lite_model_role;
        COMMENT ON ROLE lite_model_role IS 'lite_model_layer model config role';
    END IF;
END $$;

-- =============================================================================
-- 3. Schema 使用权限
--    依赖方向：lite_core → lite_knowledge → lite_model（单向，无反向导入）
-- =============================================================================

-- lite_model 被所有层可见
GRANT USAGE ON SCHEMA lite_model     TO lite_model_role, lite_knowledge_role, lite_core_role;
-- lite_knowledge 被知识层和核心层可见
GRANT USAGE ON SCHEMA lite_knowledge TO lite_knowledge_role, lite_core_role;
-- lite_core 仅自身可见
GRANT USAGE ON SCHEMA lite_core      TO lite_core_role;

-- =============================================================================
-- 4. 未来新建表的默认权限（后续 migration 添加的表自动继承）
-- =============================================================================

ALTER DEFAULT PRIVILEGES IN SCHEMA lite_model
    GRANT ALL    ON TABLES    TO lite_model_role;
ALTER DEFAULT PRIVILEGES IN SCHEMA lite_model
    GRANT ALL    ON SEQUENCES TO lite_model_role;
ALTER DEFAULT PRIVILEGES IN SCHEMA lite_model
    GRANT SELECT ON TABLES    TO lite_knowledge_role, lite_core_role;

ALTER DEFAULT PRIVILEGES IN SCHEMA lite_knowledge
    GRANT ALL    ON TABLES    TO lite_knowledge_role;
ALTER DEFAULT PRIVILEGES IN SCHEMA lite_knowledge
    GRANT ALL    ON SEQUENCES TO lite_knowledge_role;
ALTER DEFAULT PRIVILEGES IN SCHEMA lite_knowledge
    GRANT SELECT ON TABLES    TO lite_core_role;

ALTER DEFAULT PRIVILEGES IN SCHEMA lite_core
    GRANT ALL    ON TABLES    TO lite_core_role;
ALTER DEFAULT PRIVILEGES IN SCHEMA lite_core
    GRANT ALL    ON SEQUENCES TO lite_core_role;

COMMIT;

-- =============================================================================
-- 执行后验证（可选）
-- =============================================================================
-- SELECT schema_name FROM information_schema.schemata
-- WHERE schema_name IN ('lite_core', 'lite_knowledge', 'lite_model');
--
-- SELECT rolname FROM pg_roles
-- WHERE rolname IN ('lite_core_role', 'lite_knowledge_role', 'lite_model_role');
