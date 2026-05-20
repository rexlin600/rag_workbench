-- Migration: 多维度 RAG 质量评估指标扩展
-- 适用于: 已有 evaluation_results / evaluation_runs 表的数据库
-- 执行方式: psql -U <user> -d <dbname> -f 001_eval_quality_metrics.sql
-- 新建数据库无需执行（SQLModel create_all 会自动建表）

-- ── evaluation_results：新增逐题指标列 ──────────────────────────────────────

-- 检索排名指标（无LLM）
ALTER TABLE evaluation_results ADD COLUMN IF NOT EXISTS mrr FLOAT;
ALTER TABLE evaluation_results ADD COLUMN IF NOT EXISTS ndcg FLOAT;

-- 生成质量指标（无LLM）
ALTER TABLE evaluation_results ADD COLUMN IF NOT EXISTS rouge_l FLOAT;
ALTER TABLE evaluation_results ADD COLUMN IF NOT EXISTS answer_f1 FLOAT;

-- ── evaluation_runs：新增批次聚合列 ─────────────────────────────────────────

-- 检索排名指标聚合
ALTER TABLE evaluation_runs ADD COLUMN IF NOT EXISTS avg_mrr FLOAT;
ALTER TABLE evaluation_runs ADD COLUMN IF NOT EXISTS avg_ndcg FLOAT;

-- 生成质量指标聚合
ALTER TABLE evaluation_runs ADD COLUMN IF NOT EXISTS avg_rouge_l FLOAT;
ALTER TABLE evaluation_runs ADD COLUMN IF NOT EXISTS avg_answer_f1 FLOAT;
