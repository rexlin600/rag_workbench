-- =============================================================================
-- 003_drop_foreign_keys_down.sql
-- 回滚脚本：重新添加 FK 约束
--
-- 前置条件：003_drop_foreign_keys.sql 已执行；同时需回滚 SQLModel 模型中的 ForeignKey 声明
-- 执行方式：psql -d rag_workbench -f 003_drop_foreign_keys_down.sql
-- 注意：回滚前须确保数据完整性（孤儿行会导致约束添加失败）
-- =============================================================================

BEGIN;

-- gr schema：chat 链路
ALTER TABLE gr.chat_sessions
    ADD CONSTRAINT fk_chat_sessions_user
    FOREIGN KEY (user_id) REFERENCES lo.users(id);

ALTER TABLE gr.messages
    ADD CONSTRAINT fk_messages_session
    FOREIGN KEY (session_id) REFERENCES gr.chat_sessions(id) ON DELETE CASCADE;

ALTER TABLE gr.message_retrieval_details
    ADD CONSTRAINT fk_message_retrieval_details_message
    FOREIGN KEY (message_id) REFERENCES gr.messages(id) ON DELETE CASCADE;

-- gr schema：评估链路
ALTER TABLE gr.eval_questions
    ADD CONSTRAINT eval_questions_eval_set_id_fkey
    FOREIGN KEY (eval_set_id) REFERENCES gr.eval_sets(id) ON DELETE CASCADE;

ALTER TABLE gr.evaluation_tasks
    ADD CONSTRAINT evaluation_tasks_eval_set_id_fkey
    FOREIGN KEY (eval_set_id) REFERENCES gr.eval_sets(id) ON DELETE CASCADE;

ALTER TABLE gr.evaluation_baselines
    ADD CONSTRAINT evaluation_baselines_run_id_fkey
    FOREIGN KEY (run_id) REFERENCES gr.evaluation_runs(id) ON DELETE CASCADE;

COMMIT;
