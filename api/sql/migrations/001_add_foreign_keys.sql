-- 迁移：为三张关联表补充外键约束
-- 适用于：已有数据库（create_all 不会对已存在的表执行 ALTER）
-- 新安装：通过 SQLModel.metadata.create_all 自动获得这些约束，无需执行本脚本

-- chat_sessions.user_id -> users.id
ALTER TABLE public.chat_sessions
    ADD CONSTRAINT fk_chat_sessions_user
    FOREIGN KEY (user_id)
    REFERENCES public.users(id)
    ON DELETE CASCADE;

-- messages.session_id -> chat_sessions.id
ALTER TABLE public.messages
    ADD CONSTRAINT fk_messages_session
    FOREIGN KEY (session_id)
    REFERENCES public.chat_sessions(id)
    ON DELETE CASCADE;

-- message_retrieval_details.message_id -> messages.id
ALTER TABLE public.message_retrieval_details
    ADD CONSTRAINT fk_message_retrieval_details_message
    FOREIGN KEY (message_id)
    REFERENCES public.messages(id)
    ON DELETE CASCADE;
