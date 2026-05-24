-- =============================================================================
-- migrate.sql
-- RAG Workbench — Schema 隔离基础设施准备
--
-- 作用：创建 schema / 角色 / 权限，不触碰任何现有表。
-- 幂等：是（IF NOT EXISTS / DO $$ 保护，可重复执行）。
--
-- 执行方式：psql -d rag_workbench -f docs/sql/migrate.sql
-- 回滚方式：psql -d rag_workbench -f docs/sql/migrate_down.sql
--
-- ⚠️  表迁移（ALTER TABLE ... SET SCHEMA）和 FK 删除必须与以下代码变更同步执行，
--    不在本文件内：
--      1. 为 19 个 SQLModel 模型添加 __table_args__ = {"schema": "lo|dh|gr"}
--      2. 更新 core/database.py 连接配置加入 search_path = lo,dh,gr,public
--    上述代码就绪后，在同一次部署窗口内执行表迁移，见迁移计划 3.4 节。
-- =============================================================================

BEGIN;

-- =============================================================================
-- 1. 创建 Schema
--    lo  ← lite_original / 认证层（users）
--    dh  ← lite_data_hub / 数据管线
--    gr  ← lite_graph_rag / RAG 业务
-- =============================================================================

CREATE SCHEMA IF NOT EXISTS lo;
CREATE SCHEMA IF NOT EXISTS dh;
CREATE SCHEMA IF NOT EXISTS gr;

COMMENT ON SCHEMA lo IS 'lite_original: shared/auth layer (users)';
COMMENT ON SCHEMA dh IS 'lite_data_hub: data pipeline (loaders, chunks, embedding, vectorstore, collections)';
COMMENT ON SCHEMA gr IS 'lite_graph_rag: RAG business (chat, memory, evaluation, QA config)';

-- =============================================================================
-- 2. 创建访问角色（幂等）
-- =============================================================================

DO $$
BEGIN
    IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'lo_role') THEN
        CREATE ROLE lo_role;
        COMMENT ON ROLE lo_role IS 'lite_original auth service role';
    END IF;
    IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'dh_role') THEN
        CREATE ROLE dh_role;
        COMMENT ON ROLE dh_role IS 'lite_data_hub data pipeline role';
    END IF;
    IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'gr_role') THEN
        CREATE ROLE gr_role;
        COMMENT ON ROLE gr_role IS 'lite_graph_rag RAG business role';
    END IF;
END $$;

-- =============================================================================
-- 3. Schema 使用权限
-- =============================================================================

GRANT USAGE ON SCHEMA lo TO lo_role, dh_role, gr_role;
GRANT USAGE ON SCHEMA dh TO dh_role, gr_role;
GRANT USAGE ON SCHEMA gr TO gr_role;

-- =============================================================================
-- 4. 未来新建表的默认权限（后续 migration 添加的表自动继承）
-- =============================================================================

ALTER DEFAULT PRIVILEGES IN SCHEMA lo GRANT ALL    ON TABLES    TO lo_role;
ALTER DEFAULT PRIVILEGES IN SCHEMA lo GRANT ALL    ON SEQUENCES TO lo_role;
ALTER DEFAULT PRIVILEGES IN SCHEMA lo GRANT SELECT ON TABLES    TO dh_role, gr_role;

ALTER DEFAULT PRIVILEGES IN SCHEMA dh GRANT ALL    ON TABLES    TO dh_role;
ALTER DEFAULT PRIVILEGES IN SCHEMA dh GRANT ALL    ON SEQUENCES TO dh_role;
ALTER DEFAULT PRIVILEGES IN SCHEMA dh GRANT SELECT ON TABLES    TO gr_role;

ALTER DEFAULT PRIVILEGES IN SCHEMA gr GRANT ALL    ON TABLES    TO gr_role;
ALTER DEFAULT PRIVILEGES IN SCHEMA gr GRANT ALL    ON SEQUENCES TO gr_role;

COMMIT;

-- =============================================================================
-- 执行后验证（可选）
-- =============================================================================
-- SELECT schema_name FROM information_schema.schemata
-- WHERE schema_name IN ('lo', 'dh', 'gr');
--
-- SELECT rolname FROM pg_roles
-- WHERE rolname IN ('lo_role', 'dh_role', 'gr_role');
