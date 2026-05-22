-- Rollback: LLMConfig v2 → v1 schema
-- 反向脚本：先加回旧列，再从新字段反填，最后删除新列
-- 执行方式: psql -U <user> -d <dbname> -f 003_llm_config_v2_down.sql
--
-- ⚠️ 注意: 反填 parameters 时只能还原标准参数 + provider_extra 的 key/value，
--         无法恢复原始 [{name, value, default, description, ...}] 的所有元数据字段。

-- ── Step 1: 加回旧列 ───────────────────────────────────────────────────────────

ALTER TABLE llm_config ADD COLUMN IF NOT EXISTS parameters JSONB NOT NULL DEFAULT '[]'::jsonb;
ALTER TABLE llm_config ADD COLUMN IF NOT EXISTS support_stream BOOLEAN NOT NULL DEFAULT TRUE;

-- ── Step 2: 字段重命名回旧名 ──────────────────────────────────────────────────

DO $$
BEGIN
  IF EXISTS (
    SELECT 1 FROM information_schema.columns
    WHERE table_name = 'llm_config' AND column_name = 'supports_function'
  ) AND NOT EXISTS (
    SELECT 1 FROM information_schema.columns
    WHERE table_name = 'llm_config' AND column_name = 'support_function'
  ) THEN
    ALTER TABLE llm_config RENAME COLUMN supports_function TO support_function;
  END IF;

  IF EXISTS (
    SELECT 1 FROM information_schema.columns
    WHERE table_name = 'llm_config' AND column_name = 'supports_vision'
  ) AND NOT EXISTS (
    SELECT 1 FROM information_schema.columns
    WHERE table_name = 'llm_config' AND column_name = 'support_vision'
  ) THEN
    ALTER TABLE llm_config RENAME COLUMN supports_vision TO support_vision;
  END IF;
END $$;

-- ── Step 3: 反填 support_stream ───────────────────────────────────────────────

DO $$
BEGIN
  IF EXISTS (
    SELECT 1 FROM information_schema.columns
    WHERE table_name = 'llm_config' AND column_name = 'supports_streaming'
  ) THEN
    -- 注意：不过滤 deleted_flag，supports_streaming 列随后对所有行删除；
    -- 软删除记录恢复后应继承原始的 support_stream 值，而非默认 TRUE。
    UPDATE llm_config SET support_stream = supports_streaming;
  END IF;
END $$;

-- ── Step 4: 反填 parameters[] ────────────────────────────────────────────────

-- 注意：不过滤 deleted_flag，Step 5 会删除所有行的 default_parameters/provider_extra 列；
-- 若只反填 deleted_flag=FALSE 的行，软删除记录恢复后参数将永久丢失。
UPDATE llm_config
SET parameters = COALESCE(
  (
    SELECT jsonb_agg(
      jsonb_build_object('name', key, 'value', value)
    )
    FROM (
      SELECT key, value
      FROM jsonb_each(COALESCE(default_parameters, '{}'::jsonb))
      UNION ALL
      SELECT key, value
      FROM jsonb_each(COALESCE(provider_extra, '{}'::jsonb))
    ) AS combined
  ),
  '[]'::jsonb
);

-- ── Step 5: 删除新列 ──────────────────────────────────────────────────────────

ALTER TABLE llm_config DROP COLUMN IF EXISTS supports_streaming;
ALTER TABLE llm_config DROP COLUMN IF EXISTS extra_headers;
ALTER TABLE llm_config DROP COLUMN IF EXISTS provider_extra;
ALTER TABLE llm_config DROP COLUMN IF EXISTS default_parameters;
ALTER TABLE llm_config DROP COLUMN IF EXISTS supports_reasoning;
ALTER TABLE llm_config DROP COLUMN IF EXISTS api_key_env;
