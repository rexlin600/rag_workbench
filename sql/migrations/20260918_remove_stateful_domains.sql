-- Stateless RAG core: data owned by the former identity, chat and memory domains
-- must be exported by the operator before this migration is applied.

DROP TABLE IF EXISTS public.rag_message_retrieval_details;
DROP TABLE IF EXISTS public.rag_messages;
DROP TABLE IF EXISTS public.rag_chat_sessions;
DROP TABLE IF EXISTS public.rag_user_memory_profiles;
DROP TABLE IF EXISTS public.sys_user;

-- Mem0 的 PostgreSQL 表名随 embedding 维度变化，不能写死；仅删除历史和当前
-- 长期记忆前缀，绝不匹配知识库或其他应用表。
DO $$
DECLARE
    rec RECORD;
BEGIN
    FOR rec IN
        SELECT c.relname
        FROM pg_class c
        JOIN pg_namespace n ON n.oid = c.relnamespace
        WHERE n.nspname = 'public'
          AND c.relkind = 'r'
          AND (c.relname LIKE 'rag_mem0_%' OR c.relname LIKE 'graphrag_mem0_%')
    LOOP
        EXECUTE format('DROP TABLE IF EXISTS public.%I CASCADE', rec.relname);
    END LOOP;
END $$;

ALTER TABLE public.rag_qa_config_defaults
    DROP COLUMN IF EXISTS memory_config;
