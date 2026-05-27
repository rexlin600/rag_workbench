-- =============================================================================
-- migrate_down.sql
-- RAG Workbench — Schema 隔离基础设施回滚
--
-- 前置条件：已回滚应用层变更（若表已迁移，须先将表移回 public）
-- 执行方式：psql -d rag_workbench -f docs/sql/migrate_down.sql
--
-- ⚠️  若已执行过表迁移（ALTER TABLE ... SET SCHEMA），须先手动将表移回 public：
--    ALTER TABLE lite_core.users           SET SCHEMA public;
--    ALTER TABLE lite_knowledge.document_loaders SET SCHEMA public;
--    ALTER TABLE lite_model.llm_config     SET SCHEMA public;
--    ... （完整列表见迁移计划 3.2 节映射清单）
--    完成后再执行本文件。
-- =============================================================================

BEGIN;

-- 删除 schema（仅在 schema 为空时成功；若仍有表则加 CASCADE）
DROP SCHEMA IF EXISTS lite_core;
DROP SCHEMA IF EXISTS lite_knowledge;
DROP SCHEMA IF EXISTS lite_model;

-- 删除角色（仅在角色无依赖对象时成功）
DO $$
BEGIN
    IF EXISTS (SELECT FROM pg_roles WHERE rolname = 'lite_core_role') THEN
        DROP ROLE lite_core_role;
    END IF;
    IF EXISTS (SELECT FROM pg_roles WHERE rolname = 'lite_knowledge_role') THEN
        DROP ROLE lite_knowledge_role;
    END IF;
    IF EXISTS (SELECT FROM pg_roles WHERE rolname = 'lite_model_role') THEN
        DROP ROLE lite_model_role;
    END IF;
END $$;

COMMIT;
