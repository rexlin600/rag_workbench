-- Phase 3.4 评估子系统 — 移除在线评测，保留纯离线 RAGAS 评测
-- 幂等：IF EXISTS

DROP TABLE IF EXISTS graphrag.online_eval_metrics;

ALTER TABLE graphrag.eval_config
    DROP COLUMN IF EXISTS sampling_rate,
    DROP COLUMN IF EXISTS daily_token_budget,
    DROP COLUMN IF EXISTS is_active;
