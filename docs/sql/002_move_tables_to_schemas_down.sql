-- =============================================================================
-- 002_move_tables_to_schemas_down.sql
-- 回滚脚本：将各 schema 中的表移回 public schema
--
-- 执行方式：psql -d rag_workbench -f 002_move_tables_to_schemas_down.sql
-- 前置条件：002_move_tables_to_schemas.sql 已执行
-- 注意：执行此脚本前，务必先将 SQLModel __table_args__ 回滚（移除 schema 字段），
--       否则应用层会因找不到表而报错。
-- =============================================================================

BEGIN;

-- lo → public
ALTER TABLE lo.users SET SCHEMA public;

-- dh → public
ALTER TABLE dh.document_loaders    SET SCHEMA public;
ALTER TABLE dh.chunking_strategies SET SCHEMA public;
ALTER TABLE dh.embedding_models    SET SCHEMA public;
ALTER TABLE dh.vector_database     SET SCHEMA public;
ALTER TABLE dh.collection_metadata SET SCHEMA public;

-- gr → public
ALTER TABLE gr.llm_config                  SET SCHEMA public;
ALTER TABLE gr.rerank_config               SET SCHEMA public;
ALTER TABLE gr.prompt_template             SET SCHEMA public;
ALTER TABLE gr.qa_config_defaults          SET SCHEMA public;
ALTER TABLE gr.chat_sessions               SET SCHEMA public;
ALTER TABLE gr.messages                    SET SCHEMA public;
ALTER TABLE gr.message_retrieval_details   SET SCHEMA public;
ALTER TABLE gr.eval_sets                   SET SCHEMA public;
ALTER TABLE gr.eval_questions              SET SCHEMA public;
ALTER TABLE gr.evaluation_tasks            SET SCHEMA public;
ALTER TABLE gr.evaluation_runs             SET SCHEMA public;
ALTER TABLE gr.evaluation_results          SET SCHEMA public;
ALTER TABLE gr.evaluation_baselines        SET SCHEMA public;

COMMIT;

-- =============================================================================
-- 回滚后验证
-- =============================================================================
-- SELECT tablename FROM pg_tables WHERE schemaname = 'public'
-- ORDER BY tablename;
-- 期望看到所有 19 张表回到 public schema。
