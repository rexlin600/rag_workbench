-- Phase 3.4 评估子系统 — 数据集题目扩充 V3 字段（对齐 PR #27 数据格式）
-- 幂等：IF NOT EXISTS

ALTER TABLE graphrag.eval_set_items
    ADD COLUMN IF NOT EXISTS category          VARCHAR(64),
    ADD COLUMN IF NOT EXISTS difficulty        VARCHAR(16),
    ADD COLUMN IF NOT EXISTS expected_keywords TEXT,
    ADD COLUMN IF NOT EXISTS source            VARCHAR(128),
    ADD COLUMN IF NOT EXISTS remark            TEXT;

ALTER TABLE graphrag.eval_run_items
    ADD COLUMN IF NOT EXISTS category  VARCHAR(64),
    ADD COLUMN IF NOT EXISTS difficulty VARCHAR(16);

CREATE INDEX IF NOT EXISTS idx_eval_set_items_category   ON graphrag.eval_set_items(category);
CREATE INDEX IF NOT EXISTS idx_eval_set_items_difficulty ON graphrag.eval_set_items(difficulty);
