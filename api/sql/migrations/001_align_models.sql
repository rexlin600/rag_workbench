-- ============================================================
-- Migration: 001_align_models.sql
-- 目标：对齐 ORM 模型与数据库表的约束/默认值差异
-- 影响范围：prompt_template, chunking_strategies,
--           evaluation_tasks, qa_config_defaults
-- 幂等性：所有操作均可重复执行（DROP NOT NULL / SET DEFAULT 幂等）
-- ============================================================

-- [1] prompt_template.system_prompt: ORM 定义为 Optional[str]，
--     但 SQL 建表时未标 NOT NULL，需放宽以与 ORM 对齐
ALTER TABLE public.prompt_template ALTER COLUMN system_prompt DROP NOT NULL;

-- [2] chunking_strategies.class_path: ORM 定义为 Optional[str]，
--     SQL 为 NOT NULL，需放宽（部分策略无 class_path）
ALTER TABLE public.chunking_strategies ALTER COLUMN class_path DROP NOT NULL;

-- [3-5] prompt_template: is_default/is_system/is_enabled
--       ORM 定义为非空 bool，SQL 建表时缺少 NOT NULL 约束；
--       先用 DEFAULT 补填 NULL 值再加约束（安全起见）
UPDATE public.prompt_template SET is_default = false WHERE is_default IS NULL;
UPDATE public.prompt_template SET is_system  = false WHERE is_system  IS NULL;
UPDATE public.prompt_template SET is_enabled = true  WHERE is_enabled IS NULL;

ALTER TABLE public.prompt_template
    ALTER COLUMN is_default SET NOT NULL,
    ALTER COLUMN is_system  SET NOT NULL,
    ALTER COLUMN is_enabled SET NOT NULL;

-- [6] evaluation_tasks.sample_size: ORM default=100, SQL DEFAULT=1000
--     统一为 100（与 ORM 一致，100 条样本更合理）
ALTER TABLE public.evaluation_tasks ALTER COLUMN sample_size SET DEFAULT 100;

-- [7] qa_config_defaults: 其他配置表均有 updated_at 触发器，此表缺失
--     CREATE OR REPLACE 保证幂等
CREATE OR REPLACE TRIGGER tr_qa_config_defaults_updated
    BEFORE UPDATE ON public.qa_config_defaults
    FOR EACH ROW EXECUTE FUNCTION public.update_updated_at_column();
