-- Phase 3.4 评估子系统 — 补全 5 RAGAS 指标（新增 faithfulness + answer_relevancy 列）
-- 幂等：使用 IF NOT EXISTS / 兼容重复执行

ALTER TABLE graphrag.eval_run_items
    ADD COLUMN IF NOT EXISTS faithfulness     NUMERIC(6,4),
    ADD COLUMN IF NOT EXISTS answer_relevancy NUMERIC(6,4);

ALTER TABLE graphrag.eval_runs
    ADD COLUMN IF NOT EXISTS avg_faithfulness     NUMERIC(6,4),
    ADD COLUMN IF NOT EXISTS avg_answer_relevancy NUMERIC(6,4);
