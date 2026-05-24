-- =============================================================================
-- migrate.sql
-- RAG Workbench — Schema 隔离迁移（一次性执行）
--
-- 执行前：pg_dump -d rag_workbench -f backup_$(date +%Y%m%d).sql
-- 执行方式：psql -d rag_workbench -f docs/sql/migrate.sql
-- 回滚方式：psql -d rag_workbench -f docs/sql/migrate_down.sql
--
-- 完成后需手动执行的应用层变更（见迁移计划 3.6 节）：
--   1. 为 19 个 SQLModel 模型添加 __table_args__ = {"schema": "lo|dh|gr"}
--   2. 更新 core/database.py 连接配置，加入 search_path = lo,dh,gr,public
--   3. 重组 models/ 目录结构（shared / data_hub / graph_rag 子目录）
--
-- 迁移映射清单：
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
-- 3. Schema 使用权限与表级权限
-- =============================================================================

GRANT USAGE ON SCHEMA lo TO lo_role, dh_role, gr_role;
GRANT USAGE ON SCHEMA dh TO dh_role, gr_role;
GRANT USAGE ON SCHEMA gr TO gr_role;

-- 表级权限在迁移完成后（第 5 步）生效，此处先声明默认权限供后续新建表使用
ALTER DEFAULT PRIVILEGES IN SCHEMA lo GRANT ALL      ON TABLES    TO lo_role;
ALTER DEFAULT PRIVILEGES IN SCHEMA lo GRANT ALL      ON SEQUENCES TO lo_role;
ALTER DEFAULT PRIVILEGES IN SCHEMA lo GRANT SELECT   ON TABLES    TO dh_role, gr_role;

ALTER DEFAULT PRIVILEGES IN SCHEMA dh GRANT ALL      ON TABLES    TO dh_role;
ALTER DEFAULT PRIVILEGES IN SCHEMA dh GRANT ALL      ON SEQUENCES TO dh_role;
ALTER DEFAULT PRIVILEGES IN SCHEMA dh GRANT SELECT   ON TABLES    TO gr_role;

ALTER DEFAULT PRIVILEGES IN SCHEMA gr GRANT ALL      ON TABLES    TO gr_role;
ALTER DEFAULT PRIVILEGES IN SCHEMA gr GRANT ALL      ON SEQUENCES TO gr_role;

-- =============================================================================
-- 4. 迁移前行数快照（用于完整性验证）
-- =============================================================================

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

-- =============================================================================
-- 5. 将表从 public 迁移到对应 schema
--    ALTER TABLE ... SET SCHEMA ... 是纯元数据操作，不复制数据，瞬间完成。
--    索引、约束、序列随表自动迁移。
-- =============================================================================

-- lo schema（1 张表）
ALTER TABLE public.users SET SCHEMA lo;

-- dh schema（5 张表）
ALTER TABLE public.document_loaders    SET SCHEMA dh;
ALTER TABLE public.chunking_strategies SET SCHEMA dh;
ALTER TABLE public.embedding_models    SET SCHEMA dh;
ALTER TABLE public.vector_database     SET SCHEMA dh;
ALTER TABLE public.collection_metadata SET SCHEMA dh;

-- gr schema（13 张表）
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

-- =============================================================================
-- 6. 迁移后表级权限（表已在目标 schema，现在授权）
-- =============================================================================

GRANT ALL    ON ALL TABLES    IN SCHEMA lo TO lo_role;
GRANT ALL    ON ALL SEQUENCES IN SCHEMA lo TO lo_role;
GRANT SELECT ON ALL TABLES    IN SCHEMA lo TO dh_role;
GRANT SELECT ON ALL TABLES    IN SCHEMA lo TO gr_role;

GRANT ALL    ON ALL TABLES    IN SCHEMA dh TO dh_role;
GRANT ALL    ON ALL SEQUENCES IN SCHEMA dh TO dh_role;
GRANT SELECT ON ALL TABLES    IN SCHEMA dh TO gr_role;

GRANT ALL    ON ALL TABLES    IN SCHEMA gr TO gr_role;
GRANT ALL    ON ALL SEQUENCES IN SCHEMA gr TO gr_role;

-- =============================================================================
-- 7. 删除所有 DB 级 FK 约束（由 Service 层业务逻辑替代）
-- =============================================================================

ALTER TABLE gr.chat_sessions             DROP CONSTRAINT IF EXISTS fk_chat_sessions_user;
ALTER TABLE gr.messages                  DROP CONSTRAINT IF EXISTS fk_messages_session;
ALTER TABLE gr.message_retrieval_details DROP CONSTRAINT IF EXISTS fk_message_retrieval_details_message;
ALTER TABLE gr.eval_questions            DROP CONSTRAINT IF EXISTS eval_questions_eval_set_id_fkey;
ALTER TABLE gr.evaluation_tasks          DROP CONSTRAINT IF EXISTS evaluation_tasks_eval_set_id_fkey;
ALTER TABLE gr.evaluation_baselines      DROP CONSTRAINT IF EXISTS evaluation_baselines_run_id_fkey;

-- =============================================================================
-- 8. 完整性验证（行数不匹配则整体回滚）
-- =============================================================================

DO $$
DECLARE
    rec          RECORD;
    actual_count BIGINT;
    schema_name  TEXT;
BEGIN
    FOR rec IN SELECT tablename, row_count FROM _migration_row_counts LOOP
        schema_name := CASE rec.tablename
            WHEN 'users'              THEN 'lo'
            WHEN 'document_loaders'   THEN 'dh'
            WHEN 'chunking_strategies'THEN 'dh'
            WHEN 'embedding_models'   THEN 'dh'
            WHEN 'vector_database'    THEN 'dh'
            WHEN 'collection_metadata'THEN 'dh'
            ELSE 'gr'
        END;
        EXECUTE 'SELECT count(*) FROM ' || schema_name || '.' || quote_ident(rec.tablename)
            INTO actual_count;
        IF actual_count <> rec.row_count THEN
            RAISE EXCEPTION '行数不匹配: %.% 期望 % 行，实际 % 行',
                schema_name, rec.tablename, rec.row_count, actual_count;
        END IF;
    END LOOP;
    RAISE NOTICE '✅ 所有表行数验证通过，迁移成功。';
END $$;

COMMIT;

-- =============================================================================
-- 执行后验证查询（可选，手动运行）
-- =============================================================================
-- 1. 确认表已在目标 schema：
--    SELECT schemaname, tablename FROM pg_tables
--    WHERE schemaname IN ('lo','dh','gr') ORDER BY schemaname, tablename;
--
-- 2. 确认 FK 已删除（应无结果）：
--    SELECT conname, conrelid::regclass FROM pg_constraint WHERE contype = 'f'
--    AND conrelid::regclass::text LIKE 'gr.%';
