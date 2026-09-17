-- 评测题表收束为 RAGAS 最小契约：question + ground_truth + 外部溯源。
-- 删除分桶/拒答纠偏相关列；同步精简 eval_run_items。
-- 可重复执行。

BEGIN;

-- ── eval_set_items ──────────────────────────────────────────────────────────
ALTER TABLE public.eval_set_items
    ADD COLUMN IF NOT EXISTS external_id character varying(128),
    ADD COLUMN IF NOT EXISTS raw_extra jsonb;

DROP INDEX IF EXISTS public.idx_eval_set_items_category;
DROP INDEX IF EXISTS public.idx_eval_set_items_difficulty;
DROP INDEX IF EXISTS public.idx_eval_set_items_query_kind;

ALTER TABLE public.eval_set_items DROP COLUMN IF EXISTS category;
ALTER TABLE public.eval_set_items DROP COLUMN IF EXISTS difficulty;
ALTER TABLE public.eval_set_items DROP COLUMN IF EXISTS expected_keywords;
ALTER TABLE public.eval_set_items DROP COLUMN IF EXISTS source;
ALTER TABLE public.eval_set_items DROP COLUMN IF EXISTS remark;
ALTER TABLE public.eval_set_items DROP COLUMN IF EXISTS query_kind;
ALTER TABLE public.eval_set_items DROP COLUMN IF EXISTS expected_behavior;

CREATE INDEX IF NOT EXISTS idx_eval_set_items_external_id
    ON public.eval_set_items USING btree (external_id);

-- ── eval_run_items ──────────────────────────────────────────────────────────
ALTER TABLE public.eval_run_items DROP COLUMN IF EXISTS category;
ALTER TABLE public.eval_run_items DROP COLUMN IF EXISTS difficulty;
ALTER TABLE public.eval_run_items DROP COLUMN IF EXISTS query_kind;
ALTER TABLE public.eval_run_items DROP COLUMN IF EXISTS expected_behavior;
ALTER TABLE public.eval_run_items DROP COLUMN IF EXISTS behavior_correct;
ALTER TABLE public.eval_run_items DROP COLUMN IF EXISTS behavior_reason;

COMMIT;
