-- ============================================================
-- 父子切块 Small-to-Big（功能迭代计划 1.2）— graphrag_app 存量库迁移
--
-- 幂等：可重复执行。新库直接执行 init.sql 即可，无需本文件。
-- qa_config_defaults.retrieval_config 无需迁移：新增字段
-- enable_parent_context / parent_max_tokens 缺省时由 Pydantic 默认值兜底。
-- ============================================================

ALTER TABLE graphrag.message_retrieval_details
    ADD COLUMN IF NOT EXISTS chunk_level character varying(16),
    ADD COLUMN IF NOT EXISTS parent_id character varying(255),
    ADD COLUMN IF NOT EXISTS child_content text;

COMMENT ON COLUMN graphrag.message_retrieval_details.chunk_level IS '块层级（parent/child，父子切块 Small-to-Big）';
COMMENT ON COLUMN graphrag.message_retrieval_details.parent_id IS '注入父块的 embedding_id（父子切块）';
COMMENT ON COLUMN graphrag.message_retrieval_details.child_content IS '命中子块原文（raw_content 为实际注入的父块）';

-- ============================================================
-- 回滚（如需回退到旧代码版本，先执行以下语句再回滚代码）
--
-- RetrievalConfig 为 extra="forbid"：新代码保存配置后 JSONB 中会出现
-- enable_parent_context / parent_max_tokens 两个 key，旧代码解析会校验失败，
-- 回滚代码前必须先剔除这两个 key。
-- ============================================================
-- UPDATE graphrag.qa_config_defaults
--   SET retrieval_config = retrieval_config - 'enable_parent_context' - 'parent_max_tokens'
--   WHERE retrieval_config ?| array['enable_parent_context', 'parent_max_tokens'];
-- ALTER TABLE graphrag.message_retrieval_details
--   DROP COLUMN IF EXISTS chunk_level,
--   DROP COLUMN IF EXISTS parent_id,
--   DROP COLUMN IF EXISTS child_content;
