-- ============================================================
-- Migration: 003_add_judge_columns.sql
-- 目标：为 evaluation_tasks 表添加 RAGAS LLM-as-Judge 配置列
-- 影响范围：evaluation_tasks
-- 幂等性：IF NOT EXISTS 确保可重复执行
-- ============================================================

-- [1] judge_enabled: 是否启用 RAGAS LLM-as-Judge，默认 false
ALTER TABLE public.evaluation_tasks
    ADD COLUMN IF NOT EXISTS judge_enabled BOOLEAN NOT NULL DEFAULT false;

-- [2] judge_llm_config_id: 指定用于 judge 的 LLM 配置 ID（NULL 表示沿用 RAG 同款 LLM）
ALTER TABLE public.evaluation_tasks
    ADD COLUMN IF NOT EXISTS judge_llm_config_id INTEGER;
