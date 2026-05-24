-- =============================================================================
-- migrate_down.sql
-- RAG Workbench — Schema 隔离迁移回滚
--
-- 前置条件：
--   1. 已回滚应用层变更（移除所有模型的 __table_args__，还原 search_path）
--   2. migrate.sql 已执行
-- 执行方式：psql -d rag_workbench -f docs/sql/migrate_down.sql
-- =============================================================================

BEGIN;

-- 将所有表移回 public schema
ALTER TABLE lo.users                    SET SCHEMA public;

ALTER TABLE dh.document_loaders         SET SCHEMA public;
ALTER TABLE dh.chunking_strategies      SET SCHEMA public;
ALTER TABLE dh.embedding_models         SET SCHEMA public;
ALTER TABLE dh.vector_database          SET SCHEMA public;
ALTER TABLE dh.collection_metadata      SET SCHEMA public;

ALTER TABLE gr.llm_config               SET SCHEMA public;
ALTER TABLE gr.rerank_config            SET SCHEMA public;
ALTER TABLE gr.prompt_template          SET SCHEMA public;
ALTER TABLE gr.qa_config_defaults       SET SCHEMA public;
ALTER TABLE gr.chat_sessions            SET SCHEMA public;
ALTER TABLE gr.messages                 SET SCHEMA public;
ALTER TABLE gr.message_retrieval_details SET SCHEMA public;
ALTER TABLE gr.eval_sets                SET SCHEMA public;
ALTER TABLE gr.eval_questions           SET SCHEMA public;
ALTER TABLE gr.evaluation_tasks         SET SCHEMA public;
ALTER TABLE gr.evaluation_runs          SET SCHEMA public;
ALTER TABLE gr.evaluation_results       SET SCHEMA public;
ALTER TABLE gr.evaluation_baselines     SET SCHEMA public;

COMMIT;

-- =============================================================================
-- 执行后验证（期望看到 19 张表回到 public schema）
-- =============================================================================
-- SELECT tablename FROM pg_tables WHERE schemaname = 'public' ORDER BY tablename;
