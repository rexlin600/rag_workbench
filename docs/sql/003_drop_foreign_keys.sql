-- =============================================================================
-- 003_drop_foreign_keys.sql
-- 删除所有表级 FK 约束，改由业务逻辑控制引用完整性
--
-- 前置条件：002_move_tables_to_schemas.sql 已执行（表已在 lo/dh/gr schema 中）
-- 执行方式：psql -d rag_workbench -f 003_drop_foreign_keys.sql
-- 回滚方式：psql -d rag_workbench -f 003_drop_foreign_keys_down.sql
--
-- 约束名来源：lite_original/api/sql/rag_workbench_backup.sql
-- 执行后应用层需确保以下关联关系由 Service 层代码负责维护：
--   chat_sessions.user_id         → users.id（删除会话时 Service 层负责软删）
--   messages.session_id           → chat_sessions.id（软删会话时级联软删消息）
--   message_retrieval_details.message_id → messages.id（软删消息时级联软删详情）
--   eval_questions.eval_set_id    → eval_sets.id（删除评估集时 Service 层级联删题目）
--   evaluation_tasks.eval_set_id  → eval_sets.id（同上）
--   evaluation_baselines.run_id   → evaluation_runs.id（删除 run 时 Service 层级联）
-- =============================================================================

BEGIN;

-- gr schema：chat 链路
ALTER TABLE gr.chat_sessions              DROP CONSTRAINT IF EXISTS fk_chat_sessions_user;
ALTER TABLE gr.messages                   DROP CONSTRAINT IF EXISTS fk_messages_session;
ALTER TABLE gr.message_retrieval_details  DROP CONSTRAINT IF EXISTS fk_message_retrieval_details_message;

-- gr schema：评估链路
ALTER TABLE gr.eval_questions             DROP CONSTRAINT IF EXISTS eval_questions_eval_set_id_fkey;
ALTER TABLE gr.evaluation_tasks           DROP CONSTRAINT IF EXISTS evaluation_tasks_eval_set_id_fkey;
ALTER TABLE gr.evaluation_baselines       DROP CONSTRAINT IF EXISTS evaluation_baselines_run_id_fkey;

COMMIT;

-- =============================================================================
-- 执行后验证（无行返回表示约束已全部删除）
-- =============================================================================
-- SELECT conname, conrelid::regclass
-- FROM pg_constraint
-- WHERE contype = 'f'
--   AND conrelid::regclass::text IN (
--     'gr.chat_sessions', 'gr.messages', 'gr.message_retrieval_details',
--     'gr.eval_questions', 'gr.evaluation_tasks', 'gr.evaluation_baselines'
--   );
