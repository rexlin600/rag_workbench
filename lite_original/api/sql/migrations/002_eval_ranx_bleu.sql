-- Migration: ranx 方案B 指标 + BLEU + relevant_doc_ids
-- 适用于: 已有 evaluation_results / evaluation_runs / eval_questions 表的数据库
-- 执行方式: psql -U <user> -d <dbname> -f 002_eval_ranx_bleu.sql
-- 新建数据库无需执行（SQLModel create_all 会自动建表）

-- ── evaluation_results：新增逐题指标列 ──────────────────────────────────────

-- ranx 方案B 检索指标（需 relevant_doc_ids）
ALTER TABLE evaluation_results ADD COLUMN IF NOT EXISTS map_score FLOAT;
ALTER TABLE evaluation_results ADD COLUMN IF NOT EXISTS recall_at_k FLOAT;
ALTER TABLE evaluation_results ADD COLUMN IF NOT EXISTS hits_at_k FLOAT;

-- BLEU-1 生成质量指标
ALTER TABLE evaluation_results ADD COLUMN IF NOT EXISTS bleu FLOAT;

-- ── evaluation_runs：新增批次聚合列 ─────────────────────────────────────────

ALTER TABLE evaluation_runs ADD COLUMN IF NOT EXISTS avg_map FLOAT;
ALTER TABLE evaluation_runs ADD COLUMN IF NOT EXISTS avg_recall_at_k FLOAT;
ALTER TABLE evaluation_runs ADD COLUMN IF NOT EXISTS avg_hits_at_k FLOAT;
ALTER TABLE evaluation_runs ADD COLUMN IF NOT EXISTS avg_bleu FLOAT;

-- ── eval_questions：新增 relevant_doc_ids 列 ─────────────────────────────────
-- 存储为 JSON 字符串（doc_id 列表），用于方案B的 ground-truth 检索评估

ALTER TABLE eval_questions ADD COLUMN IF NOT EXISTS relevant_doc_ids TEXT;
