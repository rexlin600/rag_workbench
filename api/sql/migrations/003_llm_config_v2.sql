-- Migration: LLMConfig v2 schema for LangChain-based LLMStrategy refactor
-- 适用于: 已有 llm_config 表的数据库
-- 执行方式: psql -U <user> -d <dbname> -f 003_llm_config_v2.sql
-- 新建数据库无需执行（SQLModel create_all 会自动建表，但需要保证模型已更新）
--
-- 改动概要:
--   1. 新增列：api_key_env / supports_reasoning / default_parameters / provider_extra / extra_headers
--   2. 回填 api_key_env（按 provider 映射官方 SDK 环境变量名）
--   3. 回填 supports_reasoning（DeepSeek/Alibaba/Bytedance/ZhipuAI 默认 true）
--   4. 从旧 parameters[] 按白名单回填 default_parameters / provider_extra（纯 SQL，DO 块）
--   5. 字段重命名：support_function→supports_function, support_vision→supports_vision
--   6. 新增 supports_streaming（从 support_stream 迁移）
--   7. 删除旧列：support_stream / parameters

-- ── Step 1: 新增列 ──────────────────────────────────────────────────────────

ALTER TABLE llm_config ADD COLUMN IF NOT EXISTS api_key_env VARCHAR(64);
ALTER TABLE llm_config ADD COLUMN IF NOT EXISTS supports_reasoning BOOLEAN NOT NULL DEFAULT FALSE;
ALTER TABLE llm_config ADD COLUMN IF NOT EXISTS default_parameters JSONB NOT NULL DEFAULT '{}'::jsonb;
ALTER TABLE llm_config ADD COLUMN IF NOT EXISTS provider_extra JSONB NOT NULL DEFAULT '{}'::jsonb;
ALTER TABLE llm_config ADD COLUMN IF NOT EXISTS extra_headers JSONB;

-- ── Step 2: 回填 api_key_env（按 provider 映射官方 SDK 环境变量名） ────────────

-- 兼容旧版接受的多种 provider 别名：先按大小写无关匹配把别名归一到
-- 5 个核心厂商；兜底情况用 regexp_replace 把非 [A-Za-z0-9_] 字符替换为 '_'
-- 再大写化，避免生成 `Z.AI_API_KEY` / `OPENAI.COM_API_KEY` 这类无法被 shell
-- 导出的环境变量名（典型 deployment 中 `_resolve_api_key` 会读不到值）。
-- 注意：不过滤 deleted_flag，软删除记录恢复后也需要有效的 api_key_env。
UPDATE llm_config
SET api_key_env = CASE
    -- OpenAI 系列
    WHEN LOWER(provider) IN ('openai', 'openai.com', 'openai-official')
        THEN 'OPENAI_API_KEY'
    -- DeepSeek
    WHEN LOWER(provider) IN ('deepseek', 'deepseek.com', 'deepseek-ai')
        THEN 'DEEPSEEK_API_KEY'
    -- Alibaba 通义千问 / DashScope
    WHEN LOWER(provider) IN ('alibaba', 'aliyun', 'dashscope', 'qwen', 'tongyi')
        THEN 'DASHSCOPE_API_KEY'
    -- Bytedance Doubao / Volcano Engine ARK
    WHEN LOWER(provider) IN ('bytedance', 'doubao', 'ark', 'volcengine', 'volces')
        THEN 'BYTEDANCE_API_KEY'
    -- ZhipuAI GLM
    WHEN LOWER(provider) IN ('zhipuai', 'zhipu', 'glm', 'bigmodel', 'z.ai')
        THEN 'ZHIPUAI_API_KEY'
    -- Moonshot Kimi
    WHEN LOWER(provider) IN ('moonshot', 'kimi', 'moonshot.cn')
        THEN 'MOONSHOT_API_KEY'
    -- SiliconFlow
    WHEN LOWER(provider) IN ('siliconflow', 'silicon-flow', 'siliconflow.cn')
        THEN 'SILICONFLOW_API_KEY'
    -- 兜底：去除非 [A-Za-z0-9_] 字符（避免 dot/dash 出现在 env name 里）
    ELSE UPPER(regexp_replace(provider, '[^A-Za-z0-9_]+', '_', 'g')) || '_API_KEY'
END
WHERE api_key_env IS NULL;

-- ── Step 3: 回填 supports_reasoning（已知支持思考模式的厂商） ──────────────────

-- 注意：不过滤 deleted_flag，软删除记录恢复后 supports_reasoning 也应正确。
UPDATE llm_config
SET supports_reasoning = TRUE
WHERE LOWER(provider) IN (
    'deepseek', 'deepseek.com', 'deepseek-ai',
    'alibaba', 'aliyun', 'dashscope', 'qwen', 'tongyi',
    'bytedance', 'doubao', 'ark', 'volcengine', 'volces',
    'zhipuai', 'zhipu', 'glm', 'bigmodel', 'z.ai'
  );

-- ── Step 4: 从旧 parameters[] 按白名单回填 default_parameters / provider_extra ─

-- parameters 是 [{name, value, default, ...}] 结构的 JSONB 数组
-- 白名单内的 key → default_parameters（OpenAI 标准参数）
-- 白名单外的 key → provider_extra（厂商私有参数）
-- 弃用的 key (result_format, stream) 显式排除

DO $$
DECLARE
  -- response_format 是 OpenAI chat-completions 标准顶层字段（structured output），
  -- 必须迁移到 default_parameters，而非 provider_extra（后者通过 extra_body 传入，
  -- 会被 SDK 忽略从而导致 structured output 失效）。
  _standard_keys TEXT[] := ARRAY[
    'temperature','top_p','max_tokens','stop',
    'presence_penalty','frequency_penalty','seed','reasoning_effort',
    'response_format'
  ];
BEGIN
  -- 仅在旧 parameters 列存在时执行迁移（多次执行幂等）
  IF EXISTS (
    SELECT 1 FROM information_schema.columns
    WHERE table_name = 'llm_config' AND column_name = 'parameters'
  ) THEN
    -- 标准参数 → default_parameters
    -- 优先使用 value，value 为空时回退到 default
    -- 注意：不过滤 deleted_flag，Step 6 会删除所有行的 parameters 列，
    -- 包括软删除记录；若不回填，恢复后的记录将永久丢失参数配置。
    UPDATE llm_config
    SET default_parameters = COALESCE(
      (
        SELECT jsonb_object_agg(
          elem->>'name',
          CASE
            WHEN elem ? 'value' AND elem->>'value' IS NOT NULL AND elem->>'value' <> ''
              THEN elem->'value'
            ELSE elem->'default'
          END
        )
        FROM jsonb_array_elements(parameters) AS elem
        WHERE elem ? 'name'
          AND elem->>'name' = ANY(_standard_keys)
          AND (
            (elem ? 'value' AND elem->>'value' IS NOT NULL AND elem->>'value' <> '')
            OR (elem ? 'default')
          )
      ),
      '{}'::jsonb
    )
    WHERE parameters IS NOT NULL
      AND jsonb_typeof(parameters) = 'array'
      AND jsonb_array_length(parameters) > 0;

    -- 厂商私有参数 → provider_extra（白名单外，弃用键排除）
    UPDATE llm_config
    SET provider_extra = COALESCE(
      (
        SELECT jsonb_object_agg(
          elem->>'name',
          CASE
            WHEN elem ? 'value' AND elem->>'value' IS NOT NULL AND elem->>'value' <> ''
              THEN elem->'value'
            ELSE elem->'default'
          END
        )
        FROM jsonb_array_elements(parameters) AS elem
        WHERE elem ? 'name'
          AND elem->>'name' <> ALL(_standard_keys)
          AND elem->>'name' NOT IN ('result_format', 'stream', 'base_url', 'api_key', 'timeout')
          AND (
            (elem ? 'value' AND elem->>'value' IS NOT NULL AND elem->>'value' <> '')
            OR (elem ? 'default')
          )
      ),
      '{}'::jsonb
    )
    WHERE parameters IS NOT NULL
      AND jsonb_typeof(parameters) = 'array'
      AND jsonb_array_length(parameters) > 0;
  END IF;
END $$;

-- ── Step 5: 字段重命名 / 新增 supports_streaming ───────────────────────────────

DO $$
BEGIN
  IF EXISTS (
    SELECT 1 FROM information_schema.columns
    WHERE table_name = 'llm_config' AND column_name = 'support_function'
  ) AND NOT EXISTS (
    SELECT 1 FROM information_schema.columns
    WHERE table_name = 'llm_config' AND column_name = 'supports_function'
  ) THEN
    ALTER TABLE llm_config RENAME COLUMN support_function TO supports_function;
  END IF;

  IF EXISTS (
    SELECT 1 FROM information_schema.columns
    WHERE table_name = 'llm_config' AND column_name = 'support_vision'
  ) AND NOT EXISTS (
    SELECT 1 FROM information_schema.columns
    WHERE table_name = 'llm_config' AND column_name = 'supports_vision'
  ) THEN
    ALTER TABLE llm_config RENAME COLUMN support_vision TO supports_vision;
  END IF;
END $$;

ALTER TABLE llm_config ADD COLUMN IF NOT EXISTS supports_streaming BOOLEAN NOT NULL DEFAULT TRUE;

DO $$
BEGIN
  IF EXISTS (
    SELECT 1 FROM information_schema.columns
    WHERE table_name = 'llm_config' AND column_name = 'support_stream'
  ) THEN
    -- 注意：不过滤 deleted_flag，support_stream 列随后对所有行删除；
    -- 软删除记录恢复后应继承原始的 supports_streaming 值，而非默认 TRUE。
    UPDATE llm_config SET supports_streaming = support_stream;
    ALTER TABLE llm_config DROP COLUMN support_stream;
  END IF;
END $$;

-- ── Step 6: 删除旧 parameters 列 ───────────────────────────────────────────────

ALTER TABLE llm_config DROP COLUMN IF EXISTS parameters;

-- ── Step 7: 索引 ──────────────────────────────────────────────────────────────

CREATE INDEX IF NOT EXISTS idx_llm_config_provider ON llm_config (provider);
CREATE INDEX IF NOT EXISTS idx_llm_config_model_name ON llm_config (model_name);
