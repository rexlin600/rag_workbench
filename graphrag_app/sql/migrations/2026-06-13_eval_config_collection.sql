-- Phase 3.4 评估子系统 — eval_config 补充知识库连接参数
-- 幂等：IF NOT EXISTS

ALTER TABLE graphrag.eval_config
    ADD COLUMN IF NOT EXISTS collection_config JSONB;
