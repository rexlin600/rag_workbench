-- =============================================================================
-- 001_create_schemas_and_roles.sql
-- 创建 PostgreSQL Schema 与访问角色
--
-- 执行时机：Phase 1 开始前，先于 002_move_tables_to_schemas.sql
-- 执行方式：psql -d rag_workbench -f 001_create_schemas_and_roles.sql
-- 幂等：是（IF NOT EXISTS / DO $$ 保护）
-- =============================================================================

-- -----------------------------------------------------------------------------
-- 1. 创建三个 Schema
-- -----------------------------------------------------------------------------
--   lo  ← lite_original / 认证层，所有包共用（users）
--   dh  ← lite_data_hub / 数据管线（loaders / chunks / embedding / vectorstore）
--   gr  ← lite_graph_rag / RAG 业务（chat / memory / eval / config）
-- -----------------------------------------------------------------------------

CREATE SCHEMA IF NOT EXISTS lo;
CREATE SCHEMA IF NOT EXISTS dh;
CREATE SCHEMA IF NOT EXISTS gr;

COMMENT ON SCHEMA lo IS 'lite_original: shared/auth layer (users)';
COMMENT ON SCHEMA dh IS 'lite_data_hub: data pipeline (loaders, chunks, embedding, vectorstore, collections)';
COMMENT ON SCHEMA gr IS 'lite_graph_rag: RAG business (chat, memory, evaluation, QA config)';

-- -----------------------------------------------------------------------------
-- 2. 创建数据库角色（每个包独立角色，最小权限原则）
-- -----------------------------------------------------------------------------

DO $$
BEGIN
    -- lo_role: 管理 lo schema（认证服务）
    IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'lo_role') THEN
        CREATE ROLE lo_role;
        COMMENT ON ROLE lo_role IS 'lite_original auth service role';
    END IF;

    -- dh_role: 管理 dh schema，只读 lo schema
    IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'dh_role') THEN
        CREATE ROLE dh_role;
        COMMENT ON ROLE dh_role IS 'lite_data_hub data pipeline role';
    END IF;

    -- gr_role: 管理 gr schema，只读 lo / dh schema
    IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'gr_role') THEN
        CREATE ROLE gr_role;
        COMMENT ON ROLE gr_role IS 'lite_graph_rag RAG business role';
    END IF;
END $$;

-- -----------------------------------------------------------------------------
-- 3. Schema 使用权限
-- -----------------------------------------------------------------------------

-- lo schema：三个角色均可 USAGE（lo.users 被所有包引用）
GRANT USAGE ON SCHEMA lo TO lo_role, dh_role, gr_role;

-- dh schema：仅 dh_role 完整访问；gr_role 只读（collection_metadata / embedding_models）
GRANT USAGE ON SCHEMA dh TO dh_role, gr_role;

-- gr schema：仅 gr_role 完整访问
GRANT USAGE ON SCHEMA gr TO gr_role;

-- -----------------------------------------------------------------------------
-- 4. 表级权限（当前 schema 内已有表）
-- -----------------------------------------------------------------------------

-- lo_role：lo schema 完整读写
GRANT ALL ON ALL TABLES    IN SCHEMA lo TO lo_role;
GRANT ALL ON ALL SEQUENCES IN SCHEMA lo TO lo_role;

-- dh_role：dh 完整读写 + lo 只读
GRANT ALL ON ALL TABLES    IN SCHEMA dh TO dh_role;
GRANT ALL ON ALL SEQUENCES IN SCHEMA dh TO dh_role;
GRANT SELECT ON ALL TABLES IN SCHEMA lo TO dh_role;

-- gr_role：gr 完整读写 + lo 只读 + dh 只读
GRANT ALL ON ALL TABLES    IN SCHEMA gr TO gr_role;
GRANT ALL ON ALL SEQUENCES IN SCHEMA gr TO gr_role;
GRANT SELECT ON ALL TABLES IN SCHEMA lo TO gr_role;
GRANT SELECT ON ALL TABLES IN SCHEMA dh TO gr_role;

-- -----------------------------------------------------------------------------
-- 5. 未来新建表的默认权限（确保后续 migration 添加的表自动继承权限）
-- -----------------------------------------------------------------------------

ALTER DEFAULT PRIVILEGES IN SCHEMA lo
    GRANT ALL ON TABLES    TO lo_role;
ALTER DEFAULT PRIVILEGES IN SCHEMA lo
    GRANT ALL ON SEQUENCES TO lo_role;
ALTER DEFAULT PRIVILEGES IN SCHEMA lo
    GRANT SELECT ON TABLES TO dh_role, gr_role;

ALTER DEFAULT PRIVILEGES IN SCHEMA dh
    GRANT ALL ON TABLES    TO dh_role;
ALTER DEFAULT PRIVILEGES IN SCHEMA dh
    GRANT ALL ON SEQUENCES TO dh_role;
ALTER DEFAULT PRIVILEGES IN SCHEMA dh
    GRANT SELECT ON TABLES TO gr_role;

ALTER DEFAULT PRIVILEGES IN SCHEMA gr
    GRANT ALL ON TABLES    TO gr_role;
ALTER DEFAULT PRIVILEGES IN SCHEMA gr
    GRANT ALL ON SEQUENCES TO gr_role;

-- -----------------------------------------------------------------------------
-- 验证
-- -----------------------------------------------------------------------------
-- SELECT schema_name, schema_owner FROM information_schema.schemata
-- WHERE schema_name IN ('lo', 'dh', 'gr');
--
-- SELECT rolname FROM pg_roles WHERE rolname IN ('lo_role', 'dh_role', 'gr_role');
