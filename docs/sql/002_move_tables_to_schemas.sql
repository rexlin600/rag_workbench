-- =============================================================================
-- 002_move_tables_to_schemas.sql
-- 将 public schema 中的表迁移到对应的业务 schema
--
-- 前置条件：001_create_schemas_and_roles.sql 已执行
-- 执行方式：psql -d rag_workbench -f 002_move_tables_to_schemas.sql
-- 回滚方式：psql -d rag_workbench -f 002_move_tables_to_schemas_down.sql
--
-- 原理说明：
--   ALTER TABLE ... SET SCHEMA ... 仅修改表的 schema 归属，不复制数据，
--   瞬间完成（元数据操作）。表上的所有索引、约束、序列（owned by 列）
--   随表自动迁移，现有外键通过 OID 追踪引用，无需手动重建。
--
-- 迁移映射清单（完整）：
--   public.users                     → lo.users
--   public.document_loaders          → dh.document_loaders
--   public.chunking_strategies       → dh.chunking_strategies
--   public.embedding_models          → dh.embedding_models
--   public.vector_database           → dh.vector_database
--   public.collection_metadata       → dh.collection_metadata
--   public.llm_config                → gr.llm_config
--   public.rerank_config             → gr.rerank_config
--   public.prompt_template           → gr.prompt_template
--   public.qa_config_defaults        → gr.qa_config_defaults
--   public.chat_sessions             → gr.chat_sessions
--   public.messages                  → gr.messages
--   public.message_retrieval_details → gr.message_retrieval_details
--   public.eval_sets                 → gr.eval_sets
--   public.eval_questions            → gr.eval_questions
--   public.evaluation_tasks          → gr.evaluation_tasks
--   public.evaluation_runs           → gr.evaluation_runs
--   public.evaluation_results        → gr.evaluation_results
--   public.evaluation_baselines      → gr.evaluation_baselines
-- =============================================================================

BEGIN;

-- -----------------------------------------------------------------------------
-- 执行前快照：记录各表行数，用于迁移后完整性验证
-- -----------------------------------------------------------------------------
CREATE TEMP TABLE _migration_row_counts AS
SELECT
    tablename,
    (xpath('/row/c/text()',
        query_to_xml('SELECT count(*) AS c FROM public.' || quote_ident(tablename), false, true, ''))
    )[1]::text::bigint AS row_count
FROM pg_tables
WHERE schemaname = 'public'
  AND tablename IN (
    'users',
    'document_loaders', 'chunking_strategies', 'embedding_models',
    'vector_database', 'collection_metadata',
    'llm_config', 'rerank_config', 'prompt_template', 'qa_config_defaults',
    'chat_sessions', 'messages', 'message_retrieval_details',
    'eval_sets', 'eval_questions',
    'evaluation_tasks', 'evaluation_runs', 'evaluation_results', 'evaluation_baselines'
  );

-- -----------------------------------------------------------------------------
-- lo schema：认证 / 共享层（1 张表）
-- -----------------------------------------------------------------------------
ALTER TABLE public.users SET SCHEMA lo;

-- -----------------------------------------------------------------------------
-- dh schema：数据管线（5 张表）
-- -----------------------------------------------------------------------------
ALTER TABLE public.document_loaders    SET SCHEMA dh;
ALTER TABLE public.chunking_strategies SET SCHEMA dh;
ALTER TABLE public.embedding_models    SET SCHEMA dh;
ALTER TABLE public.vector_database     SET SCHEMA dh;
ALTER TABLE public.collection_metadata SET SCHEMA dh;

-- -----------------------------------------------------------------------------
-- gr schema：RAG 业务（13 张表）
-- -----------------------------------------------------------------------------
ALTER TABLE public.llm_config                  SET SCHEMA gr;
ALTER TABLE public.rerank_config               SET SCHEMA gr;
ALTER TABLE public.prompt_template             SET SCHEMA gr;
ALTER TABLE public.qa_config_defaults          SET SCHEMA gr;
ALTER TABLE public.chat_sessions               SET SCHEMA gr;
ALTER TABLE public.messages                    SET SCHEMA gr;
ALTER TABLE public.message_retrieval_details   SET SCHEMA gr;
ALTER TABLE public.eval_sets                   SET SCHEMA gr;
ALTER TABLE public.eval_questions              SET SCHEMA gr;
ALTER TABLE public.evaluation_tasks            SET SCHEMA gr;
ALTER TABLE public.evaluation_runs             SET SCHEMA gr;
ALTER TABLE public.evaluation_results          SET SCHEMA gr;
ALTER TABLE public.evaluation_baselines        SET SCHEMA gr;

-- -----------------------------------------------------------------------------
-- 验证：迁移后行数与快照一致
-- 任何不匹配将导致断言失败并触发回滚
-- -----------------------------------------------------------------------------
DO $$
DECLARE
    rec RECORD;
    actual_count BIGINT;
    schema_name TEXT;
BEGIN
    FOR rec IN SELECT tablename, row_count FROM _migration_row_counts LOOP
        -- 确定目标 schema
        schema_name := CASE rec.tablename
            WHEN 'users'                     THEN 'lo'
            WHEN 'document_loaders'          THEN 'dh'
            WHEN 'chunking_strategies'       THEN 'dh'
            WHEN 'embedding_models'          THEN 'dh'
            WHEN 'vector_database'           THEN 'dh'
            WHEN 'collection_metadata'       THEN 'dh'
            ELSE 'gr'
        END;

        EXECUTE 'SELECT count(*) FROM ' || schema_name || '.' || quote_ident(rec.tablename)
            INTO actual_count;

        IF actual_count <> rec.row_count THEN
            RAISE EXCEPTION
                '行数不匹配: %.% 期望 % 行，实际 % 行',
                schema_name, rec.tablename, rec.row_count, actual_count;
        END IF;
    END LOOP;
    RAISE NOTICE '所有表行数验证通过，迁移成功。';
END $$;

COMMIT;

-- =============================================================================
-- 迁移后必须执行的应用层变更（非 SQL，备忘）
-- =============================================================================
-- 1. 更新 SQLModel __table_args__（见迁移计划 3.6 节）：
--    每个模型类添加 __table_args__ = {"schema": "<lo|dh|gr>"}
--
-- 2. 更新跨 schema ForeignKey 引用：
--    chat_sessions.user_id: ForeignKey("users.id") → ForeignKey("lo.users.id")
--    eval_questions.eval_set_id: ForeignKey("eval_sets.id") → ForeignKey("gr.eval_sets.id")
--    messages.session_id: ForeignKey("chat_sessions.id") → ForeignKey("gr.chat_sessions.id")
--    message_retrieval_details.message_id: ForeignKey("messages.id") → ForeignKey("gr.messages.id")
--    evaluation_baselines.run_id: ForeignKey("evaluation_runs.id") → ForeignKey("gr.evaluation_runs.id")
--    evaluation_tasks.eval_set_id: ForeignKey("eval_sets.id") → ForeignKey("gr.eval_sets.id")
--
-- 3. 更新 search_path（见迁移计划 3.7 节）：
--    lite_original/api: search_path = lo,dh,gr,public
--    lite_data_hub（未来）: search_path = dh,lo,public
--    lite_graph_rag（未来）: search_path = gr,lo,dh,public
-- =============================================================================
